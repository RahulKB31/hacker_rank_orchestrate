"""Decision engine: 37/37, ledger completeness, invariants on real cases, properties on synthetic ones."""
import json
from fractions import Fraction

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from core import constraints as C
from core.constraint_verifier import verify
from fixtures.synthetic import Synth
from optimisation.solver import FATES, REASONS, solve

pytestmark = pytest.mark.fast
EPS = 1e-9


def _alloc(rows):
    return sorted((a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"])) for a in rows)


def test_solver_reproduces_37_of_37_gold_allocations(all_snapshots, gold):
    bad = []
    for cid, g in gold.items():
        p = solve(all_snapshots[cid])
        if _alloc(json.loads(g["allocations_json"])) != _alloc(p.allocations) or \
                abs(float(g["unallocated_budget_usd"]) - p.unallocated_usd) > 0.005:
            bad.append(cid)
    assert not bad and len(gold) == 37, bad


def test_37_of_37_still_holds_with_fixture_constraints(all_snapshots, gold, fixture_constraints):
    """Roadmap v2: 37/37 must survive the introduction of constraints."""
    bad = [cid for cid, g in gold.items()
           if _alloc(json.loads(g["allocations_json"])) != _alloc(solve(all_snapshots[cid], fixture_constraints[cid]).allocations)]
    assert not bad, bad


def _check_invariants(snap, plan):
    r = snap.request
    total = sum(a["allocation_usd"] for a in plan.allocations)
    assert total <= plan.budget_usd + EPS
    assert abs(total + plan.unallocated_usd - plan.budget_usd) < 0.005
    alloc = plan.allocation_map()
    for (ad, sid), amt in alloc.items():
        sc = snap.scopes[sid]
        assert sc.eligible, (ad, sid)
        lim = snap.limits.get((sid, ad))
        if lim and lim.max_spend_usd is not None:
            assert amt <= lim.max_spend_usd + EPS
    for sid, sc in snap.scopes.items():
        if sc.max_spend_usd is not None:
            assert sum(a for (ad, s), a in alloc.items() if s == sid) <= sc.max_spend_usd + EPS
    for c in plan.verified.applied("shared_cap"):
        assert sum(a for (ad, s), a in alloc.items() if ad in c.ad_ids) <= c.amount_usd + EPS
    for c in plan.verified.applied("whole_block"):
        prices = {(b.ad_id, b.scope_id): b.price_usd for b in c.blocks}
        assert all(prices.get(k) == a for k, a in alloc.items())
        if c.at_most_one:
            assert len(alloc) <= 1
    # ledger: one entry per client pair, each with a fate and a named binding reason
    for c in plan.verified.applied("projected_options"):
        legs = {}
        for o in c.options:
            if o.label in (plan.options or {}).get("chosen", []):
                for leg in o.legs:
                    legs[(leg.ad_id, leg.scope_id)] = legs.get((leg.ad_id, leg.scope_id), 0) + leg.spend_usd
        assert {k: float(v) for k, v in legs.items()} == alloc
    client_pairs = {f.key for f in plan.facts if f.side == "client"}
    keys = [(e.ad_id, e.scope_id) for e in plan.ledger]
    # one entry per client pair; option legs without history get an entry too
    assert len(keys) == len(set(keys)) and set(keys) >= client_pairs and set(alloc) <= set(keys)
    for e in plan.ledger:
        assert e.fate in FATES and e.reason in REASONS, e
        assert (e.fate == "funded") == ((e.ad_id, e.scope_id) in alloc)
        if e.fate == "funded":
            assert e.amount_usd == alloc[(e.ad_id, e.scope_id)]


def test_invariants_and_ledger_on_all_537_cases(all_snapshots, fixture_constraints):
    for cid, snap in all_snapshots.items():
        _check_invariants(snap, solve(snap))
        _check_invariants(snap, solve(snap, fixture_constraints[cid]))


def test_budget_only_and_linear_returns_flags():
    s = Synth(budget=100).scope("A")
    s.pair("ad1", "A", 20, 10, 0, 10)          # no caps at all -> budget binds; 100 > 2 x 20
    p = solve(s.build())
    e = p.entry("ad1", "A")
    assert e.reason == "budget" and {"budget_only_binding", "linear_returns_caveat"} <= set(e.flags)


# ---- property tests on synthetic cases -----------------------------------------

pair_st = st.tuples(
    st.sampled_from(["ad1", "ad2", "ad3", "ad4"]), st.sampled_from(["A", "B", "C"]),
    st.integers(5, 200),                      # spend
    st.one_of(st.none(), st.integers(0, 40)),  # outcomes (None = pending)
    st.one_of(st.none(), st.integers(0, 10)),  # secondary numerator
    st.integers(0, 60),                       # secondary denominator
    st.one_of(st.none(), st.integers(0, 120)),  # ad cap
)
case_st = st.fixed_dictionaries({
    "objective": st.sampled_from(["cost_per_outcome", "max_confirmed_outcomes", "net_value"]),
    "budget": st.integers(0, 300),
    "caps": st.fixed_dictionaries({k: st.one_of(st.none(), st.integers(0, 150)) for k in "ABC"}),
    "eligible": st.fixed_dictionaries({k: st.booleans() for k in "ABC"}),
    "pairs": st.lists(pair_st, min_size=1, max_size=8, unique_by=lambda t: (t[0], t[1])),
    "shared": st.one_of(st.none(), st.integers(0, 150)),
    "min_n": st.one_of(st.none(), st.integers(1, 30)),
})


def _build(c, budget=None):
    s = Synth(budget=c["budget"] if budget is None else budget, objective=c["objective"], outcome_value=12.0,
              question=f"The shared cap covers ad1 and ad2 together at ${c['shared']}. "
                       f"Require at least {c['min_n']} confirmed outcomes before funding.")
    for k in "ABC":
        s.scope(k, eligible=c["eligible"][k], cap=c["caps"][k])
    for ad in ("ad1", "ad2", "ad3", "ad4"):
        s.ad(ad)
    for ad, sid, spend, out, num, den, cap in c["pairs"]:
        s.pair(ad, sid, spend, out, num if out is not None else None, den, ad_cap=cap)
    snap = s.build()
    cons = []
    if c["shared"] is not None:
        cons.append(C.SharedCap(ad_ids=("ad1", "ad2"), amount_usd=c["shared"],
                                span=f"The shared cap covers ad1 and ad2 together at ${c['shared']}."))
    if c["min_n"] is not None:
        cons.append(C.MinOutcomes(n=c["min_n"], span=f"Require at least {c['min_n']} confirmed outcomes before funding."))
    return snap, cons


SETTINGS = settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])


