"""Batch runner: all cases through the API, concurrency, resume, JSONL traces.

Run directory: code/runs/<run_id>/
  rows.jsonl            one finished row per line (resume reads this)
  traces/<case>.jsonl   the case's steps (tool calls, LLM calls, gates)
  usage.jsonl           per-call model usage (models/client.py)
  summary.json          counts, gate failures, fallback rate, paused cases, quota left
  journal/              model answers already paid for (models/client.py; reused on resume)
The CSV is written once at the end by serialization/csv_writer.py, in request order.

Free tier: cases run in the given priority order. A case whose model route is out of quota
comes back as HTTP 429 and is *paused*: it is not written to rows.jsonl, so `--resume` runs
it later (its finished model calls come from the journal). The CSV is still complete and
valid: a paused or unreached case gets its deterministic plan (the safety path), counted in
summary.json as `deterministic_fill`, never as an agent row.
"""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config.settings import RUNS_DIR
from serialization import csv_writer


@dataclass
class Summary:
    run_id: str
    mode: str
    cases: int
    rows: int
    gate_failures: int
    fallbacks: int
    errors: list[str] = field(default_factory=list)
    seconds: float = 0.0
    out: str = ""
    failed_gates: dict = field(default_factory=dict)
    paused: list = field(default_factory=list)
    deterministic_fill: list = field(default_factory=list)
    quota: dict = field(default_factory=dict)

    def text(self) -> str:
        fb = f"{self.fallbacks}/{self.cases} ({100 * self.fallbacks / max(self.cases, 1):.1f}%)"
        return (f"run {self.run_id} [{self.mode}]: {self.rows}/{self.cases} rows, hard-gate failures "
                f"{self.gate_failures}, fallbacks {fb}, {self.seconds:.1f}s -> {self.out}"
                + (f"\npaused (quota): {len(self.paused)} cases; deterministic rows in the CSV for "
                   f"{len(self.deterministic_fill)}; resume with --resume --run-id {self.run_id}"
                   if self.paused or self.deterministic_fill else "")
                + (f"\nfailed gates: {self.failed_gates}" if self.failed_gates else "")
                + (f"\nerrors: {self.errors[:5]}" if self.errors else ""))


def _quota() -> dict:
    try:
        from models.ratelimit import limiter
        return limiter().remaining()
    except Exception:  # noqa: BLE001 - reporting only
        return {}


def _all_routes_out() -> bool:
    """True when the agent or extraction chain has no usable link (daily quota, key) left."""
    try:
        from config.settings import chain_for, key_configured
        from models.client import _DOWN
        from models.ratelimit import limiter
        lim = limiter()
        return any(not any(lim.available(m) and p not in _DOWN and key_configured(p) for p, m in chain_for(r))
                   for r in ("agent", "extraction"))
    except Exception:  # noqa: BLE001
        return False


def new_run_id(mode: str) -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + {"deterministic": "-det", "agent": "-agent"}.get(mode, f"-{mode}")


class _Paused(RuntimeError):
    pass


