"""Spending guard: MAX_RUN_USD across test runs, with a persisted ledger.

* Ledger: code/runs/spend_ledger.json (spent USD at list prices, calls, per run). It spans
  runs until reset, so one cap covers a whole series of test runs:
      .venv/bin/python code/models/budget.py reset      # start a new budget
      .venv/bin/python code/models/budget.py show
* Before each paid call: spent + the call's projected cost (estimated input tokens at the
  input price + expected output tokens at the output price) must stay within the cap, or
  BudgetExceeded is raised. BudgetExceeded is a QuotaExhausted, so the batch runner pauses
  the case (resumable; finished calls are in the run journal) instead of degrading it.
* The batch runner also projects the rest of a run from its cost per finished case and stops
  scheduling when spent + projection would pass the cap (runner/batch.py).
"""
from __future__ import annotations

import json
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.settings import RUNS_DIR, max_run_usd  # noqa: E402
from models.ratelimit import QuotaExhausted  # noqa: E402

LEDGER = RUNS_DIR / "spend_ledger.json"


class BudgetExceeded(QuotaExhausted):
    pass


class Budget:
    def __init__(self, cap_usd: Optional[float], ledger: Path = LEDGER) -> None:
        self.cap = cap_usd
        self.path = Path(ledger)
        self._lock = threading.Lock()
        self._out_avg: dict[str, float] = {}

    def _read(self) -> dict:
        if self.path.is_file():
            try:
                return json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
        return {"started": datetime.now(timezone.utc).isoformat(timespec="seconds"), "spent_usd": 0.0, "calls": 0,
                "runs": {}}

    def _write(self, d: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(f".tmp{threading.get_ident()}")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def spent(self) -> float:
        with self._lock:
            return self._read()["spent_usd"]

    def expected_output(self, model: str, max_tokens: int) -> int:
        return int(min(max_tokens, self._out_avg.get(model, 3000)))

    def check(self, model: str, projected_usd: Optional[float]) -> None:
        if self.cap is None or projected_usd is None:
            return
        with self._lock:
            spent = self._read()["spent_usd"]
        if spent + projected_usd > self.cap:
            raise BudgetExceeded(f"MAX_RUN_USD={self.cap:g}: spent ${spent:.4f}, this call projects "
                                 f"${projected_usd:.4f} on {model}; raise the cap or reset the ledger to continue")

    def record(self, run_id: str, model: str, cost: Optional[float], output_tokens: int) -> None:
        with self._lock:
            prev = self._out_avg.get(model)
            self._out_avg[model] = output_tokens if prev is None else 0.8 * prev + 0.2 * output_tokens
            if not cost:
                return
            d = self._read()
            d["spent_usd"] = round(d["spent_usd"] + cost, 6)
            d["calls"] += 1
            d["runs"][run_id] = round(d["runs"].get(run_id, 0.0) + cost, 6)
            d["cap_usd"] = self.cap
            self._write(d)


_GLOBAL: Optional[Budget] = None
_GLOCK = threading.Lock()


def budget() -> Budget:
    global _GLOBAL
    with _GLOCK:
        if _GLOBAL is None:
            _GLOBAL = Budget(max_run_usd())
        return _GLOBAL


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    if cmd == "reset":
        LEDGER.unlink(missing_ok=True)
        print("ledger reset")
    else:
        b = Budget(max_run_usd())
        print(json.dumps(b._read() | {"cap_usd": b.cap}, indent=1))