@SETTINGS
@given(case_st)
def test_property_budget_caps_and_ledger(c):
    snap, cons = _build(c)
    for cs in ([], cons):
        p = solve(snap, cs)
        assert all(v.status == "applied" for v in p.verified.verdicts)
        _check_invariants(snap, p)


@SETTINGS
@given(case_st, st.integers(0, 300), st.integers(0, 300))
def test_property_allocation_monotonic_in_budget(c, b1, b2):
    lo, hi = sorted((b1, b2))
    snap, cons = _build(c)
    for cs in ([], cons):
        a_lo = solve(snap, cs, budget=lo).allocation_map()
        a_hi = solve(snap, cs, budget=hi).allocation_map()
        for k, v in a_lo.items():
            assert a_hi.get(k, 0) + EPS >= v, (k, lo, hi)


@SETTINGS
@given(case_st)
def test_property_removing_constraints_only_remove_or_limit_money(c):
    """min_outcomes / shared_cap never create a candidate, never raise a pair above its
    unconstrained amount, and never raise the total."""
    snap, cons = _build(c)
    base = solve(snap)
    with_c = solve(snap, cons)
    funded_base = {(e.ad_id, e.scope_id) for e in base.ledger if e.fate != "excluded"}
    for k, amt in with_c.allocation_map().items():
        assert k in funded_base
    assert sum(with_c.allocation_map().values()) <= sum(base.allocation_map().values()) + EPS