def run_batch(*, mode: str, out: Path, samples: bool = False, cases: Optional[list[str]] = None,
              run_id: Optional[str] = None, concurrency: int = 4, resume: bool = False,
              order: Optional[list[str]] = None, fill: bool = True) -> Summary:
    """`order`: case IDs in the order to run them (priority); CSV order is always request order.
    `fill`: give paused/unreached cases their deterministic row so the CSV is complete."""
    from fastapi.testclient import TestClient

    from api import service
    from api.app import app

    run_id = run_id or new_run_id(mode)
    rdir = RUNS_DIR / run_id
    (rdir / "traces").mkdir(parents=True, exist_ok=True)
    ids = cases or service.case_ids(samples)
    done: dict[str, dict] = {}
    rows_path = rdir / "rows.jsonl"
    if resume and rows_path.is_file():
        for line in rows_path.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            if rec["gates_ok"]:
                done[rec["case_id"]] = rec
    lock = threading.Lock()
    t0 = time.monotonic()
    client = TestClient(app)

    stop = threading.Event()
    progress = {"finished": 0, "in_flight": 0}

    def budget_allows() -> bool:
        """Spending guard: the next case must fit under MAX_RUN_USD at this run's cost per case."""
        if mode != "agent":
            return True
        try:
            from models.budget import budget
            b = budget()
        except Exception:  # noqa: BLE001
            return True
        if b.cap is None:
            return True
        led = b._read()
        per_case = led["runs"].get(run_id, 0.0) / progress["finished"] if progress["finished"] else 0.0
        return led["spent_usd"] + per_case * (progress["in_flight"] + 1) <= b.cap

    def one(cid: str) -> dict:
        with lock:
            if not stop.is_set() and not budget_allows():
                stop.set()
                errors.append("spending guard: MAX_RUN_USD would be exceeded; run stopped, resume to continue")
            if stop.is_set():
                raise _Paused("run paused: quota or budget exhausted")
            progress["in_flight"] += 1
        ok = False
        try:
            rec = _one(cid)
            ok = True
            return rec
        finally:
            with lock:
                progress["in_flight"] -= 1
                progress["finished"] += ok

    def _one(cid: str) -> dict:
        resp = client.post(f"/cases/{cid}/plan", params={"mode": mode, "run_id": run_id})
        if resp.status_code == 429:
            if _all_routes_out():
                stop.set()
            raise _Paused(resp.json().get("detail", "quota exhausted"))
        resp.raise_for_status()
        rec = resp.json()
        with lock:
            with open(rdir / "traces" / f"{cid}.jsonl", "w", encoding="utf-8") as fh:
                for step in rec.pop("trace"):
                    fh.write(json.dumps(step, ensure_ascii=False, default=str) + "\n")
            with open(rows_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    errors: list[str] = []
    rank = {c: i for i, c in enumerate(order or [])}
    todo = sorted((c for c in ids if c not in done), key=lambda c: rank.get(c, len(rank)))
    paused: list[str] = []
    for attempt in range(2):  # a second pass for cases paused by a transient capacity error
        paused = []
        with ThreadPoolExecutor(max_workers=max(1, concurrency)) as ex:
            futs = {ex.submit(one, c): c for c in todo}
            for fut in as_completed(futs):
                cid = futs[fut]
                try:
                    done[cid] = fut.result()
                except _Paused:
                    paused.append(cid)
                except Exception as e:  # noqa: BLE001 - recorded, and the row is missing
                    errors.append(f"{cid}: {type(e).__name__}: {e}")
        todo = sorted(paused, key=lambda c: rank.get(c, len(rank)))
        if not paused or stop.is_set() or _all_routes_out():
            break
    filled: list[str] = []
    fill_rows: dict[str, dict] = {}
    if fill and mode == "agent":
        for c in ids:
            if c not in done:
                r = client.post(f"/cases/{c}/plan", params={"mode": "deterministic", "run_id": run_id})
                r.raise_for_status()
                fill_rows[c] = r.json()
                filled.append(c)
    rows = [done[c]["row"] if c in done else fill_rows[c]["row"] for c in ids if c in done or c in fill_rows]
    gate_fail = [c for c in ids if (c in done and not done[c]["gates_ok"])
                 or (c in fill_rows and not fill_rows[c]["gates_ok"])]
    failed_gates: dict[str, int] = {}
    for c in gate_fail:
        for g, _ in (done.get(c) or fill_rows[c])["gate_failures"]:
            failed_gates[g] = failed_gates.get(g, 0) + 1
    csv_writer.write(rows, out)
    s = Summary(run_id, mode, len(ids), len(rows), len(gate_fail) + (len(ids) - len(rows)),
                sum(1 for c in ids if c in done and done[c]["used_fallback"]), errors,
                time.monotonic() - t0, str(out), failed_gates, sorted(paused), filled, _quota())
    (rdir / "summary.json").write_text(json.dumps(s.__dict__ | {"gate_failed_cases": gate_fail}, indent=1),
                                       encoding="utf-8")
    return s
