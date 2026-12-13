"""Hard gates for one output row. Independent of how the row was produced.

A gate failure means the row may not be written as is: the analyst gets up to two
repairs, then the deterministic fallback is used. Gates re-derive what they can from
the snapshot instead of trusting the plan object.

Gates:
  schema       columns, JSON arrays, required keys, status vocabularies
  allocation   rows equal the solver plan; budget arithmetic; non-negative
  eligibility  funded pairs are client pairs in eligible scopes with settled, positive outcomes
  caps         scope caps and ad limits in force are respected
  guardrail    no funded pair fails the secondary limit (pending only with a worst-case pass)
  metrics      decision metrics equal the facts; pending/unavailable carry null values
  citations    every cited ID is in the case snapshot (visible at as_of); arms match records
  numbers      every number in narrative text is a rendered fact value (or 0)
  tests        proposed tests: null ID, two or more arms, a decision rule, price fields from code
  credit       an element gets credit only from an isolated single-change comparison
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from fractions import Fraction

from agent.renderer import numbers_in
from core import stats
from core.comparisons import analyze
from core.facts import decision_metrics
from core.snapshot import Snapshot
from serialization.csv_writer import JSON_COLUMNS, header

PRIMARY_STATUSES = {"confirmed", "pending", "unavailable", "partial_window", "projected"}
TEST_PRICE_FIELDS = ("estimated_cost_usd", "available_for_test_usd", "fits_budget", "fits_deadline")
EPS = Fraction(1, 100)


@dataclass
class GateReport:
    case_id: str
    failures: list[tuple[str, str]] = field(default_factory=list)

    def fail(self, gate: str, msg: str) -> None:
        self.failures.append((gate, msg))

    @property
    def ok(self) -> bool:
        return not self.failures

    def gates_failed(self) -> list[str]:
        return sorted({g for g, _ in self.failures})

    def as_feedback(self) -> str:
        return "\n".join(f"[{g}] {m}" for g, m in self.failures)


def _f(x) -> Fraction:
    return stats.frac(x)


def validate(row: dict, snap: Snapshot, plan, ctx=None, draft=None) -> GateReport:
    rep = GateReport(snap.case_id)
    _schema(row, rep)
    if not rep.ok:
        return rep
    _allocation(row, snap, plan, rep)
    _metrics(row, plan, rep)
    _citations(row, snap, rep)
    _numbers(row, snap, ctx, rep)
    _tests(row, ctx, rep)
    _credit(row, snap, draft, rep)
    return rep


def _schema(row: dict, rep: GateReport) -> None:
    cols = header()
    if set(row) != set(cols):
        rep.fail("schema", f"columns {sorted(set(row) ^ set(cols))} do not match the header")
        return
    for c in JSON_COLUMNS:
        v = row[c]
        if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
            rep.fail("schema", f"{c} must be an array of objects")
        else:
            try:
                json.dumps(v, allow_nan=False)
            except (TypeError, ValueError) as e:
                rep.fail("schema", f"{c} is not serializable JSON: {e}")
    try:
        float(row["unallocated_budget_usd"])
    except (TypeError, ValueError):
        rep.fail("schema", "unallocated_budget_usd is not a number")
    if not isinstance(row["rationale"], str) or not row["rationale"].strip():
        rep.fail("schema", "rationale is empty")
    for a in row["allocations_json"] if isinstance(row["allocations_json"], list) else []:
        if set(a) != {"ad_variant_id", "scope", "allocation_usd"} or "scope_id" not in a.get("scope", {}):
            rep.fail("schema", f"allocation entry has the wrong keys: {sorted(a)}")
    for m in row["decision_metrics_json"] if isinstance(row["decision_metrics_json"], list) else []:
        for part in ("primary", "secondary"):
            p = m.get(part) or {}
            if p.get("status") not in PRIMARY_STATUSES:
                rep.fail("schema", f"{part} status {p.get('status')!r} is not in the vocabulary")
            if p.get("status") in ("pending", "unavailable") and p.get("value") is not None:
                rep.fail("schema", f"{part} is {p['status']} but carries a value")
        if (m.get("secondary") or {}).get("meets_limit") not in (True, False, None):
            rep.fail("schema", "meets_limit must be true, false or null")
    for c in row["comparisons_json"] if isinstance(row["comparisons_json"], list) else []:
        if c.get("status") not in ("analyzed", "proposed"):
            rep.fail("schema", f"comparison status {c.get('status')!r}")
        for k in ("arms", "varied", "held_fixed"):
            if not isinstance(c.get(k), list) or not all(isinstance(x, str) for x in c.get(k) or [None]):
                rep.fail("schema", f"comparison {k} must be a list of strings")
    for e in row["evidence_refs_json"] if isinstance(row["evidence_refs_json"], list) else []:
        if not e.get("source_id") or not isinstance(e.get("detail"), str):
            rep.fail("schema", "evidence entry needs source_id and detail")
    for c in row["creative_recommendations_json"] if isinstance(row["creative_recommendations_json"], list) else []:
        if not c.get("element") or not c.get("proposed_change"):
            rep.fail("schema", "creative recommendation needs element and proposed_change")


def _allocation(row: dict, snap: Snapshot, plan, rep: GateReport) -> None:
    r = snap.request
    got = {(a["ad_variant_id"], a["scope"]["scope_id"]): _f(a["allocation_usd"]) for a in row["allocations_json"]}
    if len(got) != len(row["allocations_json"]):
        rep.fail("allocation", "a pair is allocated twice")
    want = {k: _f(v) for k, v in plan.allocation_map().items()}
    if got != want:
        rep.fail("allocation", f"allocations differ from the decision engine: {sorted(got.items())} vs {sorted(want.items())}")
    total = sum(got.values(), Fraction(0))
    if any(v <= 0 for v in got.values()):
        rep.fail("allocation", "allocation amounts must be positive")
    if total > _f(r.budget_usd) + EPS:
        rep.fail("allocation", f"allocated {float(total)} exceeds the budget {r.budget_usd}")
    if abs(_f(row["unallocated_budget_usd"]) - (_f(r.budget_usd) - total)) > EPS:
        rep.fail("allocation", "unallocated_budget_usd is not budget minus allocations")
    facts = {f.key: f for f in plan.facts if f.side == "client"}
    by_scope: dict[str, Fraction] = {}
    flags_by_pair = {(e.ad_id, e.scope_id): e.flags for e in plan.ledger}
    for (ad, sid), amt in got.items():
        sc = snap.scopes.get(sid)
        if sc is None:
            rep.fail("eligibility", f"{sid} is not a client scope of this case")
            continue
        if not sc.eligible:
            rep.fail("eligibility", f"{ad} funded in ineligible {sid}")
        ad_rec = snap.ads.get(ad)
        if ad_rec is None or ad_rec.ad_source != "campaign":
            rep.fail("eligibility", f"{ad} is not a client ad")
        f = facts.get((ad, sid))
        if f is None:
            rep.fail("eligibility", f"{ad}@{sid} has no delivery evidence")
            continue
        by_scope[sid] = by_scope.get(sid, Fraction(0)) + amt
        lim = snap.limits.get((sid, ad))
        if lim is not None and lim.max_spend_usd is not None and amt > _f(lim.max_spend_usd) + EPS:
            rep.fail("caps", f"{ad}@{sid} gets {float(amt)} above its ad limit {lim.max_spend_usd}")
        projected = "projected_option" in flags_by_pair.get((ad, sid), ()) or (plan.options is not None)
        if not projected and (f.outcomes is None or f.outcomes <= 0):
            rep.fail("eligibility", f"{ad}@{sid} funded without settled positive outcomes")
        if f.secondary.meets_limit is False:
            rep.fail("guardrail", f"{ad}@{sid} fails the {r.secondary_metric} limit")
        elif f.secondary.meets_limit is None and "worst_case_pass" not in flags_by_pair.get((ad, sid), ()) \
                and not projected:
            rep.fail("guardrail", f"{ad}@{sid} funded while {r.secondary_metric} is {f.secondary.status}")
    for sid, amt in by_scope.items():
        cap = snap.scopes[sid].max_spend_usd
        if cap is not None and amt > _f(cap) + EPS:
            rep.fail("caps", f"{sid} gets {float(amt)} above its cap {cap}")


def _metrics(row: dict, plan, rep: GateReport) -> None:
    want = {(m["ad_variant_id"], m["scope"]["scope_id"]): m for m in decision_metrics(plan.facts)}
    got = {(m.get("ad_variant_id"), (m.get("scope") or {}).get("scope_id")): m for m in row["decision_metrics_json"]}
    if set(got) - set(want):
        rep.fail("metrics", f"decision metrics for pairs without facts: {sorted(set(got) - set(want))}")
    for k, m in got.items():
        w = want.get(k)
        if w is None:
            continue
        for part in ("primary", "secondary"):
            for fld in ("value", "status") + (("meets_limit", "limit", "operator") if part == "secondary" else ()):
                if m[part].get(fld) != w[part].get(fld):
                    rep.fail("metrics", f"{k} {part}.{fld} = {m[part].get(fld)!r}, facts say {w[part].get(fld)!r}")


def _citations(row: dict, snap: Snapshot, rep: GateReport) -> None:
    ids = snap.source_ids()
    for e in row["evidence_refs_json"]:
        if e["source_id"] not in ids:
            rep.fail("citations", f"{e['source_id']} is not a record visible in this case at {snap.as_of}")
    for c in row["creative_recommendations_json"]:
        if c.get("ad_variant_id") is not None and c["ad_variant_id"] not in snap.ads:
            rep.fail("citations", f"creative recommendation names unknown ad {c['ad_variant_id']}")
        if c.get("source_id") is not None and c["source_id"] not in ids:
            rep.fail("citations", f"creative source {c['source_id']} is not visible")
    visible = snap.comparisons()
    reported = set()
    for c in row["comparisons_json"]:
        if c["status"] == "analyzed":
            cid = c.get("comparison_id")
            if cid not in visible:
                rep.fail("citations", f"analyzed comparison {cid} is not visible at {snap.as_of}")
                continue
            reported.add(cid)
            if sorted(c["arms"]) != sorted({a.arm_id for a in visible[cid]}):
                rep.fail("citations", f"{cid} arms {c['arms']} do not match the recorded arms")
            if not (c.get("finding") or "").strip():
                rep.fail("citations", f"{cid} has no finding")
    if set(visible) - reported:
        rep.fail("citations", f"visible completed comparisons not reported: {sorted(set(visible) - reported)}")


def _numbers(row: dict, snap: Snapshot, ctx, rep: GateReport) -> None:
    allowed = {"0"}
    if ctx is not None:
        allowed |= ctx.registry.numbers()
    texts = [("rationale", row["rationale"])]
    texts += [(f"finding {c.get('comparison_id')}", c.get("finding", "")) for c in row["comparisons_json"]]
    texts += [("decision_rule", c.get("decision_rule", "")) for c in row["comparisons_json"]]
    for c in row["creative_recommendations_json"]:
        texts += [("creative", c.get("proposed_change", "")), ("creative", c.get("element", "")),
                  ("creative", c.get("reference") or "")]
    if ctx is None:
        return
    from agent.assemble import core_evidence
    core = dict(core_evidence(ctx))
    for e in row["evidence_refs_json"]:
        if core.get(e["source_id"]) != e["detail"]:
            texts.append((f"evidence {e['source_id']}", e["detail"]))
    for where, t in texts:
        extra = numbers_in(t or "") - allowed
        if extra:
            rep.fail("numbers", f"{where} has numbers not in the fact registry: {sorted(extra)}")


def _tests(row: dict, ctx, rep: GateReport) -> None:
    for c in row["comparisons_json"]:
        if c["status"] != "proposed":
            continue
        if c.get("comparison_id") is not None:
            rep.fail("tests", "a proposed test must have a null comparison_id")
        if len(c.get("arms") or []) < 2:
            rep.fail("tests", "a proposed test needs at least two arms")
        if not (c.get("decision_rule") or "").strip():
            rep.fail("tests", "a proposed test needs a decision_rule")
        test = ctx.test if ctx is not None else None
        for k in TEST_PRICE_FIELDS:
            if k in c and (test is None or c[k] != test.get(k)):
                rep.fail("tests", f"{k} must come from test costing on verified prices")
        if test is not None and "fits_deadline" in test and "fits_deadline" not in c:
            rep.fail("tests", "the request gives a result date, so fits_deadline is required")


def _credit(row: dict, snap: Snapshot, draft, rep: GateReport) -> None:
    for c in row["comparisons_json"]:
        if c["status"] == "analyzed" and c.get("comparison_id") in snap.comparisons():
            iso = analyze(snap, c["comparison_id"]).element_credit_allowed
            if c.get("isolates_one_element") is not None and c["isolates_one_element"] != iso:
                rep.fail("credit", f"{c['comparison_id']} isolation flag disagrees with the records")
    if draft is None:
        return
    for rec in draft.creative:
        if rec.basis_comparison:
            if rec.basis_comparison not in snap.comparisons():
                rep.fail("credit", f"{rec.basis_comparison} is not a visible comparison")
            elif not analyze(snap, rec.basis_comparison).element_credit_allowed:
                rep.fail("credit", f"{rec.basis_comparison} does not isolate one element, so it cannot "
                                   f"credit {rec.element!r}; propose a test instead")
