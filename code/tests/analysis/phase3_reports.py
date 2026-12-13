"""Phase 3 analysis report -> code/reports/constraint_impact.md (ANALYSIS ONLY).

Runs the decision engine on every scored case with and without the hand-written
fixture constraints (tests/fixtures/constraint_fixtures.py, the regex stand-in for
the Phase 4 extractor) and reports:

* per constraint type: verdicts, cases affected, money moved;
* re-measurement of the Phase 2 text-rule violations with the same independent
  checks as phase2_reports.py (regex on the request text, not the constraint objects);
* A3 flags (budget-only binding, >2x past spend);
* rule-like sentences in scored requests that no constraint type covers.

Lives under tests/ because it imports the regex fixtures, which production code must never import.
Scored case IDs appear only in the generated report. Run: .venv/bin/python -I code/tests/analysis/phase3_reports.py
"""
from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parents[1]
sys.path.insert(0, str(CODE))
sys.path.insert(1, str(CODE / "tests"))
sys.path.append(str(CODE / "docs" / "investigation"))  # appended: its inspect.py would shadow the stdlib

from config.settings import REPORTS_DIR  # noqa: E402
from core.constraint_verifier import verify  # noqa: E402
from core.constraints import KINDS  # noqa: E402
from core.snapshot import build_snapshot  # noqa: E402
from data_pipeline.probe import probe_on_snapshot  # noqa: E402
from data_pipeline.warehouse import load_tables  # noqa: E402
from fixtures.constraint_fixtures import extract  # noqa: E402
from optimisation.solver import solve  # noqa: E402
from taxonomy_rules import classify  # noqa: E402

INTENT_OF = {"min_outcomes": "min_evidence_gate", "shared_cap": "shared_cap_rollout",
             "whole_block": "block_projection (+ contribution full bookings)",
             "conditional_test": "conditional_followup_test", "creative_requirement": "creative_gated_placement",
             "reference_evidence": "benchmark_reference", "value_terms": "contribution_booking",
             "quality_floor": "audited_quality_floor", "source_precedence": "reconciliation",
             "worst_case_rate": "(worst-case audit template)", "projected_options": "(fixed booking options template)"}
EFFECT = {"min_outcomes": "removes pairs below N", "shared_cap": "caps Σ over the named ads",
          "whole_block": "one whole block at its price", "conditional_test": "none (test verdict only)",
          "creative_requirement": "removes ads failing / not verifiable", "reference_evidence": "none (comparability)",
          "value_terms": "re-ranks net value", "quality_floor": "removes pairs failing / pending the floor",
          "source_precedence": "changes which report counts",
          "worst_case_rate": "releases a pending pair only if the worst case passes",
          "projected_options": "books the best feasible set of fixed options"}

HANDLED = [  # (label, pattern, kinds that must be present in the case for the label to apply)
    ("whole_block (same rule)", re.compile(r"partial blocks|at most one|positive (net )?value|fixed reservations|"
                                           r"whole bookings|signed (block quotes|booking|reservations)", re.I), {"whole_block"}),
    ("engine: request guardrail", re.compile(r"ceiling|service limit|limit\b", re.I), set()),
    ("engine: success-event definition", re.compile(r"^(count|credit|a .{0,80} counts|only eligible|a claim counts)", re.I), set()),
    ("quality_floor (same rule)", re.compile(r"^(divide audited|the audit includes|this booking audit)", re.I), {"quality_floor"}),
    ("creative_requirement (ask to explain)", re.compile(r"must (survive|be retained|be displayed)|must be di", re.I), set()),
]

RULE_WORDS = re.compile(r"\b(require|requires|must|only if|at most|at least|no partial|cannot|do not|don't|"
                        r"never|worst-case|ceiling|cap|limit|minimum|maximum)\b", re.I)


def _shared_cap_violation(r, alloc_map):
    q, asof = r.question, r.as_of
    caps = [(d, float(v)) for d, v in re.findall(r"effective on (\d{4}-\d{2}-\d{2}) (?:was|is) \$(\d+(?:\.\d+)?)", q)
            if d <= asof]
    ads = set(re.findall(r"ad_\d+", q.split("together")[0]))
    if not caps:
        return None
    cap = max(caps)[1]
    spent = sum(a for (ad, _), a in alloc_map.items() if ad in ads)
    return (cap, spent) if spent > cap + 1e-9 else None


def _block_violation(snap, alloc_map):
    blocks = {(ad, sid): l.max_spend_usd for (sid, ad), l in snap.limits.items()}
    whole = len(alloc_map) <= 1 and all(blocks.get(k) == a for k, a in alloc_map.items())
    return None if whole else sorted(alloc_map.items())


