"""Deterministic narrative: a template Draft built from the solver ledger and comparisons.

Used by `main.py --no-llm` (safety CSV) and whenever the analyst fails validation after
its repairs. Every value goes through a placeholder, so the same validator applies.
"""
from __future__ import annotations

from collections import Counter

from agent.assemble import CaseContext, Draft, Finding
from optimisation.solver import REASONS


def _has(ctx: CaseContext, key: str) -> bool:
    return ctx.registry.values.get(key) is not None


def _where(ctx: CaseContext, scope_id: str) -> str:
    sc = ctx.snap.scopes.get(scope_id)
    return (sc.region or sc.country) if sc else scope_id


def rationale(ctx: CaseContext) -> str:
    plan, r = ctx.plan, ctx.snap.request
    parts = []
    funded = [e for e in plan.ledger if e.fate == "funded"]
    for e in sorted(funded, key=lambda e: (e.rank or 0)):
        k = f"{e.ad_id}@{e.scope_id}"
        bits = [f"Fund {e.ad_id} in {_where(ctx, e.scope_id)} with [[{k}.alloc]]"]
        if r.objective == "cost_per_outcome" and _has(ctx, f"{k}.primary"):
            bits.append(f"at [[{k}.primary]] per qualifying outcome")
        elif _has(ctx, f"{k}.outcomes"):
            bits.append(f"after [[{k}.outcomes]] confirmed outcomes")
        if _has(ctx, f"{k}.rate"):
            bits.append(f"with [[secondary]] at [[{k}.rate]]")
        parts.append(" ".join(bits) + f"; {REASONS[e.reason]}.")
    if not funded:
        parts.append("No placement has settled evidence that meets the objective and the [[limit]] limit, "
                     "so nothing is funded.")
    else:
        parts.append("Every funded placement meets the [[limit]] limit on [[secondary]].")
    if plan.unallocated_usd > 0:
        why = Counter(e.reason for e in plan.ledger if e.fate != "funded")
        top = ", ".join(REASONS[k] for k, _ in why.most_common(2)) or "no further eligible candidate"
        parts.append(f"[[unallocated]] of [[budget]] stays unallocated ({top}).")
    pending = [e for e in plan.ledger if e.reason in ("outcome_pending", "secondary_pending")]
    if pending:
        parts.append("Results still pending at the cutoff could change the plan once they settle: "
                     + ", ".join(sorted({f"{e.ad_id} in {_where(ctx, e.scope_id)}" for e in pending})) + ".")
    return " ".join(parts)


def finding(ctx: CaseContext, cid: str) -> str:
    res = ctx.comparisons[cid]
    bits = []
    for a in res.arms:
        k = f"{cid}/{a.arm_id}"
        ad = a.ad_ids[0] if len(a.ad_ids) == 1 else "mixed ads"
        s = f"{a.arm_id} ({ad})"
        if _has(ctx, f"{k}.primary"):
            s += f": [[{k}.primary]] on the primary metric from [[{k}.outcomes]] outcomes and [[{k}.spend]]"
        else:
            s += f": primary result {a.m.primary.status}"
        if _has(ctx, f"{k}.rate"):
            s += f", [[secondary]] [[{k}.rate]]"
        else:
            s += f", [[secondary]] {a.m.secondary.status}"
        bits.append(s)
    text = "; ".join(bits) + "."
    if res.element_credit_allowed:
        text += f" Only the {res.isolated_element} changed, so the result can be credited to it."
    else:
        text += " The arms differ in more than one way or the records disagree with the test design, " \
                "so no single element gets the credit; compare the full ads."
    return text


def template_draft(ctx: CaseContext) -> Draft:
    return Draft(rationale=rationale(ctx),
                 findings=[Finding(comparison_id=c, finding=finding(ctx, c)) for c in ctx.comparisons],
                 source="template")
