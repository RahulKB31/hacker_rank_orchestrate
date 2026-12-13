"""Builds the code-owned parts of an output row; the narrative parts come from a Draft.

Code owns: allocations, unallocated, decision metrics, analyzed-comparison structure
(arms, varied, held_fixed, per-arm results, isolation), proposed-test cost fields,
and the core evidence set. The Draft (LLM or template) supplies only text with
placeholders: rationale, evidence details, comparison findings, creative
recommendations and proposed-test designs. Everything is rendered through the
Registry, so no LLM-typed number reaches the CSV.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from pydantic import BaseModel, Field

from agent.renderer import Registry, build_registry, check_llm_text, day, pct, usd
from core.comparisons import ComparisonResult, analyze
from core.facts import decision_metrics
from core.snapshot import Snapshot
from optimisation.test_costing import cost_test


# ---- Draft: what a narrator (LLM or template) supplies ----------------------------

class EvidenceNote(BaseModel):
    source_id: str
    detail: str


class CreativeRec(BaseModel):
    ad_variant_id: Optional[str] = None
    element: str
    proposed_change: str
    reference: Optional[str] = None
    source_id: Optional[str] = None
    basis_comparison: Optional[str] = Field(None, description="comparison whose result credits this element")


class Finding(BaseModel):
    comparison_id: str
    finding: str


class ProposedTest(BaseModel):
    arms: list[str] = Field(min_length=2)
    varied: list[str] = Field(min_length=1)
    held_fixed: list[str] = Field(min_length=1)
    decision_rule: str


class Draft(BaseModel):
    rationale: str
    evidence: list[EvidenceNote] = []
    findings: list[Finding] = []
    creative: list[CreativeRec] = []
    proposed_tests: list[ProposedTest] = []
    source: str = "template"  # template | llm


@dataclass
class PricedTest:
    """Verified test prices from the request (agent/request_parser.py)."""
    price_per_arm: float
    arms: int = 2
    fees: float = 0
    result_by: Optional[str] = None
    start_on: Optional[str] = None
    run_days: int = 0
    settle_days: int = 0
    span: str = ""


@dataclass
class CaseContext:
    snap: Snapshot
    plan: object
    comparisons: dict[str, ComparisonResult]
    test: Optional[dict] = None
    registry: Registry = field(default_factory=Registry)


def build_context(snap: Snapshot, plan, pricing: Optional[PricedTest] = None) -> CaseContext:
    comps = {cid: analyze(snap, cid) for cid in sorted(snap.comparisons())}
    test = None
    if pricing is not None:
        from datetime import date
        test = cost_test(arms=pricing.arms, price_per_arm=pricing.price_per_arm, available_usd=plan.unallocated_usd,
                         fees=pricing.fees,
                         result_by=date.fromisoformat(pricing.result_by) if pricing.result_by else None,
                         start_on=date.fromisoformat(pricing.start_on) if pricing.start_on else None,
                         run_days=pricing.run_days, settle_days=pricing.settle_days)
        test["price_per_arm_usd"] = pricing.price_per_arm
    return CaseContext(snap, plan, comps, test, build_registry(snap, plan, comps, test))


# ---- code-owned row parts ------------------------------------------------------------

def _arm_json(a) -> dict:
    return {"arm_id": a.arm_id, "delivery_ids": list(a.delivery_ids), "ad_variant_id": a.ad_ids[0] if len(a.ad_ids) == 1 else None,
            "spend_usd": a.m.spend_usd, "qualifying_outcomes": a.m.outcomes,
            "primary": a.m.primary.to_json(), "secondary": a.m.secondary.to_json(),
            **({"secondary_counts": {"numerator": a.m.secondary.numerator, "denominator": a.m.secondary.denominator}}
               if a.m.secondary.denominator is not None else {}),
            **({"pooled": True} if a.pooled else {})}


def analyzed_comparison(res: ComparisonResult, finding: str) -> dict:
    return {
        "status": "analyzed",
        "comparison_id": res.comparison_id,
        "arms": [a.arm_id for a in res.arms],
        "varied": list(res.varied) or ["no recorded difference"],
        "held_fixed": list(res.held_fixed),
        "finding": finding,
        "arm_results": [_arm_json(a) for a in res.arms],
        "arms_meeting_limit": res.arms_meeting_limit,
        "pending_arms": res.pending_arms,
        "isolates_one_element": res.element_credit_allowed,
        **({"isolation_notes": list(res.reasons)} if res.reasons else {}),
    }


def core_evidence(ctx: CaseContext) -> list[tuple[str, str]]:
    """(source_id, detail) for the records every plan relies on, details rendered by code."""
    snap, plan, r = ctx.snap, ctx.plan, ctx.snap.request
    out: list[tuple[str, str]] = [(
        r.case_id,
        f"Request: {r.objective.replace('_', ' ')}, budget {usd(r.budget_usd)}, "
        f"{r.secondary_metric.replace('_', ' ')} {r.secondary_operator} {pct(r.secondary_limit_pct)}, "
        f"evidence cutoff {day(snap.as_of)}.")]
    alloc = plan.allocation_map()
    for sid, sc in sorted(snap.scopes.items()):
        if sc.eligible:
            cap = f" Spend cap {usd(sc.max_spend_usd)}." if sc.max_spend_usd is not None else " No scope cap stated."
            out.append((sid, f"Eligible placement in {sc.region or sc.country}.{cap}"))
    for f in plan.facts:
        if f.side != "client" or not f.eligible:
            continue
        sc = snap.scopes[f.scope_id]
        where = sc.region or sc.country
        for o_id in [s for s in f.m.source_ids if s.startswith("outcome")]:
            st = f.m.outcome_status
            out.append((o_id, f"{where} qualifying outcome report for {f.ad_id}: "
                              + (f"{f.outcomes} outcomes on {usd(f.spend)} spend." if st == "confirmed"
                                 else f"outcomes {st}.")))
        for s_id in f.secondary.source_ids:
            sec = f.secondary
            if sec.status == "confirmed" or (sec.numerator is not None and sec.denominator):
                txt = f"{r.secondary_metric.replace('_', ' ').capitalize()} was {sec.numerator} of {sec.denominator}"
                txt += f" ({pct(sec.value)})." if sec.value is not None else "."
            elif sec.status == "pending":
                txt = f"{r.secondary_metric.replace('_', ' ').capitalize()} is pending" + (
                    f". Expected {day(sec.settles_on)}." if sec.settles_on else ".")
            else:
                txt = f"{r.secondary_metric.replace('_', ' ').capitalize()} is {sec.status}."
            out.append((s_id, txt))
        if f.key in alloc:
            for did in f.m.delivery_ids:
                d = snap.deliveries[did]
                out.append((did, f"{f.ad_id} ran in {where} on {day(d.delivery_date)} and spent {usd(d.spend_usd)}."))
        if f.ad_cap_source and (f.key in alloc or f.ad_cap == 0):
            out.append((f.ad_cap_source, f"{f.ad_id} in {where} is capped at {usd(f.ad_cap)}."))
    for cid, res in ctx.comparisons.items():
        out.append((cid, "Completed comparison of " + " versus ".join(a.arm_id for a in res.arms) + "."))
    seen, uniq = set(), []
    for sid, d in out:
        if sid not in seen:
            seen.add(sid)
            uniq.append((sid, d))
    return uniq


def assemble_row(ctx: CaseContext, draft: Draft) -> dict:
    """Render a Draft into an output row. Raises RenderError on a bad placeholder."""
    reg = ctx.registry
    snap, plan = ctx.snap, ctx.plan
    findings = {f.comparison_id: reg.render(f.finding) for f in draft.findings}
    comparisons = [analyzed_comparison(res, findings.get(cid, "")) for cid, res in ctx.comparisons.items()]
    for t in draft.proposed_tests:
        c = {"status": "proposed", "comparison_id": None, "arms": [reg.render(a) for a in t.arms],
             "varied": [reg.render(v) for v in t.varied], "held_fixed": [reg.render(h) for h in t.held_fixed],
             "decision_rule": reg.render(t.decision_rule)}
        if ctx.test:
            for k in ("estimated_cost_usd", "available_for_test_usd", "fits_budget", "fits_deadline",
                      "affordable_per_arm_usd", "shortfall_per_arm_usd", "shortfall_usd", "expected_result_on"):
                if k in ctx.test:
                    c[k] = ctx.test[k]
        comparisons.append(c)
    creative = []
    for c in draft.creative:
        rec = {"ad_variant_id": c.ad_variant_id, "element": reg.render(c.element),
               "proposed_change": reg.render(c.proposed_change)}
        if c.reference:
            rec["reference"] = reg.render(c.reference)
        if c.source_id:
            rec["source_id"] = c.source_id
        creative.append(rec)
    notes = {e.source_id: reg.render(e.detail) for e in draft.evidence}
    evidence = [{"source_id": sid, "detail": notes.pop(sid, d)} for sid, d in core_evidence(ctx)]
    evidence += [{"source_id": sid, "detail": d} for sid, d in notes.items()]
    for c in creative:
        if c.get("source_id") and c["source_id"] not in {e["source_id"] for e in evidence}:
            evidence.append({"source_id": c["source_id"], "detail": f"Basis for the {c['element']} recommendation."})
    return {
        "case_id": snap.case_id,
        "allocations_json": list(plan.allocations),
        "unallocated_budget_usd": plan.unallocated_usd,
        "decision_metrics_json": decision_metrics(plan.facts),
        "creative_recommendations_json": creative,
        "comparisons_json": comparisons,
        "evidence_refs_json": evidence,
        "rationale": reg.render(draft.rationale),
    }


def draft_text_problems(draft: Draft) -> list[str]:
    """Typed numbers anywhere in LLM-written text."""
    texts = [draft.rationale] + [e.detail for e in draft.evidence] + [f.finding for f in draft.findings]
    for c in draft.creative:
        texts += [c.element, c.proposed_change, c.reference or ""]
    for t in draft.proposed_tests:
        texts += t.arms + t.varied + t.held_fixed + [t.decision_rule]
    return [p for t in texts for p in check_llm_text(t)]