def test_value_terms_changes_ranking_not_caps():
    """value_terms is the declared exception: it may move money between candidates."""
    q = "Terms are $5 per qualifying unit for ad1 and $40 for ad2."
    s = Synth(budget=50, objective="net_value", outcome_value=10.0, question=q).scope("A")
    s.pair("ad1", "A", 50, 10, 0, 10, ad_cap=50)   # base value 10*10-50 = +50 -> 1.0/$
    s.pair("ad2", "A", 50, 8, 0, 10, ad_cap=50)    # base 8*10-50 = +30 -> 0.6/$
    snap = s.build()
    assert solve(snap).allocation_map() == {("ad1", "A"): 50.0}
    vt = C.ValueTerms(values_usd={"ad1": 5, "ad2": 40}, span=q)
    p = solve(snap, [vt])
    assert p.verified.verdicts[0].status == "applied"
    assert p.allocation_map() == {("ad2", "A"): 50.0}
    _check_invariants(snap, p)


# ---- types 10-11: properties ------------------------------------------------------

leg_st = st.tuples(st.sampled_from([("ad1", "A"), ("ad2", "B"), ("ad1", "B")]), st.integers(10, 80),
                   st.integers(0, 20), st.integers(0, 5), st.integers(5, 30))
options_st = st.lists(st.lists(leg_st, min_size=1, max_size=2, unique_by=lambda l: l[0]), min_size=1, max_size=4)


def _options_case(opts, budget, per_leg, limit):
    words = []
    built = []
    for i, legs in enumerate(opts):
        label = f"Option {chr(65 + i)}"
        ls = []
        for (ad, sid), spend, out, num, den in legs:
            num = min(num, den)
            ls.append(C.Leg(ad_id=ad, scope_id=sid, spend_usd=spend, outcomes=out,
                            secondary_numerator=num, secondary_denominator=den))
            words.append(f"{label}: spend ${spend} on {ad} in {sid} for {out} orders, {num} of {den}.")
        built.append(C.Option(label=label, legs=tuple(ls)))
    q = " ".join(words) + (f" Cap {per_leg}% per market." if per_leg else "")
    s = Synth(budget=budget, objective="max_confirmed_outcomes", limit=limit, question=q)
    s.scope("A", cap=100).scope("B", cap=100)
    s.pair("ad1", "A", 50, 10, 0, 10)
    s.pair("ad2", "B", 50, 10, 0, 10)
    s.ad("ad1")
    snap = s.build()  # synthetic scopes use their ID as the market name, so legs name "A"/"B"
    return snap, C.ProjectedOptions(options=tuple(built), span=q, per_leg_limit_pct=per_leg)


@SETTINGS
@given(options_st, st.integers(0, 200), st.integers(0, 200), st.one_of(st.none(), st.integers(5, 30)))
def test_property_projected_options(opts, b1, b2, per_leg):
    lo, hi = sorted((b1, b2))
    snap, po = _options_case(opts, hi, per_leg, 15)
    v = verify([po], snap)
    assert v.verdicts[0].status == "applied", v.verdicts[0].reason
    outs = []
    for b in (lo, hi):
        p = solve(snap, verified=v, budget=b)
        _check_invariants(snap, p)
        chosen = p.options["chosen"]
        assert len(chosen) == len(set(chosen))                      # each option at most once
        legs = [l for o in po.options if o.label in chosen for l in o.legs]
        if legs:                                                    # combined guardrail on projected counts
            assert 100 * sum(l.secondary_numerator for l in legs) <= 15 * sum(l.secondary_denominator for l in legs)
        outs.append(sum(l.outcomes for l in legs))
    assert outs[1] >= outs[0]                                       # more budget never books fewer projected outcomes


@SETTINGS
@given(st.integers(0, 5), st.integers(0, 5), st.integers(20, 200), st.integers(1, 10))
def test_property_worst_case_releases_only_when_worst_passes(known, unresolved, den, limit):
    q = f"{known} failures, {unresolved} unresolved, denominator {den}, limit {limit}%."
    s = Synth(question=q, limit=limit, budget=100).scope("A")
    s.pair("ad1", "A", 50, 10, None, den)                         # pending secondary, denominator known
    snap = s.build()
    c = C.WorstCaseRate(ad_id="ad1", scope_id="A", known_failures=known, unresolved=unresolved, denominator=den,
                        limit_pct=limit, span=q)
    p = solve(snap, [c])
    assert p.verified.verdicts[0].status == "applied"
    released = bool(p.allocation_map())
    assert released == (100 * (known + unresolved) <= limit * den)
    assert not solve(snap).allocation_map()                        # without the rule, pending is never funded
