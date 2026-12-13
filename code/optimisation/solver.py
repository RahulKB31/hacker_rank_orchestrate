"""Decision engine: capped greedy allocation plus an explanation ledger.

Inputs are facts (core/facts.py) and *verified* constraints
(core/constraint_verifier.py). The LLM never reaches this module directly.

Candidate rule (base contract, A5/A6): client pair in an eligible scope, confirmed
outcomes > 0, secondary confirmed and passing, positive remaining caps. Verified
constraints can only remove candidates, limit their room, or (value_terms,
source_precedence) change the facts the ranking reads.

Ranking: cost_per_outcome ascending; max_confirmed_outcomes descending, then CPO;
net_value per dollar of past spend descending. Ties: secondary headroom (safer
first), then ad_id, then scope_id.

Fill: each candidate gets min(ad cap, scope room, every shared-cap room, budget left).
With a verified `whole_block`, only listed blocks are fundable, each at exactly its
price, ranked on floor-projected outcomes; `at_most_one` books a single block.

Every client pair gets one ledger entry with a `fate` and a `reason` from the fixed
vocabularies below; the narrative explains the plan only from this ledger.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Optional, Protocol

from core import stats
from core.constraint_verifier import Verified, verify
from core.facts import Fact, build_facts
from core.snapshot import Snapshot
from schemas.records import Ad

FATES = ("funded", "excluded", "not_funded")
REASONS = {
    # funded: what bound the amount
    "ad_cap": "ad limit in force bound the amount",
    "scope_cap": "scope cap bound the amount",
    "shared_cap": "shared cap across ads bound the amount",
    "budget": "remaining budget bound the amount",
    "block_price": "booked one whole block at its signed price",
    # excluded: why it is not a candidate
    "scope_ineligible": "scope is not eligible",
    "outcome_pending": "qualifying outcomes not settled at as_of",
    "outcome_unavailable": "no usable qualifying-outcome report at as_of",
    "no_outcomes": "zero confirmed qualifying outcomes",
    "secondary_pending": "secondary metric not settled at as_of",
    "secondary_unavailable": "secondary metric missing or zero denominator",
    "secondary_partial_window": "secondary metric covers part of the required window",
    "failed_limit": "secondary metric fails the limit",
    "no_unit_value": "net value has no per-outcome value",
    "below_min_outcomes": "fewer confirmed outcomes than the request requires",
    "quality_floor_failed": "audited rate fails the stated floor",
    "quality_floor_pending": "audited rate not settled at as_of",
    "quality_floor_unavailable": "audited rate missing or zero denominator",
    "creative_failed": "shipped creative does not meet the stated rule",
    "creative_unverified": "creative rule needs media evidence that is not available yet",
    "no_block": "request books whole blocks and this pair has none",
    "cap_zero": "a cap in force is $0",
    "non_positive_value": "projected net value is not positive",
    "projection_unavailable": "no outcomes to project the block from",
    # not_funded: candidate that received nothing
    "budget_exhausted": "ranked below candidates that used the budget",
    "scope_cap_exhausted": "higher-ranked candidates used the scope cap",
    "shared_cap_exhausted": "higher-ranked candidates used the shared cap",
    "block_not_selected": "only one block may be booked and another ranked higher",
    "block_unaffordable": "block price exceeds the remaining budget or cap",
    # worst_case_rate / projected_options
    "worst_case_failed": "secondary pending and its worst case fails the limit",
    "option_booked": "part of the best feasible combination of fixed options",
    "option_not_selected": "in a fixed option that is not part of the best feasible combination",
    "no_option": "request books only fixed options and this pair is in none",
}
INF = None  # marker: no cap


class CreativeEvidence(Protocol):
    def check(self, ad: Ad, kind: str, value: str) -> tuple[Optional[bool], str]: ...


class CopyEvidence:
    """Phase 3 evidence: ad_copy and CTA only.

    PHASE 5 HOOK: media checks (`media_shows`, `media_excludes`) return None here,
    which excludes the ad as `creative_unverified`. Phase 5 replaces this provider
    with one that also reads media cards (OCR/ASR/VLM) and cites the card.
    """

    def check(self, ad: Ad, kind: str, value: str) -> tuple[Optional[bool], str]:
        from core.constraint_verifier import norm
        copy = norm(ad.ad_copy)
        if kind == "copy_contains":
            return norm(value) in copy, f"ad_copy of {ad.ad_id}"
        if kind == "copy_excludes":
            return norm(value) not in copy, f"ad_copy of {ad.ad_id}"
        if kind == "cta_equals":
            return norm(ad.cta) == norm(value), f"CTA of {ad.ad_id} is {ad.cta!r}"
        return None, "needs a media card (Phase 5)"


@dataclass
class LedgerEntry:
    ad_id: str
    scope_id: str
    fate: str
    reason: str
    amount_usd: float = 0.0
    rank: Optional[int] = None
    detail: str = ""
    source_ids: tuple[str, ...] = ()
    flags: tuple[str, ...] = ()
    projected_outcomes: Optional[int] = None


@dataclass
class Plan:
    case_id: str
    budget_usd: float
    allocations: list[dict]
    unallocated_usd: float
    ledger: list[LedgerEntry]
    facts: list[Fact]
    verified: Verified
    flags: list[str] = field(default_factory=list)
    tests: list[dict] = field(default_factory=list)
    options: Optional[dict] = None

    def allocation_map(self) -> dict[tuple[str, str], float]:
        return {(a["ad_variant_id"], a["scope"]["scope_id"]): a["allocation_usd"] for a in self.allocations}

    def entry(self, ad_id: str, scope_id: str) -> Optional[LedgerEntry]:
        return next((e for e in self.ledger if e.ad_id == ad_id and e.scope_id == scope_id), None)


def _cap(x) -> Optional[Fraction]:
    return None if x is None else stats.frac(x)


def _min_cap(*caps: Optional[Fraction]) -> Optional[Fraction]:
    vals = [c for c in caps if c is not None]
    return min(vals) if vals else None


def _exclusion(f: Fact, snap: Snapshot, v: Verified, creative: CreativeEvidence) -> Optional[tuple[str, str]]:
    m = f.m
    if not f.eligible:
        return "scope_ineligible", ""
    if m.outcome_status == "pending":
        return "outcome_pending", f"settles {m.settles_on}" if m.settles_on else ""
    if m.outcome_status != "confirmed":
        return "outcome_unavailable", ", ".join(m.flags)
    if m.outcomes == 0:
        return "no_outcomes", ""
    s = f.secondary
    if s.status == "pending":
        wc = [c for c in v.applied("worst_case_rate") if (c.ad_id, c.scope_id) == f.key]
        if not wc:
            return "secondary_pending", f"settles {s.settles_on}" if s.settles_on else ""
        c = wc[0]
        worst = Fraction(100 * (c.known_failures + c.unresolved), c.denominator)
        if not stats.passes(worst, c.operator, c.limit_pct):
            return "worst_case_failed", f"worst case {stats.display(worst)}% vs {c.operator} {c.limit_pct:g}%"
    elif s.status == "partial_window":
        return "secondary_partial_window", ""
    elif s.status != "confirmed":
        return "secondary_unavailable", ""
    elif not s.meets_limit:
        return "failed_limit", f"{s.value}% vs {s.operator} {s.limit:g}%"
    if f.primary.status != "confirmed":
        return ("no_unit_value", "") if "no_unit_value" in m.flags else ("outcome_unavailable", "")
    for c in v.applied("min_outcomes"):
        if m.outcomes < c.n:
            return "below_min_outcomes", f"{m.outcomes} < {c.n}"
    for q in v.applied("quality_floor"):
        x = m.extra.get(q.metric)
        if x is None or x.status == "unavailable":
            return "quality_floor_unavailable", q.metric
        if x.status == "pending":
            return "quality_floor_pending", q.metric
        if x.status != "confirmed":
            return "quality_floor_unavailable", q.metric
        if not x.meets_limit:
            return "quality_floor_failed", f"{q.metric} {x.value}% vs {q.operator} {q.limit_pct:g}%"
    for cr in v.applied("creative_requirement"):
        governs = (f.ad_id in cr.ad_ids) if cr.ad_ids else (not cr.scope_ids or f.scope_id in cr.scope_ids)
        if cr.scope_ids and f.scope_id not in cr.scope_ids:
            governs = False
        if not governs:
            continue
        ad = snap.ads[f.ad_id]
        for chk in cr.checks:
            ok, why = creative.check(ad, chk.kind, chk.value)
            if ok is None:
                return "creative_unverified", f"{chk.kind}: {chk.value} ({why})"
            if not ok:
                return "creative_failed", f"{chk.kind}: {chk.value} ({why})"
    return None


def _rank_key(f: Fact, objective: str):
    m = f.m
    cpo = stats.ratio(m.spend, m.outcomes)
    if objective == "cost_per_outcome":
        k = (cpo,)
    elif objective == "max_confirmed_outcomes":
        k = (-m.outcomes, cpo)
    else:  # net_value per dollar of past spend
        k = (-(f.primary.exact / m.spend) if m.spend else Fraction(0),)
    return k + (-f.secondary.headroom, f.ad_id, f.scope_id)


def _shared_caps(v: Verified) -> list[tuple[frozenset, Fraction, object]]:
    return [(frozenset(c.ad_ids), stats.frac(c.amount_usd), c) for c in v.applied("shared_cap")]


def solve(snap: Snapshot, constraints=(), *, budget: Optional[float] = None,
          creative: Optional[CreativeEvidence] = None, verified: Optional[Verified] = None) -> Plan:
    """Allocate one case. `budget` overrides the request budget (what-if and property tests)."""
    v = verified if verified is not None else verify(constraints, snap)
    creative = creative or CopyEvidence()
    facts = build_facts(snap, v.fact_options())
    r = snap.request
    total = stats.frac(r.budget_usd if budget is None else budget)
    ledger: list[LedgerEntry] = []
    cands: list[Fact] = []

    blocks = {}
    block_c = v.applied("whole_block")
    for wb in block_c:
        for b in wb.blocks:
            blocks[(b.ad_id, b.scope_id)] = (b, wb)

    options = v.applied("projected_options")
    if options:
        return _solve_options(snap, r, total, facts, v, options[0])

    for f in (f for f in facts if f.side == "client"):
        ex = _exclusion(f, snap, v, creative)
        if ex is None and block_c and f.key not in blocks:
            ex = ("no_block", "")
        if ex is None:
            caps = [_cap(f.ad_cap), _cap(f.scope_cap)]
            if any(c is not None and c <= 0 for c in caps):
                ex = ("cap_zero", f.ad_cap_source or f.scope_id)
        if ex:
            ledger.append(LedgerEntry(f.ad_id, f.scope_id, "excluded", ex[0], detail=ex[1],
                                      source_ids=f.m.source_ids))
        else:
            cands.append(f)

    scope_left = {sid: _cap(s.max_spend_usd) for sid, s in snap.scopes.items()}
    shared = _shared_caps(v)
    shared_left = {i: amt for i, (_, amt, _) in enumerate(shared)}
    left = total
    allocations: list[tuple[str, str, Fraction]] = []

    def room(f: Fact):
        parts = {"ad_cap": _cap(f.ad_cap), "scope_cap": scope_left[f.scope_id], "budget": left}
        for i, (ads, _, _) in enumerate(shared):
            if f.ad_id in ads:
                parts[f"shared_cap#{i}"] = shared_left[i]
        amt = _min_cap(*parts.values())
        binding = [k.split("#")[0] for k, c in parts.items() if c is not None and c == amt]
        return amt, binding

    def take(f: Fact, amt: Fraction):
        nonlocal left
        left -= amt
        if scope_left[f.scope_id] is not None:
            scope_left[f.scope_id] -= amt
        for i, (ads, _, _) in enumerate(shared):
            if f.ad_id in ads:
                shared_left[i] -= amt
        allocations.append((f.ad_id, f.scope_id, amt))

    if block_c:
        scored = []
        for f in cands:
            b, wb = blocks[f.key]
            price = stats.frac(b.price_usd)
            proj = stats.project_outcomes(price, f.m.spend, f.m.outcomes)
            if not proj and r.objective != "max_confirmed_outcomes":
                ledger.append(LedgerEntry(f.ad_id, f.scope_id, "excluded", "projection_unavailable",
                                          source_ids=f.m.source_ids, projected_outcomes=proj))
                continue
            if r.objective == "cost_per_outcome":
                key = (price / proj,)
            elif r.objective == "max_confirmed_outcomes":
                key = (-proj, price)
            else:
                net = proj * f.m.value_per_outcome - price
                if wb.require_positive_net_value or r.objective == "net_value":
                    if net <= 0:
                        ledger.append(LedgerEntry(f.ad_id, f.scope_id, "excluded", "non_positive_value",
                                                  detail=f"projected net {stats.display(net)}",
                                                  source_ids=f.m.source_ids, projected_outcomes=proj))
                        continue
                key = (-net,)
            scored.append((key + (-f.secondary.headroom, f.ad_id, f.scope_id), f, price, proj, wb))
        scored.sort(key=lambda t: t[0])
        booked = 0
        for rank, (_, f, price, proj, wb) in enumerate(scored, 1):
            src = f.m.source_ids + ((blocks[f.key][0].evidence,) if blocks[f.key][0].evidence else ())
            if booked and wb.at_most_one:
                ledger.append(LedgerEntry(f.ad_id, f.scope_id, "not_funded", "block_not_selected", rank=rank,
                                          source_ids=src, projected_outcomes=proj))
                continue
            amt, _ = room(f)
            if amt is not None and amt < price:
                ledger.append(LedgerEntry(f.ad_id, f.scope_id, "not_funded", "block_unaffordable", rank=rank,
                                          detail=f"price {stats.display(price)} > room {stats.display(amt)}",
                                          source_ids=src, projected_outcomes=proj))
                continue
            take(f, price)
            booked += 1
            ledger.append(LedgerEntry(f.ad_id, f.scope_id, "funded", "block_price",
                                      amount_usd=stats.display(price), rank=rank, source_ids=src,
                                      projected_outcomes=proj, flags=("projected",)))
    else:
        cands.sort(key=lambda f: _rank_key(f, r.objective))
        for rank, f in enumerate(cands, 1):
            amt, binding = room(f)
            if amt is None or amt <= 0:
                reason = ("budget_exhausted" if "budget" in binding else
                          "shared_cap_exhausted" if "shared_cap" in binding else "scope_cap_exhausted")
                ledger.append(LedgerEntry(f.ad_id, f.scope_id, "not_funded", reason, rank=rank,
                                          source_ids=f.m.source_ids))
                continue
            take(f, amt)
            flags = []
            if binding == ["budget"] and f.ad_cap is None and f.scope_cap is None:
                flags.append("budget_only_binding")  # A3: say so in the rationale
            if f.m.spend and amt > 2 * f.m.spend:
                flags.append("linear_returns_caveat")  # > 2x past spend on this pair
            if f.secondary.status == "pending":
                flags.append("worst_case_pass")  # released by a verified worst_case_rate
            ledger.append(LedgerEntry(f.ad_id, f.scope_id, "funded", binding[0] if len(binding) == 1 else
                                      _primary_binding(binding), amount_usd=stats.display(amt), rank=rank,
                                      detail="also bound by " + ", ".join(binding[1:]) if len(binding) > 1 else "",
                                      source_ids=f.m.source_ids + ((f.ad_cap_source,) if f.ad_cap_source else ()),
                                      flags=tuple(flags)))

    allocations.sort(key=lambda t: (t[1], t[0]))
    plan = Plan(
        case_id=r.case_id, budget_usd=float(total),
        allocations=[{"ad_variant_id": ad, "scope": {"scope_id": sid}, "allocation_usd": stats.display(a)}
                     for ad, sid, a in allocations],
        unallocated_usd=stats.display(left), ledger=ledger, facts=facts, verified=v,
    )
    plan.flags = sorted({fl for e in ledger for fl in e.flags})
    plan.tests = [evaluate_conditional(c, facts) for c in v.applied("conditional_test")]
    return plan


def _solve_options(snap: Snapshot, r, total: Fraction, facts: list[Fact], v: Verified, po) -> Plan:
    """Choose the best feasible combination of fixed options (each at most once, overlapping
    options never together). Projected counts are signed inputs; history is not re-projected."""
    from itertools import combinations
    opts = list(po.options)
    overlaps = {frozenset(p) for p in po.overlaps}

    def feasible(combo) -> tuple[bool, str]:
        labels = [o.label for o in combo]
        if any(frozenset((a, b)) in overlaps for a, b in combinations(labels, 2)):
            return False, "overlapping options"
        spend: dict[tuple[str, str], Fraction] = {}
        for o in combo:
            for leg in o.legs:
                spend[(leg.ad_id, leg.scope_id)] = spend.get((leg.ad_id, leg.scope_id), Fraction(0)) + stats.frac(leg.spend_usd)
        if sum(spend.values(), Fraction(0)) > total:
            return False, "over budget"
        for (ad, sid), amt in spend.items():
            sc = snap.scopes[sid]
            if not sc.eligible:
                return False, f"{sid} not eligible"
            lim = snap.limits.get((sid, ad))
            if lim and lim.max_spend_usd is not None and amt > stats.frac(lim.max_spend_usd):
                return False, f"{ad}/{sid} above its ad cap"
        for sid in {k[1] for k in spend}:
            cap = snap.scopes[sid].max_spend_usd
            if cap is not None and sum(a for (ad, s), a in spend.items() if s == sid) > stats.frac(cap):
                return False, f"{sid} above its scope cap"
        legs = [leg for o in combo for leg in o.legs]
        if any(leg.secondary_denominator is None for leg in legs):
            return False, "projected secondary counts missing"
        num = sum(leg.secondary_numerator or 0 for leg in legs)
        den = sum(leg.secondary_denominator for leg in legs)
        if not stats.passes(Fraction(100 * num, den), r.secondary_operator, r.secondary_limit_pct):
            return False, "combined projected secondary fails the limit"
        if po.per_leg_limit_pct is not None:
            for leg in legs:
                if not stats.passes(Fraction(100 * (leg.secondary_numerator or 0), leg.secondary_denominator),
                                    r.secondary_operator, po.per_leg_limit_pct):
                    return False, f"{leg.ad_id}/{leg.scope_id} fails the per-market limit"
        return True, ""

    def score(combo):
        legs = [leg for o in combo for leg in o.legs]
        out = sum(leg.outcomes for leg in legs)
        spend = sum((stats.frac(leg.spend_usd) for leg in legs), Fraction(0))
        if r.objective == "cost_per_outcome":
            k = (spend / out if out else Fraction(10 ** 9),)
        elif r.objective == "net_value":
            unit = stats.frac(r.outcome_value_usd or 0) - stats.frac(r.incentive_cost_usd or 0)
            k = (-(out * unit - spend),)
        else:
            k = (-out,)
        return k + (spend, tuple(sorted(o.label for o in combo)))

    best, why_not = None, {}
    for n in range(1, len(opts) + 1):
        for combo in combinations(opts, n):
            ok, why = feasible(combo)
            if not ok:
                why_not[tuple(o.label for o in combo)] = why
                continue
            if best is None or score(combo) < score(best):
                best = combo
    chosen = {}
    for o in best or ():
        for leg in o.legs:
            k = (leg.ad_id, leg.scope_id)
            chosen[k] = chosen.get(k, Fraction(0)) + stats.frac(leg.spend_usd)
    in_options = {(leg.ad_id, leg.scope_id) for o in opts for leg in o.legs}
    ledger = []
    fact_keys = {f.key for f in facts if f.side == "client"}
    for key in sorted(fact_keys | in_options, key=lambda k: (k[1], k[0])):
        f = next((x for x in facts if x.key == key), None)
        sids = f.m.source_ids if f else ()
        label = ", ".join(o.label for o in (best or ()) if any((l.ad_id, l.scope_id) == key for l in o.legs))
        if key in chosen:
            ledger.append(LedgerEntry(key[0], key[1], "funded", "option_booked", amount_usd=stats.display(chosen[key]),
                                      detail=label, source_ids=sids, flags=("projected",)))
        elif key in in_options:
            ledger.append(LedgerEntry(key[0], key[1], "not_funded", "option_not_selected", source_ids=sids))
        else:
            ledger.append(LedgerEntry(key[0], key[1], "excluded", "no_option", source_ids=sids))
    spent = sum(chosen.values(), Fraction(0))
    plan = Plan(case_id=r.case_id, budget_usd=float(total),
                allocations=[{"ad_variant_id": ad, "scope": {"scope_id": sid}, "allocation_usd": stats.display(a)}
                             for (ad, sid), a in sorted(chosen.items(), key=lambda t: (t[0][1], t[0][0]))],
                unallocated_usd=stats.display(total - spent), ledger=ledger, facts=facts, verified=v)
    plan.flags = ["projected"] if chosen else []
    plan.tests = [evaluate_conditional(c, facts) for c in v.applied("conditional_test")]
    plan.options = {"chosen": [o.label for o in best or ()],
                    "rejected": {" + ".join(k): w for k, w in why_not.items()}}
    return plan


def _primary_binding(binding: list[str]) -> str:
    """Several caps equal: report the most specific one (ad > shared > scope > budget)."""
    for k in ("ad_cap", "shared_cap", "scope_cap", "budget"):
        if k in binding:
            return k
    return binding[0]


def evaluate_conditional(c, facts: list[Fact]) -> dict:
    """conditional_test(settled_zero): recommend the test only if every client delivery of
    the ad has settled and the pooled count is zero. Never moves money."""
    fs = [f for f in facts if f.side == "client" and f.ad_id == c.ad_id]
    if not fs:
        verdict, why = "undetermined", "no visible delivery of the ad"
    elif any(f.m.outcome_status == "pending" for f in fs):
        verdict, why = "undetermined", "cohort has not settled at as_of"
    elif any(f.m.outcome_status != "confirmed" for f in fs):
        verdict, why = "undetermined", "no usable outcome report"
    elif sum(f.m.outcomes for f in fs) == 0:
        verdict, why = "recommend_test", "settled count is zero"
    else:
        verdict, why = "do_not_recommend", f"settled count is {sum(f.m.outcomes for f in fs)}"
    return {"kind": "conditional_test", "ad_id": c.ad_id, "verdict": verdict, "reason": why,
            "source_ids": sorted({s for f in fs for s in f.m.source_ids})}
