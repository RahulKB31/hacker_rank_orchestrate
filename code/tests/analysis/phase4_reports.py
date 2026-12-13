"""Phase 4a analysis (test/analysis only: imports the regex fixtures and the Phase 2 taxonomy).

  extract   run the LLM extractor on all 500 scored request texts (extraction only) and
            compare with the fixtures per constraint type -> reports/extractor_agreement.md
  select    the 20 stratified scored cases (query below) -> prints IDs, one per line
  usage     cost/latency per case from a run's usage log -> stdout (markdown)
  turns     agent turn distribution, cap hits and refusal reasons for a run (markdown)
  annotate  merge reviewed disagreement labels (JSON) into extractor_agreement.md + corrected agreement

The 20-case query: classify every scored request into its Phase 2 intent; within each
intent, order cases by sha256(case_id) and take the first; then fill the remaining slots
round-robin over intents in descending size. No case is picked by hand.

Run: .venv/bin/python -I code/tests/analysis/phase4_reports.py extract|select|usage <run_id>
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CODE = Path(__file__).resolve().parents[2]
for p in (CODE, CODE / "tests"):
    sys.path.insert(0, str(p))
sys.path.append(str(CODE / "docs" / "investigation"))  # appended: its inspect.py must not shadow the stdlib

from config.settings import REPORTS_DIR  # noqa: E402


def _tables():
    from data_pipeline.warehouse import load_tables
    return load_tables()


def select20(tables=None) -> list[str]:
    from taxonomy_rules import classify
    t = tables or _tables()
    by_intent: dict[str, list[str]] = defaultdict(list)
    for r in t.requests.values():
        if not r.is_sample:
            by_intent[classify(r.question)].append(r.case_id)
    for k in by_intent:
        by_intent[k].sort(key=lambda c: hashlib.sha256(c.encode()).hexdigest())
    order = sorted(by_intent, key=lambda k: (-len(by_intent[k]), k))
    picked, depth = [], 0
    while len(picked) < 20:
        for k in order:
            if depth < len(by_intent[k]) and len(picked) < 20:
                picked.append(by_intent[k][depth])
        depth += 1
    return picked


def _sig(c) -> str:
    """Comparable signature of an applied constraint (kind + money-relevant params)."""
    d = c.model_dump(mode="json", exclude={"span", "evidence", "note"})
    return json.dumps(d, sort_keys=True)


def extract(run_id: str = "extract-500", workers: int = 8, report: str | None = None) -> Path:
    from agent.request_parser import parse_request
    from core.constraint_verifier import verify
    from core.constraints import KINDS, NO_MONEY_KINDS
    from core.snapshot import build_snapshot
    from fixtures.constraint_fixtures import extract as fixture_extract
    from models.client import LLMClient, usage_summary

    import threading

    from config.settings import RUNS_DIR
    t = _tables()
    ids = [r.case_id for r in t.requests.values() if not r.is_sample]
    client = LLMClient("extraction", run_id=run_id)
    lock = threading.Lock()
    (RUNS_DIR / run_id).mkdir(parents=True, exist_ok=True)
    (RUNS_DIR / run_id / "extracted.jsonl").unlink(missing_ok=True)  # rewritten each pass; journal keeps answers

    def one(cid):
        snap = build_snapshot(t, cid)
        ref = [v.constraint for v in verify(fixture_extract(snap), snap).verdicts if v.status == "applied"]
        try:
            pr = parse_request(snap, client)
            got, rej, untagged = pr.applied(), pr.rejected, pr.untagged
            rec = {"case_id": cid, "applied_kinds": sorted({c.kind for c in got}), "served_by": pr.served_by,
                   "routing": pr.routing, "untagged": untagged}
        except Exception as e:  # noqa: BLE001 - QuotaExhausted included: rerun with the same run_id resumes
            got, rej, untagged = None, [f"{type(e).__name__}: {str(e)[:300]}"], []
            rec = {"case_id": cid, "error": rej[0]}
        with lock:
            with open(RUNS_DIR / run_id / "extracted.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
        return cid, snap, ref, got, rej, untagged

    with ThreadPoolExecutor(workers) as ex:
        results = list(ex.map(one, ids))

    stats = {k: Counter() for k in KINDS}
    disagreements = []
    failures = [cid for cid, *_rest in results if _rest[2] is None]
    untagged_cases = sum(1 for r in results if r[5])
    for cid, snap, ref, got, rej, _ in results:
        if got is None:
            continue
        for k in KINDS:
            a = sorted(_sig(c) for c in ref if c.kind == k)
            b = sorted(_sig(c) for c in got if c.kind == k)
            if not a and not b:
                continue
            stats[k]["cases"] += 1
            if a == b:
                stats[k]["agree"] += 1
            else:
                kind = "missed" if a and not b else "extra" if b and not a else "different params"
                stats[k][kind] += 1
                disagreements.append((k, cid, kind, [c for c in ref if c.kind == k], [c for c in got if c.kind == k],
                                      [x for x in rej if getattr(x, "kind", None) == k]))
    lines = ["# Extractor agreement (LLM extractor vs. test fixtures)", "",
             f"Run `{run_id}`; {len(ids)} scored requests; extraction failures {len(failures)}; "
             f"cases with an untagged sentence {untagged_cases}. Extraction failures: "
             + (", ".join(f"{cid} ({r[3][0] if r[3] else ''})"[:200] for cid, *r in results if r[2] is None)[:3000] or "none")
             + ".",
             "Agreement = cases where both sides produce the same applied constraints of that kind (after the "
             "verifier), over cases where either side produces one. Money-moving kinds exclude "
             f"{sorted(NO_MONEY_KINDS)}.", "",
             "| kind | money | cases | agree | agreement | missed | extra | different params |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for k in KINDS:
        s = stats[k]
        pct = f"{100 * s['agree'] / s['cases']:.1f}%" if s["cases"] else "n/a"
        lines.append(f"| {k} | {'no' if k in NO_MONEY_KINDS else 'yes'} | {s['cases']} | {s['agree']} | {pct} | "
                     f"{s['missed']} | {s['extra']} | {s['different params']} |")
    lines += ["", "## Usage", "", "```", json.dumps(usage_summary(run_id), indent=1, default=str), "```", "",
              "## Every disagreement", "",
              "Fixture = regex reference (test-only). Which side looks right is filled in by review.", ""]
    for k, cid, kind, a, b, rej in sorted(disagreements, key=lambda x: (x[0], x[1])):
        lines.append(f"### {k} · {cid} · {kind}")
        lines.append(f"- fixture: `{[_sig(c) for c in a]}`")
        lines.append(f"- extractor: `{[_sig(c) for c in b]}`")
        if rej:
            lines.append(f"- extractor candidates rejected: {[getattr(r, 'reason', str(r)) for r in rej]}")
        span = (a or b)[0].span if (a or b) else None
        if span:
            lines.append(f"- span: “{span}”")
        lines.append("- looks right: _review_")
        lines.append("")
    out = Path(report) if report else REPORTS_DIR / "extractor_agreement.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def score(csv_path: str) -> dict:
    """Agent or deterministic sample rows vs gold (evaluation only): allocations exact,
    decision metrics (primary status/value, secondary status/value/meets_limit) per gold pair,
    citation recall/precision over source_ids."""
    import csv

    from config.settings import dataset_dir
    with open(dataset_dir() / "sample_output.csv", encoding="utf-8", newline="") as f:
        gold = {g["case_id"]: g for g in csv.DictReader(f)}
    with open(csv_path, encoding="utf-8", newline="") as f:
        rows = {r["case_id"]: r for r in csv.DictReader(f) if r["case_id"] in gold}

    def alloc(x):
        return sorted((a["ad_variant_id"], a["scope"]["scope_id"], round(float(a["allocation_usd"]), 6))
                      for a in json.loads(x["allocations_json"]))

    def metrics(x):
        return {(m["ad_variant_id"], m["scope"]["scope_id"]): m for m in json.loads(x["decision_metrics_json"])}

    def same(a, b):
        if a is None or b is None:
            return a is b
        return abs(float(a) - float(b)) < 1e-6

    out = {"cases": len(rows), "alloc_ok": 0, "metrics_ok": 0, "metrics_total": 0, "cited_hit": 0,
           "gold_cited": 0, "row_cited": 0, "alloc_fail": [], "metric_fail": []}
    for cid, r in rows.items():
        g = gold[cid]
        if alloc(r) == alloc(g) and abs(float(r["unallocated_budget_usd"]) - float(g["unallocated_budget_usd"])) < 1e-6:
            out["alloc_ok"] += 1
        else:
            out["alloc_fail"].append(cid)
        rm = metrics(r)
        for k, gm in metrics(g).items():
            out["metrics_total"] += 1
            m = rm.get(k)
            ok = m is not None and m["primary"]["status"] == gm["primary"]["status"] and \
                same(m["primary"]["value"], gm["primary"]["value"]) and \
                m["secondary"]["status"] == gm["secondary"]["status"] and \
                same(m["secondary"]["value"], gm["secondary"]["value"]) and \
                m["secondary"].get("meets_limit") == gm["secondary"].get("meets_limit")
            out["metrics_ok"] += ok
            if not ok:
                out["metric_fail"].append((cid, k))
        gc = {e["source_id"] for e in json.loads(g["evidence_refs_json"])}
        rc = {e["source_id"] for e in json.loads(r["evidence_refs_json"])}
        out["cited_hit"] += len(gc & rc)
        out["gold_cited"] += len(gc)
        out["row_cited"] += len(rc)
    out["recall"] = round(out["cited_hit"] / max(out["gold_cited"], 1), 3)
    out["precision"] = round(out["cited_hit"] / max(out["row_cited"], 1), 3)
    return out


def usage(run_id: str) -> str:
    from config.settings import RUNS_DIR
    from models.client import usage_summary
    p = RUNS_DIR / run_id / "usage.jsonl"
    recs = [json.loads(x) for x in p.read_text().splitlines()] if p.is_file() else []
    per_case: dict[str, dict] = defaultdict(lambda: {"cost": 0.0, "latency": 0.0, "calls": 0, "in": 0, "out": 0})
    for r in recs:
        c = per_case[r["case_id"]]
        c["cost"] += r["cost_usd"] or 0
        c["latency"] += r["latency_s"]
        c["calls"] += 1
        c["in"] += r["input_tokens"] + r["cache_read_input_tokens"] + r["cache_creation_input_tokens"]
        c["out"] += r["output_tokens"]
    n = max(len(per_case), 1)
    tot = sum(c["cost"] for c in per_case.values())
    lines = [f"run {run_id}: {len(per_case)} cases, {len(recs)} calls, ${tot:.4f} total, "
             f"${tot / n:.4f}/case, {sum(c['latency'] for c in per_case.values()) / n:.1f}s model time/case; "
             f"projected for 500: ${500 * tot / n:.2f}",
             json.dumps(usage_summary(run_id), indent=1, default=str)]
    return "\n".join(lines)


# Reference prices for providers without a published per-token price (NVIDIA trial credits):
# the role's OpenAI model at OpenAI list prices (config/prices.json), labelled as a reference.
REFERENCE_MODEL = {"extraction": "gpt-6-luna", "agent": "gpt-6.2-sol", "judge": "gemini-3.5-flash-lite",
                   "vlm": "gpt-6.1-terra"}


def usage_report(runs: list[str], judge_calls_per_case: int = 1, judge_tokens=(6000, 800)) -> Path:
    from config.settings import RUNS_DIR
    from models.client import cost_usd, price_meta
    lines = ["# Usage report", "",
             "Actual cost on NVIDIA: **$0 in money**; the hosted API runs on NVIDIA trial credits (no per-token "
             "price is published; see config/prices.json for the terms). 'Reference cost' prices the same tokens at "
             "the role's OpenAI model list price (agent gpt-6.2-sol, extraction gpt-6-luna) as of "
             f"{price_meta('gpt-6.2-sol')['price_date']} ({price_meta('gpt-6.2-sol')['price_source']}). It is not a "
             "NVIDIA price.", ""]
    agent_cases: list[dict] = []
    ext_cases: list[dict] = []
    for run in runs:
        p = RUNS_DIR / run / "usage.jsonl"
        if not p.is_file():
            continue
        recs = [json.loads(x) for x in p.read_text().splitlines()]
        per: dict[str, dict] = defaultdict(lambda: defaultdict(float))
        for r in recs:
            if r.get("journal") or r.get("cached"):
                continue
            c = per[r["case_id"]]
            role = r["role"]
            tin = r["input_tokens"] + r["cache_read_input_tokens"] + r["cache_creation_input_tokens"]
            c[f"{role}_calls"] += 1
            c[f"{role}_in"] += tin
            c[f"{role}_cached"] += r["cache_read_input_tokens"]
            c[f"{role}_out"] += r["output_tokens"]
            c[f"{role}_think"] += r.get("thinking_tokens") or 0
            c[f"{role}_s"] += r["latency_s"]
            c[f"{role}_errors"] += bool(r.get("error"))
            ref = REFERENCE_MODEL.get(role)
            c[f"{role}_ref"] += cost_usd(ref, {"input_tokens": r["input_tokens"] + r["cache_creation_input_tokens"],
                                               "output_tokens": r["output_tokens"],
                                               "cache_read_input_tokens": r["cache_read_input_tokens"]}) or 0
            c["models"] = c.get("models") or set()
            c["models"].add(r["served_by"])
        n = len(per)
        has_agent = any(v.get("agent_calls") for v in per.values())
        lines += [f"## Run `{run}`: {n} cases", "",
                  "| role | calls | input tok (cached) | output tok (reasoning) | model s/case | errors | reference $/case |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for role in ("extraction", "agent"):
            rs = [v for v in per.values() if v.get(f"{role}_calls")]
            if not rs:
                continue
            k = len(rs)
            tot = lambda f: sum(v[f"{role}_{f}"] for v in rs)  # noqa: E731
            lines.append(f"| {role} | {int(tot('calls'))} | {int(tot('in')):,} ({int(tot('cached')):,}) | "
                         f"{int(tot('out')):,} ({int(tot('think')):,}) | {tot('s') / k:.1f} | {int(tot('errors'))} | "
                         f"${tot('ref') / k:.4f} |")
            (agent_cases if role == "agent" else ext_cases).extend(rs)
        served = sorted(set().union(*[v.get("models", set()) for v in per.values()])) if per else []
        lines += ["", f"Models that answered: {', '.join(served)}", ""]
        if has_agent:
            lines += ["Per case (agent run):", "", "| case | calls | input tok | output tok | model s | reference $ |",
                      "| --- | ---: | ---: | ---: | ---: | ---: |"]
            for cid, v in sorted(per.items()):
                calls = v.get("extraction_calls", 0) + v.get("agent_calls", 0)
                lines.append(f"| {cid} | {int(calls)} | {int(v.get('extraction_in', 0) + v.get('agent_in', 0)):,} | "
                             f"{int(v.get('extraction_out', 0) + v.get('agent_out', 0)):,} | "
                             f"{v.get('extraction_s', 0) + v.get('agent_s', 0):.1f} | "
                             f"${v.get('extraction_ref', 0) + v.get('agent_ref', 0):.4f} |")
            lines.append("")
    if agent_cases:
        a = len(agent_cases)
        e = max(len(ext_cases), 1)
        ag_ref = sum(v["agent_ref"] for v in agent_cases) / a
        ex_ref = sum(v["extraction_ref"] for v in ext_cases) / e
        ag_tok = (sum(v["agent_in"] for v in agent_cases) / a, sum(v["agent_out"] for v in agent_cases) / a)
        ex_tok = (sum(v["extraction_in"] for v in ext_cases) / e, sum(v["extraction_out"] for v in ext_cases) / e)
        j_ref = cost_usd(REFERENCE_MODEL["judge"], {"input_tokens": judge_tokens[0], "output_tokens": judge_tokens[1]}) or 0
        sec = sum(v.get("agent_s", 0) + v.get("extraction_s", 0) for v in agent_cases) / a
        lines += ["## Projection for the full 500", "",
                  f"Basis: {a} agent cases and {e} extraction cases above. Judge (Phase 7): Gemini free tier, "
                  f"{judge_calls_per_case} call per case, assumed {judge_tokens[0]:,} input / {judge_tokens[1]:,} output tokens.", "",
                  "| component | tokens (in / out) | actual $ | reference $ |", "| --- | ---: | ---: | ---: |",
                  f"| extraction (Lightning) | {500 * ex_tok[0]:,.0f} / {500 * ex_tok[1]:,.0f} | 0 (trial credits) | {500 * ex_ref:.2f} |",
                  f"| agent (Ultra) | {500 * ag_tok[0]:,.0f} / {500 * ag_tok[1]:,.0f} | 0 (trial credits) | {500 * ag_ref:.2f} |",
                  f"| judge (Gemini flash-lite, free tier) | {500 * judge_tokens[0]:,} / {500 * judge_tokens[1]:,} | 0 | {500 * j_ref:.2f} |",
                  f"| **total** | | **0** | **{500 * (ex_ref + ag_ref + j_ref):.2f}** |", "",
                  f"Model time per case {sec:.0f} s; at concurrency 4 the agent pass takes about "
                  f"{500 * sec / 4 / 3600:.1f} h (the assumed 40 RPM per model is not the binding limit at this latency).", ""]
    out = REPORTS_DIR / "usage_report.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


LABELS = ("model_wrong", "fixture_wrong", "ambiguous", "equivalent")


def annotate(labels_path: str, report: str | None = None) -> Path:
    """Merge a reviewed label file (one {case_id, kind, label, quote, note} per disagreement) into
    extractor_agreement.md: fill each "looks right" line and add raw vs. corrected agreement.
    corrected = (agree + equivalent) / (cases - fixture_wrong): fixture errors leave the
    denominator, format-only differences count as agreement, ambiguous stays as disagreement."""
    import re
    from core.constraints import KINDS, NO_MONEY_KINDS
    out = Path(report) if report else REPORTS_DIR / "extractor_agreement.md"
    text = out.read_text(encoding="utf-8")
    labels = {(x["kind"], x["case_id"]): x for x in json.loads(Path(labels_path).read_text(encoding="utf-8"))}
    bad = sorted({x["label"] for x in labels.values()} - set(LABELS))
    assert not bad, f"unknown labels {bad}"
    heads = re.findall(r"^### (\S+) · (\S+) · ", text, flags=re.M)
    missing = [h for h in heads if h not in labels]
    assert not missing, f"{len(missing)} disagreements have no label, e.g. {missing[:3]}"
    blocks = re.split(r"(?=^### )", text, flags=re.M)
    for i, b in enumerate(blocks):
        m = re.match(r"### (\S+) · (\S+) · ", b)
        if m:
            x = labels[(m.group(1), m.group(2))]
            blocks[i] = b.replace("- looks right: _review_",
                                  f"- verdict: **{x['label']}**\n- text: “{x['quote']}”\n- why: {x['note']}")
    text = "".join(blocks)
    rows = {}
    for line in text.splitlines():
        m = re.match(r"\| (\w+) \| (yes|no) \| (\d+) \| (\d+) \| ", line)
        if m:
            rows[m.group(1)] = (int(m.group(3)), int(m.group(4)))
    tbl = ["## Raw vs. corrected agreement (after review)", "",
           "Each disagreement was reviewed against the request text and record text (quoted below). "
           "corrected = (agree + equivalent) / (cases − fixture_wrong): fixture errors leave the denominator, "
           "format-only differences (`equivalent`) count as agreement, `ambiguous` stays a disagreement.", "",
           "| kind | money | cases | raw | model_wrong | fixture_wrong | ambiguous | equivalent | corrected |",
           "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for k in KINDS:
        cases, agree = rows.get(k, (0, 0))
        if not cases:
            continue
        c = {lab: sum(1 for (kk, _), x in labels.items() if kk == k and x["label"] == lab) for lab in LABELS}
        den = cases - c["fixture_wrong"]
        corr = f"{100 * (agree + c['equivalent']) / den:.1f}%" if den else "n/a"
        flag = " ⚠" if k not in NO_MONEY_KINDS and den and (agree + c["equivalent"]) / den < 0.9 else ""
        tbl.append(f"| {k} | {'no' if k in NO_MONEY_KINDS else 'yes'} | {cases} | {100 * agree / cases:.1f}% | "
                   f"{c['model_wrong']} | {c['fixture_wrong']} | {c['ambiguous']} | {c['equivalent']} | {corr}{flag} |")
    tbl += ["", "⚠ = money-moving kind below 90% corrected agreement.", ""]
    text = re.sub(r"## Raw vs\. corrected agreement.*?(?=^## Usage)", "", text, flags=re.S | re.M)
    text = text.replace("## Usage", "\n".join(tbl) + "\n## Usage", 1)
    out.write_text(text, encoding="utf-8")
    return out


def _refusal_kind(reason: str) -> str:
    r = reason or ""
    if r.startswith("checklist") or "checklist incomplete" in r:
        return "checklist incomplete"
    if "typed number" in r:
        return "typed number/ID in text"
    if "hard gates" in r:
        return "hard gate"
    return "other: " + r[:60]


def turns(run_id: str) -> str:
    """Agent turn distribution from runs/<id>/traces: turns used, accepted vs fallback, cap hits,
    why submissions were refused (markdown to stdout)."""
    from agent.analyst import limits
    from config.settings import RUNS_DIR
    cap = limits()[0]
    rows, dist, why = [], Counter(), Counter()
    for f in sorted((RUNS_DIR / run_id / "traces").glob("*.jsonl")):
        steps = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        used = max([s.get("turn", 0) for s in steps if s["step"] == "llm"] or [0])
        accepted = any(s["step"] == "submit_accepted" for s in steps)
        refusals = [_refusal_kind(s.get("reason", "")) for s in steps if s["step"] == "submit_refused"]
        why.update(refusals)
        dist[used] += 1
        rows.append((f.stem, used, accepted, refusals))
    n = len(rows)
    out = [f"### Agent turns: run `{run_id}` ({n} cases, cap {cap})", "",
           "| turns used | cases |", "| ---: | ---: |"] + [f"| {k} | {dist[k]} |" for k in sorted(dist)]
    hit = sum(1 for r in rows if r[1] >= cap)
    out += ["", f"Accepted by the agent: {sum(r[2] for r in rows)}/{n}; reached the cap: {hit}/{n} "
            f"(of which accepted on the last turn: {sum(1 for r in rows if r[1] >= cap and r[2])}); "
            f"deterministic fallback: {sum(1 for r in rows if not r[2])}/{n}.", "",
            "Refused submissions by reason: " + (", ".join(f"{k} {v}" for k, v in why.most_common()) or "none") + ".", "",
            "| case | turns | accepted | refusals |", "| --- | ---: | --- | --- |"]
    out += [f"| {c} | {u} | {'yes' if a else 'no (fallback)'} | {'; '.join(r) or '-'} |" for c, u, a, r in rows]
    return "\n".join(out)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "select"
    if cmd == "select":
        print("\n".join(select20()))
    elif cmd == "extract":
        print(extract(sys.argv[2] if len(sys.argv) > 2 else "extract-500", 8, sys.argv[3] if len(sys.argv) > 3 else None))
    elif cmd == "usage":
        print(usage(sys.argv[2]))
    elif cmd == "usage-report":
        print(usage_report(sys.argv[2:]))
    elif cmd == "turns":
        print(turns(sys.argv[2]))
    elif cmd == "annotate":
        print(annotate(*sys.argv[2:4]))
    elif cmd == "score":
        print(json.dumps(score(sys.argv[2]), indent=1))
