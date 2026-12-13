"""CampaignIQ evaluator: one verdict per scored case, plus the usage report. No LLM calls.

  python3 code/evaluation/main.py [--run submission] [--csv output.csv]

-> code/evaluation/evaluation.md and code/evaluation/usage_report.md

Verdicts are re-derived here from the SUBMITTED FILE, not taken from the run: each output.csv row is
parsed back from disk and checked by every hard gate in core/validator.py against a freshly built
snapshot and plan (the plan is rebuilt from the same replayed, verified constraints, with no network).
PASS = every gate passes. Each verdict lists the case's steps from the run trace (extraction replay,
verified constraints, solver result, narrative, gates).

The gates check evidence (cited IDs visible at the cutoff, arms matching records), reasoning (metrics
equal the recomputed facts, pending/unavailable as null, numbers in text only from the fact registry,
creative credit only from an isolated single change) and decision (allocations equal the engine's plan,
budget arithmetic, eligibility, caps, the secondary limit). They do not judge whether an extracted
constraint was the right reading of the request: that is measured separately (extractor agreement,
37 samples) and summarised in the report. There is no LLM judge in this submission.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from config.settings import REPO_ROOT, RUNS_DIR  # noqa: E402

EVAL_DIR = CODE / "evaluation"
REPORTS = CODE / "reports"
GATES = {
    "schema": "columns, JSON arrays, required keys, status vocabularies",
    "allocation": "allocations equal the decision engine's plan; budget arithmetic; positive amounts",
    "eligibility": "funded pairs are client pairs in eligible scopes with delivery and settled positive outcomes",
    "caps": "scope caps and ad limits in force at the cutoff",
    "guardrail": "no funded pair fails the secondary limit (pending only with a worst-case pass)",
    "metrics": "decision metrics equal the facts recomputed from records; pending/unavailable are null",
    "citations": "every cited ID is a record visible at as_of; comparison arms match the records; all visible completed comparisons reported",
    "numbers": "every number in narrative text is a rendered fact value",
    "tests": "proposed tests: null comparison ID, two or more arms, a decision rule, price fields from code",
    "credit": "creative credit only from an isolated single-change comparison",
}
DIMENSION = {"Evidence": ["citations"], "Reasoning": ["metrics", "numbers", "credit", "tests"],
             "Decision": ["allocation", "eligibility", "caps", "guardrail", "schema"]}
# Reference prices for NVIDIA trial-credit tokens (no published NVIDIA per-token price): the role's
# OpenAI model at its list price in config/prices.json. A reference, not what was paid.
REFERENCE_MODEL = {"extraction": "gpt-6-luna", "agent": "gpt-6.2-sol"}


def _read_csv(path: Path) -> dict[str, dict]:
    from serialization.csv_writer import JSON_COLUMNS
    out = {}
    with open(path, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            row = dict(r)
            for c in JSON_COLUMNS:
                row[c] = json.loads(row[c])
            row["unallocated_budget_usd"] = float(row["unallocated_budget_usd"])
            out[r["case_id"]] = row
    return out


def _trace(run: str, cid: str) -> list[dict]:
    p = RUNS_DIR / run / "traces" / f"{cid}.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.is_file() else []


def regate(rows: dict[str, dict], replay_dir: Path | None = None) -> dict[str, list]:
    """Every hard gate on each submitted row, against a rebuilt snapshot and plan."""
    import os

    from agent.assemble import build_context
    from api import service
    from core.snapshot import build_snapshot
    from core.validator import validate
    from optimisation.solver import solve
    from runner import pipeline
    if replay_dir:
        os.environ["EXTRACTION_REPLAY_DIR"] = str(replay_dir)
    t = service.tables()
    out = {}
    import shutil

    from agent.request_parser import parse_request
    from models.client import LLMClient
    shutil.rmtree(RUNS_DIR / "evaluation-regate", ignore_errors=True)
    for cid, row in rows.items():
        snap = build_snapshot(t, cid)
        ex = LLMClient("extraction", run_id="evaluation-regate", transport=pipeline._no_network, cache=False,
                       max_attempts=1, chain=[pipeline.REPLAY_MODEL], journal_dir=pipeline.replay_dir())
        try:  # the same replayed, verified constraints as the run (a cache miss: no constraints)
            parsed = parse_request(snap, ex)
            verified, pricing = parsed.verified, parsed.pricing
        except Exception:  # noqa: BLE001
            verified, pricing = None, None
        plan = solve(snap, verified=verified) if verified is not None else solve(snap)
        ctx = build_context(snap, plan, pricing)
        out[cid] = validate(row, snap, plan, ctx, None).failures
    return out


def _agreement_table() -> list[str]:
    p = REPORTS / "extractor_agreement.md"
    if not p.is_file():
        return ["(extractor_agreement.md not found)"]
    lines = p.read_text(encoding="utf-8").splitlines()
    i = next((k for k, x in enumerate(lines) if x.startswith("## Raw vs. corrected agreement")), None)
    if i is None:
        return []
    tbl = []
    for x in lines[i + 1:]:
        if x.startswith("## "):
            break
        if x.startswith("|"):
            tbl.append(x)
    return tbl


def _score(csv_name: str) -> dict | None:
    p = REPORTS / csv_name
    if not p.is_file():
        return None
    sys.path.insert(0, str(CODE / "tests" / "analysis"))
    import phase4_reports
    return phase4_reports.score(str(p))


def evaluation_md(run: str, csv_path: Path, replay_dir: Path | None) -> tuple[Path, dict]:
    rows = _read_csv(csv_path)
    fails = regate(rows, replay_dir)
    n = len(rows)
    passed = sum(1 for f in fails.values() if not f)
    by_gate = Counter(g for f in fails.values() for g, _ in f)
    per_case = []
    kinds_total = Counter()
    rejected_total = 0
    missing = []
    for cid in rows:
        tr = _trace(run, cid)
        ext = next((s for s in tr if s["step"] == "extract"), None)
        miss = next((s for s in tr if s["step"] == "extract_missing"), None)
        solve_s = next((s for s in tr if s["step"] == "solve"), {})
        applied = [c["kind"] for c in (ext or {}).get("applied", [])]
        kinds_total.update(applied)
        rejected_total += len((ext or {}).get("rejected", []))
        if miss:
            missing.append(cid)
        row = rows[cid]
        pending = sum(1 for m in row["decision_metrics_json"] if (m.get("primary") or {}).get("status") != "confirmed")
        f = fails[cid]
        verdict = "PASS" if not f else "FAIL"
        reason = ("all 10 hard gates pass on the submitted row" if not f
                  else "; ".join(f"[{g}] {m}" for g, m in f[:3]))
        steps = (f"extract: {'cache miss, no constraints' if miss else f'replayed, {len(applied)} verified constraint(s)' + (f' ({', '.join(sorted(set(applied)))})' if applied else '') + (f', {len((ext or {}).get('rejected', []))} rejected' if (ext or {}).get('rejected') else '')}"
                 f" → solve: {len(row['allocations_json'])} funded pair(s), ${row['unallocated_budget_usd']:g} unallocated, "
                 f"{len(solve_s.get('ledger', []))} ledger entries"
                 f" → metrics: {len(row['decision_metrics_json'])} ({pending} not confirmed)"
                 f" → comparisons: {len(row['comparisons_json'])}, evidence refs: {len(row['evidence_refs_json'])}"
                 f" → narrative: template")
        per_case.append((cid, verdict, reason, steps))

    s_det, s_ec, s_ag = (_score("samples_output_deterministic.csv"), _score("samples_output_extract_constrained.csv"),
                         _score("samples_output_ultra.csv"))

    def srow(name, s, extra=""):
        if not s:
            return f"| {name} | not available | | | | |"
        return (f"| {name} | {s['alloc_ok']}/{s['cases']} | {s['metrics_ok']}/{s['metrics_total']} | "
                f"{s['recall']} ({s['cited_hit']}/{s['gold_cited']}) | {s['precision']} | {extra} |")

    impact = _impact(csv_path)
    L = ["# Evaluation report", "",
         f"Run `{run}`, mode `extract-constrained`; file evaluated: `{csv_path.name}` ({n} scored cases). "
         "Generated by `code/evaluation/main.py` with no LLM calls.", "",
         "## How the submitted plans were produced", "",
         "1. **Extraction (LLM, cached):** the two-pass extractor's answers come from the scored extraction run "
         "`extract-500-super-2pass` (NVIDIA nemotron-3.5-super-vl-120b, 2026-12-13). The answers are replayed from "
         "`code/data/extraction_replay/` (885 cached answers, one per request hash). No new LLM calls were made.",
         "2. **Verification:** each replayed constraint must carry a verbatim request span or a record reference, and "
         "must pass `core/constraint_verifier.py`.",
         "3. **Engine:** the deterministic decision engine solves with the verified constraints. Ratio of sums; "
         "per-scope caps and secondary-limit checks; pending → null.",
         "4. **Narrative and gates:** template narratives (no LLM-written text), then every hard gate.", "",
         "**There is no LLM judge in this submission.** The verdicts below are rule-based. A gate failure would "
         "have stopped the row from being written; it was neither repaired nor patched.", "",
         "## Summary", "",
         f"- **PASS {passed} / {n}**, FAIL {n - passed}. Every gate was re-run on the rows parsed back from `{csv_path.name}`.",
         f"- Gate failures by gate: {dict(by_gate) or 'none'}.",
         f"- Extraction cache misses: **{len(missing)}**" + (f" ({', '.join(missing)})" if missing else "") + ".",
         f"- Verified constraints applied: **{sum(kinds_total.values())}** across "
         f"{sum(1 for c in rows if any(s['step'] == 'extract' and s.get('applied') for s in _trace(run, c)))} cases "
         f"({rejected_total} candidates rejected by the verifier). By type: {dict(sorted(kinds_total.items()))}.",
         f"- **Effect of the constraints:** {impact['changed']} of {n} plans differ from the unconstrained engine, "
         f"moving ${impact['moved']:,.0f} in total (half the L1 distance between the allocations).", "",
         "## What each verdict checks", "",
         "| Dimension | Gate | Check |", "| --- | --- | --- |"]
    for dim, gs in DIMENSION.items():
        for g in gs:
            L.append(f"| {dim} | `{g}` | {GATES[g]} |")
    L += ["",
          "**Limit of the verdicts:** a PASS shows the row is consistent with the evidence visible at the cutoff and "
          "with the engine's plan. It does not show that each extracted constraint is the right reading of the "
          "request. That is measured by the evidence in the next section.", "",
          "## Evidence on correctness", "",
          "### 37 sample requests (worked plans in sample_output.csv)", "",
          "| Pipeline | Allocations | Decision metrics | Citation recall | Citation precision | Note |",
          "| --- | ---: | ---: | ---: | ---: | --- |",
          srow("deterministic engine, no constraints", s_det),
          srow("**submitted pipeline** (extract-constrained, cached Super-VL extraction replayed)", s_ec,
               "extraction answers from run `samples-ultra`"),
          srow("live agent (NVIDIA Ultra writes the narrative)", s_ag,
               "24/37 accepted, 13 template fallbacks, 18/37 hit the 5-turn cap (model_comparison.md)"),
          "",
          "### Extractor agreement with the reference fixtures, 500 scored cases", "",
          "From `reports/extractor_agreement.md`: every disagreement was reviewed and labelled. "
          "corrected = (agree + equivalent) / (cases − fixture_wrong).", ""] + _agreement_table() + [
          "",
          "### Constraint impact", "",
          "`reports/constraint_impact.md` measures each type's effect using the reference fixtures. The submitted "
          f"run's own effect is above: {impact['changed']} plans changed, ${impact['moved']:,.0f} moved.", "",
          "## Known weaknesses", "",
          "- **creative_requirement: 72.7% corrected agreement** (below the 90% target). It was the weakest type "
          "after two-pass extraction and one prompt iteration; Ultra measured lower (69.6%). Creative rules "
          "decide which ads may be funded, so some creative-gated plans may exclude or keep an ad wrongly.",
          "- **Visual creative rules are not verified against the media.** No media cards were built (Phase 5 not "
          "done). An ad whose creative cannot be verified is excluded (`creative_unverified`), not checked by "
          "vision.",
          "- **source_precedence:** 2 scored cases, 0% raw / 50% corrected. The model was inconsistent on identical "
          "text; accepted as a known weakness.",
          "- **The live agent was not used for the submission.** On the samples it hit the 5-turn cap in 18 of 37 "
          "cases. Causes: typed-number refusals, `compute` not accepting its own `calc.N` results, and one tool "
          "per turn. Narratives are therefore templates.",
          "- **No LLM judge.** Verdicts are rule-based; the planned cross-family judge (Phase 7) was not run.",
          "- **Fixture references are imperfect:** 20+ creative_requirement disagreements were fixture errors, so "
          "raw agreement understates the extractor.", "",
          "## Verdict per scored case", "",
          "| case_id | verdict | reason | steps |", "| --- | --- | --- | --- |"]
    L += [f"| {c} | **{v}** | {r} | {st} |" for c, v, r, st in per_case]
    out = EVAL_DIR / "evaluation.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out, {"passed": passed, "n": n, "by_gate": dict(by_gate), "missing": missing, "impact": impact}


def _impact(csv_path: Path) -> dict:
    """Plans that differ from the unconstrained engine (computed here, no network)."""
    from api import service
    from core.snapshot import build_snapshot
    from optimisation.solver import solve
    rows = _read_csv(csv_path)
    t = service.tables()
    changed, moved = 0, 0.0
    for cid, row in rows.items():
        base = solve(build_snapshot(t, cid))
        x = {(a["ad_variant_id"], a["scope"]["scope_id"]): a["allocation_usd"] for a in row["allocations_json"]}
        y = {(a["ad_variant_id"], a["scope"]["scope_id"]): a["allocation_usd"] for a in base.allocations}
        if x != y:
            changed += 1
            moved += sum(abs(x.get(k, 0) - y.get(k, 0)) for k in set(x) | set(y)) / 2
    return {"changed": changed, "moved": moved}


# -- usage report -------------------------------------------------------------------------
def _log(run: str) -> list[dict]:
    p = RUNS_DIR / run / "usage.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.is_file() else []


def usage_md(run: str, replay_dir: Path, n_scored: int) -> Path:
    from models.client import cost_usd, price_meta
    # 1. the answers that produced output.csv: usage recorded in each cached answer
    per_model: dict = defaultdict(lambda: Counter())
    for f in sorted(Path(replay_dir).glob("*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        u = r.get("usage") or {}
        m = per_model[r.get("model") or "?"]
        m["calls"] += 1
        m["in"] += (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0)
        m["out"] += u.get("output_tokens") or 0
        m["think"] += u.get("thinking_tokens") or 0
    tot = Counter()
    for m in per_model.values():
        tot.update(m)
    ref = cost_usd(REFERENCE_MODEL["extraction"], {"input_tokens": tot["in"], "output_tokens": tot["out"]}) or 0
    sub = _log(run)
    sub_live = [r for r in sub if not r.get("journal") and not r.get("cached")]
    src = json.loads((CODE / "config" / "prices.json").read_text(encoding="utf-8"))["sources"]["nvidia"]
    nv = {"price_source": src["url"], "price_date": src["retrieved"]}
    rm = price_meta(REFERENCE_MODEL["extraction"])
    L = ["# Usage report", "",
         f"**`output.csv` was produced by replaying the cached extraction answers of the scored extraction run "
         f"`extract-500-super-2pass`.** The submission run `{run}` made **{len(sub_live)} live model calls**. It "
         f"served {sum(1 for r in sub if r.get('journal'))} cached answers from `code/data/extraction_replay/` "
         "(logged with `journal=true`, zero cost). The tokens below are the real tokens of the model calls that "
         "produced those answers.", "",
         "## Models that produced the submitted output", "",
         "| Provider | Model (as served) | Role | Calls | Input tokens | Output tokens (of which reasoning) | Total tokens |",
         "| --- | --- | --- | ---: | ---: | ---: | ---: |"]
    for model, m in sorted(per_model.items()):
        L.append(f"| NVIDIA API Catalog | {model} | extraction (two-pass: tag + per-type) | {m['calls']} | {m['in']:,} | "
                 f"{m['out']:,} ({m['think']:,}) | {m['in'] + m['out']:,} |")
    L += [f"| **total** | | | **{tot['calls']}** | **{tot['in']:,}** | **{tot['out']:,}** ({tot['think']:,}) | "
          f"**{tot['in'] + tot['out']:,}** |", "",
          f"Per scored request ({n_scored} requests): **{tot['calls'] / n_scored:.2f} calls**, "
          f"{tot['in'] / n_scored:,.0f} input + {tot['out'] / n_scored:,.0f} output = "
          f"**{(tot['in'] + tot['out']) / n_scored:,.0f} tokens**.", "",
          "No other model ran for the submitted rows. Narratives are templates (no agent model), and there is no LLM judge.", "",
          "## Cost", "",
          f"- **Actual cost: $0.** NVIDIA API Catalog trial credits, with no published per-token price "
          f"(source: {nv['price_source']}, read {nv['price_date']}).",
          f"- **Reference estimate:** the same tokens at the list price of a comparable small model "
          f"({REFERENCE_MODEL['extraction']}: {rm['price_source']}, read {rm['price_date']}) come to "
          f"**${ref:.2f} total, ${ref / n_scored:.4f} per request**. This is not an NVIDIA price.", ""]
    # 2. what the extraction run actually spent, and the development runs
    L += ["## Real runs behind the submission (from the per-call usage logs)", "",
          "| Run | What | Live calls OK | Failed calls (429 etc.) | Input tokens | Output tokens | Models |",
          "| --- | --- | ---: | ---: | ---: | ---: | --- |"]
    for rid, what in [("extract-500-super-2pass", "500-case two-pass extraction (source of the cache). Includes "
                       "re-asked calls, the throttled-and-resumed portion and one creative-prompt iteration"),
                      ("samples-ultra", "37 samples with the live agent (Ultra) and live extraction (Super)"),
                      ("samples-extract-constrained", "37 samples in the submitted mode (replay of samples-ultra's extraction)"),
                      (run, "the submission run (replay only)")]:
        recs = [r for r in _log(rid) if not r.get("journal") and not r.get("cached")]
        ok = [r for r in recs if not r.get("error")]
        models = sorted({r.get("served_by") or r.get("model") for r in ok})
        L.append(f"| `{rid}` | {what} | {len(ok)} | {len(recs) - len(ok)} | "
                 f"{sum(r['input_tokens'] + r['cache_read_input_tokens'] for r in ok):,} | "
                 f"{sum(r['output_tokens'] for r in ok):,} | {', '.join(models) or '–'} |")
    L += ["",
          "Failed calls are almost all HTTP 429 rate-limit rejections, retried by the client. They return no "
          "tokens, and their tokens are not counted above. "
          "All of these were billed against NVIDIA trial credits ($0). The per-call logs are in "
          "`code/runs/<run>/usage.jsonl` (no prompt text, no keys).", "",
          "## Reproducibility", "",
          "- Replaying the cache gives the same `output.csv` byte for byte. The engine, verifier, template and "
          "writer are deterministic.",
          "- `--mode extract-constrained` never calls a model. A request missing from the cache is planned without "
          "constraints and listed in the report.",
          "- A **live** re-extraction (`tests/analysis/phase4_reports.py extract`, or `--mode agent`, both need a "
          "key) would call the model again. Its answers are not deterministic (reasoning model, sampling on the "
          "provider), so the constraints, and through them the plans, could differ."]
    out = EVAL_DIR / "usage_report.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", default="submission", help="run id under code/runs ('latest' = submission)")
    ap.add_argument("--csv", default=str(REPO_ROOT / "output.csv"))
    ap.add_argument("--replay-dir", default=None, help="extraction cache (default code/data/extraction_replay)")
    a = ap.parse_args(argv)
    run = "submission" if a.run == "latest" else a.run
    from runner import pipeline
    rdir = Path(a.replay_dir) if a.replay_dir else pipeline.replay_dir()
    ev, s = evaluation_md(run, Path(a.csv), Path(a.replay_dir) if a.replay_dir else None)
    us = usage_md(run, rdir, s["n"])
    print(f"{ev}: PASS {s['passed']}/{s['n']}, gate failures {s['by_gate'] or 'none'}, cache misses {len(s['missing'])}; "
          f"{s['impact']['changed']} plans changed by constraints (${s['impact']['moved']:,.0f} moved)")
    print(us)
    return 0 if s["passed"] == s["n"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