def main() -> None:
    T = load_tables()
    scored = [r for r in T.requests.values() if not r.is_sample]
    uncapped = {r.case_id for r in scored
                if any(s.eligible and s.max_spend_usd is None for s in T.scopes_by_case.get(r.case_id, []))}
    per_kind = {k: collections.Counter() for k in KINDS}
    cases_kind = {k: set() for k in KINDS}
    moved_kind = {k: set() for k in KINDS}
    dollars_kind = collections.Counter()
    reasons = collections.Counter()
    excl_cases = collections.defaultdict(set)
    sc_rows, bl_rows = [], []
    flags = collections.Counter()
    zeroed_by_creative = set()
    uncovered = collections.Counter()
    handled = collections.Counter()
    uncovered_ex = {}
    for r in scored:
        s = build_snapshot(T, r.case_id)
        cs = extract(s)
        v = verify(cs, s)
        base = solve(s)
        full = solve(s, verified=v)
        bmap, fmap = base.allocation_map(), full.allocation_map()
        probe_alloc, _ = probe_on_snapshot(s)
        pmap = {(ad, sid): a for ad, sid, a in probe_alloc}
        for d in v.verdicts:
            per_kind[d.kind][d.status] += 1
            cases_kind[d.kind].add(r.case_id)
        for k in {d.kind for d in v.verdicts if d.status == "applied"}:
            only = solve(s, [c for c in cs if c.kind == k])
            omap = only.allocation_map()
            if omap != bmap:
                moved_kind[k].add(r.case_id)
                dollars_kind[k] += sum(abs(omap.get(x, 0) - bmap.get(x, 0)) for x in set(omap) | set(bmap)) / 2
        for e in full.ledger:
            reasons[(e.fate, e.reason)] += 1
            excl_cases[e.reason].add(r.case_id)
        flags.update(full.flags)
        if bmap and not fmap and any(e.reason == "creative_unverified" for e in full.ledger):
            zeroed_by_creative.add(r.case_id)
        intent = classify(r.question)
        if intent == "shared_cap_rollout":
            sc_rows.append((r.case_id, r.case_id in uncapped, _shared_cap_violation(r, pmap),
                            _shared_cap_violation(r, fmap)))
        if intent == "block_projection" or any(c.kind == "whole_block" for c in cs):
            bl_rows.append((r.case_id, intent, r.case_id in uncapped, _block_violation(s, pmap), _block_violation(s, fmap)))
        # rule-like sentences no extracted span covers
        spans = " ".join(c.span or "" for c in cs)
        kinds = {c.kind for c in cs}
        for sent in re.split(r"(?<=[.?])\s+", r.question):
            if not RULE_WORDS.search(sent):
                continue
            if sent in spans:
                handled["covered by an extracted span"] += 1
                continue
            label = next((lab for lab, pat, need in HANDLED if pat.search(sent) and need <= kinds), None)
            if label:
                handled[label] += 1
                continue
            key = re.sub(r"\d+(?:\.\d+)?|ad_\d+|delivery_\d+", "#", sent)[:90]
            uncovered[key] += 1
            uncovered_ex.setdefault(key, (r.case_id, sent))

    out = ["# Constraint impact on the scored cases (Phase 3)", "",
           "Generated by `code/docs/investigation/phase3_reports.py`. Constraints come from the hand-written "
           "fixtures in `code/tests/fixtures/constraint_fixtures.py` (regex stand-in for the Phase 4 extractor) "
           "and pass through `core/constraint_verifier.py` like any extracted constraint. Plans are compared with "
           "the same engine run without constraints.", "",
           "## Constraint types", "",
           "| Type | Taxonomy intent | Scored cases with it | applied | redundant | inactive | rejected | "
           "Cases where it alone changes the plan | $ moved | Solver effect |",
           "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for k in KINDS:
        c = per_kind[k]
        out.append(f"| `{k}` | {INTENT_OF[k]} | {len(cases_kind[k])} | {c['applied']} | {c['redundant']} | "
                   f"{c['inactive']} | {c['rejected']} | {len(moved_kind[k])} | {dollars_kind[k]:,.0f} | {EFFECT[k]} |")
    out += ["", "`inactive` for shared_cap = the superseded earlier statement in each case (the later one in force "
            "is `applied`). `$ moved` = half the L1 distance between the allocations with and without that type alone.", ""]

    out += ["## Re-measuring the Phase 2 text-rule violations", "",
            "Same independent checks as `phase2_reports.py` (regex on the request text and the limit table), "
            "applied to the Phase 2 probe and to the Phase 3 engine with constraints.", ""]
    sc_sub = [x for x in sc_rows if x[1]]
    out.append(f"- **Shared cap**, Phase 2 subset (uncapped cases, {len(sc_sub)}): probe exceeds the cap in "
               f"**{sum(1 for x in sc_sub if x[2])}**; engine with constraints: **{sum(1 for x in sc_sub if x[3])}**.")
    out.append(f"- **Shared cap**, all {len(sc_rows)} scored cases of the family: probe **{sum(1 for x in sc_rows if x[2])}**; "
               f"engine with constraints **{sum(1 for x in sc_rows if x[3])}**.")
    bp = [x for x in bl_rows if x[1] == "block_projection"]
    bpu = [x for x in bp if x[2]]
    out.append(f"- **Indivisible blocks**, Phase 2 subset (uncapped block_projection cases, {len(bpu)}): probe mis-books "
               f"**{sum(1 for x in bpu if x[3])}**; engine with constraints: **{sum(1 for x in bpu if x[4])}**.")
    out.append(f"- **Indivisible blocks**, block_projection family ({len(bp)} cases, the Phase 2 set): probe mis-books "
               f"**{sum(1 for x in bp if x[3])}**; engine with constraints: **{sum(1 for x in bp if x[4])}**.")
    out.append(f"- **Indivisible blocks**, every scored case with a whole-block rule ({len(bl_rows)}): probe "
               f"**{sum(1 for x in bl_rows if x[3])}**; engine with constraints **{sum(1 for x in bl_rows if x[4])}**.")
    bad = [x for x in sc_rows if x[3]] + [x for x in bl_rows if x[4]]
    out.append(f"- Remaining violations: " + (", ".join(str(x[0]) for x in bad) if bad else "**none**") + ".")
    out.append("")

    out += ["## Ledger reasons across the 500 scored plans (with constraints)", "",
            "| Fate | Reason | Pairs | Cases |", "| --- | --- | ---: | ---: |"]
    for (fate, reason), n in sorted(reasons.items(), key=lambda t: (t[0][0], -t[1])):
        out.append(f"| {fate} | `{reason}` | {n} | {len(excl_cases[reason])} |")
    out += ["", "## A3 flags", "",
            f"- Funded pairs where only the budget binds (`budget_only_binding`): in **{flags['budget_only_binding']}** plans.",
            f"- Allocations above 2× the pair's past spend (`linear_returns_caveat`): in **{flags['linear_returns_caveat']}** plans.",
            "",
            "## Creative rules before Phase 5", "",
            f"- Pairs held as `creative_unverified` (visual rule, no media card yet): **{reasons[('excluded', 'creative_unverified')]}** "
            f"in **{len(excl_cases['creative_unverified'])}** cases; `creative_failed` on copy/CTA: "
            f"**{reasons[('excluded', 'creative_failed')]}**.",
            f"- Cases whose whole allocation is held only because a visual rule cannot be checked yet: **{len(zeroed_by_creative)}**. "
            "These are the Phase 5 dependency: media cards will turn `creative_unverified` into pass/fail.", "",
            "## Rule-like sentences not covered by any constraint type", "",
            "Sentences with rule words (require, must, only if, at most, cap, limit, ...) that no extracted span covers, "
            "grouped by template (numbers and IDs masked). Many are already enforced by the base engine "
            "(request guardrail, A2); the rest are listed in the Phase 3 report as uncovered.", "",
            "| Handled by | Sentences |", "| --- | ---: |"]
    out += [f"| {k} | {n} |" for k, n in handled.most_common()]
    out += [f"| **not covered** | {sum(uncovered.values())} |", "",
            "Not covered, by template:", "",
            "| Sentences | Template (masked) | Example |", "| ---: | --- | --- |"]
    for key, n in uncovered.most_common(40):
        cid, sent = uncovered_ex[key]
        out.append(f"| {n} | {key.replace('|', '/')} | {cid}: {sent[:140].replace('|', '/')} |")
    out += ["", "Templates handled since Phase 3 by types 10-11: the worst-case audit gate (`worst_case_rate`) and "
            "fixed projected booking options (`projected_options`). Test-price sentences are inputs to "
            "`optimisation/test_costing.py`, extracted in Phase 4; they never move today's money."]
    REPORTS_DIR.mkdir(exist_ok=True)
    (REPORTS_DIR / "constraint_impact.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"wrote {REPORTS_DIR / 'constraint_impact.md'}")


if __name__ == "__main__":
    main()
