"""Constraint types: verifier rules, solver effect, and twin requests from the scored set.

Twins are found by query (identical question text once numbers are masked), never
by case ID. For each twin pair the test asserts that the two plans split exactly
where the data differs:
  * if every solver-relevant datum is equal, the plans are identical;
  * every pair whose allocation differs has a differing datum itself, or ranks below
    a pair that does (money freed or taken upstream), or a case-level datum differs.
"""
import re
from collections import defaultdict
from datetime import date

import pytest

from core import constraints as C
from core.comparisons import reference_check
from core.constraint_verifier import verify
from fixtures.constraint_fixtures import extract
from fixtures.synthetic import Synth
from optimisation.solver import solve

pytestmark = pytest.mark.fast


# ---- helpers -------------------------------------------------------------------

@pytest.fixture(scope="session")
def scored(all_snapshots):
    return {cid: s for cid, s in all_snapshots.items() if not s.request.is_sample}


@pytest.fixture(scope="session")
def twin_groups(scored):
    groups = defaultdict(list)
    for cid, s in scored.items():
        groups[re.sub(r"\d+(?:\.\d+)?", "#", s.request.question)].append(cid)
    return [sorted(g) for g in groups.values() if len(g) > 1]


def twins_for(kind, twin_groups, scored, fixture_constraints):
    out = [g for g in twin_groups if all(any(c.kind == kind for c in fixture_constraints[cid]) for cid in g)]
    return [(scored[a], scored[b], fixture_constraints[a], fixture_constraints[b])
            for g in out for a, b in zip(g, g[1:])]


def _align_key(snap, ad, sid):
    sc = snap.scopes[sid]
    return ad, sc.region, sc.audience, sc.platform, sc.channel


def _signature(plan, snap, f):
    e = plan.entry(*f.key)
    excl = e.reason if e.fate == "excluded" else None
    m = f.m
    return (f.eligible, f.scope_cap, f.ad_cap, m.outcome_status, m.outcomes, m.spend, f.secondary.status,
            f.secondary.exact, m.value_per_outcome, tuple(sorted((k, x.status, x.exact) for k, x in m.extra.items())),
            excl, e.projected_outcomes)


def _case_signature(plan, snap):
    v = plan.verified
    return (snap.request.budget_usd, snap.request.objective,
            tuple(sorted((c.amount_usd, c.ad_ids) for c in v.applied("shared_cap"))),
            tuple(sorted(c.n for c in v.applied("min_outcomes"))),
            tuple(sorted((b.ad_id, b.price_usd) for c in v.applied("whole_block") for b in c.blocks)))


def assert_split_exactly_where_data_differs(sa, sb, ca, cb):
    pa, pb = solve(sa, ca), solve(sb, cb)
    fa = {_align_key(sa, *f.key): f for f in pa.facts if f.side == "client"}
    fb = {_align_key(sb, *f.key): f for f in pb.facts if f.side == "client"}
    alloc_a, alloc_b = pa.allocation_map(), pb.allocation_map()
    keys = set(fa) | set(fb)
    differ = {k for k in keys if k not in fa or k not in fb
              or _signature(pa, sa, fa[k]) != _signature(pb, sb, fb[k])}
    case_differs = _case_signature(pa, sa) != _case_signature(pb, sb)
    rank = {}
    for p, fs in ((pa, fa), (pb, fb)):
        for k, f in fs.items():
            e = p.entry(*f.key)
            if e.rank is not None:
                rank[k] = min(rank.get(k, e.rank), e.rank)
    def amt(alloc, fs, k):
        return alloc.get(fs[k].key, 0) if k in fs else 0
    split = {k for k in keys if amt(alloc_a, fa, k) != amt(alloc_b, fb, k)}
    if not differ and not case_differs:
        assert not split, "identical data must give identical plans"
    for k in split:
        upstream = any(rank.get(d, 10 ** 6) <= rank.get(k, 10 ** 6) for d in differ)
        assert k in differ or upstream or case_differs, (sa.case_id, sb.case_id, k)
    return pa, pb, differ, split


# ---- verifier: grounding rules (synthetic) --------------------------------------

Q = ("The shared cap covers ad1 and ad2 together. The shared cap published and effective on 2030-01-01 was $90. "
     "The shared cap published and effective on 2030-01-08 is $60. The shared cap published and effective on "
     "2030-02-01 is $30. Require at least 9 confirmed outcomes before funding an unproven option.")


def _snap(**kw):
    s = Synth(question=Q, **kw).scope("A").scope("B")
    s.pair("ad1", "A", 50, 10, 0, 10)
    s.pair("ad2", "B", 50, 10, 0, 10)
    return s.build()


def test_span_must_be_verbatim():
    snap = _snap()
    v = verify([C.MinOutcomes(n=9, span="Require at least 9 outcomes")], snap)
    assert v.verdicts[0].status == "rejected"
    v = verify([C.MinOutcomes(n=9, span="require  at least 9 confirmed outcomes")], snap)  # case/space tolerant
    assert v.verdicts[0].status == "applied"


def test_number_must_be_in_span_or_evidence():
    snap = _snap()
    v = verify([C.MinOutcomes(n=12, span="Require at least 9 confirmed outcomes")], snap)
    assert v.verdicts[0].status == "rejected"


def test_ids_must_be_in_snapshot():
    snap = _snap()
    bad = C.SharedCap(ad_ids=("ad1", "ad9"), amount_usd=60, span="covers ad1 and ad2 together")
    assert verify([bad], snap).verdicts[0].status == "rejected"
    ev = C.MinOutcomes(n=9, evidence=("limit_that_does_not_exist",))
    assert verify([ev], snap).verdicts[0].status == "rejected"


def test_constraint_requires_span_or_evidence():
    with pytest.raises(ValueError):
        C.MinOutcomes(n=3)


def test_shared_cap_statements_latest_in_force_wins():
    snap = _snap()
    caps = [C.SharedCap(ad_ids=("ad1", "ad2"), amount_usd=a, effective_on=date.fromisoformat(d), span=Q.split(" Require")[0])
            for d, a in (("2030-01-01", 90), ("2030-01-08", 60), ("2030-02-01", 30))]
    v = verify(caps, snap)
    assert [x.status for x in v.verdicts] == ["inactive", "applied", "inactive"]  # superseded, in force, future
    p = solve(snap, verified=v)
    assert sum(p.allocation_map().values()) == 60
    assert {e.reason for e in p.ledger if e.fate == "funded"} == {"shared_cap"}


# ---- per-type effects (synthetic) ------------------------------------------------

def test_min_outcomes_excludes_below_threshold():
    s = Synth(question="Require at least 9 confirmed outcomes before funding.").scope("A")
    s.pair("ad1", "A", 20, 8, 0, 10)
    s.pair("ad2", "A", 50, 9, 0, 10)
    p = solve(s.build(), [C.MinOutcomes(n=9, span="Require at least 9 confirmed outcomes")])
    assert p.entry("ad1", "A").reason == "below_min_outcomes"
    assert set(p.allocation_map()) == {("ad2", "A")}


def test_whole_block_books_one_full_block_on_floor_projection():
    q = "Book at most one complete block at its signed amount. No partial blocks."
    s = Synth(budget=160, objective="max_confirmed_outcomes", question=q).scope("A")
    s.pair("ad1", "A", 1453.08, 108, 90, 1180, ad_cap=150)   # floor(150*108/1453.08) = 11
    s.pair("ad2", "A", 1453.08, 156, 72, 972, ad_cap=71)     # floor(71*156/1453.08) = 7
    snap = s.build()
    lim = {k[1]: l for k, l in snap.limits.items()}
    blocks = tuple(C.Block(ad_id=a, scope_id="A", price_usd=lim[a].max_spend_usd, evidence=lim[a].limit_id)
                   for a in ("ad1", "ad2"))
    p = solve(snap, [C.WholeBlock(blocks=blocks, span=q, evidence=tuple(b.evidence for b in blocks))])
    assert p.allocation_map() == {("ad1", "A"): 150.0} and p.unallocated_usd == 10.0
    assert p.entry("ad1", "A").projected_outcomes == 11 and p.entry("ad2", "A").reason == "block_not_selected"
    # without the constraint the greedy fill would split the budget across both ads
    assert len(solve(snap).allocations) == 2
    # a block whose price disagrees with its evidence is rejected
    wrong = C.WholeBlock(blocks=(C.Block(ad_id="ad1", scope_id="A", price_usd=140, evidence=lim["ad1"].limit_id),), span=q)
    assert verify([wrong], snap).verdicts[0].status == "rejected"


def test_conditional_test_never_moves_money():
    q = "Recommend a follow-up creative test for ad2 only if the current cohort has a settled count of zero."
    s = Synth(question=q).scope("A")
    s.pair("ad1", "A", 40, 10, 0, 10)
    s.pair("ad2", "A", 40, 0, 0, 10)
    snap = s.build()
    c = C.ConditionalTest(ad_id="ad2", span=q)
    p = solve(snap, [c])
    assert p.allocation_map() == solve(snap).allocation_map()
    assert p.tests[0]["verdict"] == "recommend_test"
    s.outcomes[next(k for k in s.outcomes if s.deliveries[1].delivery_id == k[0])] = \
        s.outcomes[next(k for k in s.outcomes if s.deliveries[1].delivery_id == k[0])].__class__(
            "o9", s.deliveries[1].delivery_id, "win", "outcome", None, "2030-01-05", "2030-02-01", None)
    assert solve(s.build(), [c]).tests[0]["verdict"] == "undetermined"


def test_creative_requirement_copy_cta_and_media_hook():
    s = Synth(question="Which unit can be reserved?").scope("A")
    s.ad("ad1", copy="See which team owns a charge.", cta="Learn More")
    s.ad("ad2", copy="See which team owns a charge.", cta="Request a demo")
    s.pair("ad1", "A", 40, 10, 0, 10, ad_cap=100)
    s.pair("ad2", "A", 30, 10, 0, 10, ad_cap=100)
    snap = s.build()
    lim = {k[1]: l for k, l in snap.limits.items()}
    reason = "Keep the low-commitment Learn More action."
    snap.limits = {k: l.__class__(l.limit_id, l.scope_id, l.ad_id, l.max_spend_usd, None, l.effective_on,
                                  l.reported_on, reason) for k, l in snap.limits.items()}
    reqs = [C.CreativeRequirement(ad_ids=(a,), scope_ids=("A",), evidence=(lim[a].limit_id,),
                                  checks=(C.CreativeCheck(kind="cta_equals", value="Learn More"),)) for a in ("ad1", "ad2")]
    p = solve(snap, reqs)
    assert p.entry("ad2", "A").reason == "creative_failed"
    assert set(p.allocation_map()) == {("ad1", "A")}
    # a visual rule cannot be verified from copy: excluded until media cards exist (Phase 5 hook)
    vis = C.CreativeRequirement(ad_ids=("ad1",), span="Which unit can be reserved",
                                checks=(C.CreativeCheck(kind="media_shows", value="unit can be reserved"),))
    p = solve(snap, [vis])
    assert p.entry("ad1", "A").reason == "creative_unverified"


def test_value_terms_effective_date_and_incentive():
    q = "Terms published and effective on 2030-02-01 are $30 per qualifying unit for ad1 and $5 for ad2."
    s = Synth(objective="net_value", question=q).scope("A")
    s.pair("ad1", "A", 50, 10, 0, 10)
    s.pair("ad2", "A", 50, 20, 0, 10)
    snap = s.build()
    vt = C.ValueTerms(values_usd={"ad1": 30, "ad2": 5}, effective_on=date(2030, 2, 1), span=q)
    v = verify([vt], snap)
    assert v.verdicts[0].status == "inactive"          # after as_of: never applied
    assert solve(snap, [vt]).allocations == []          # and with no request value there is nothing to rank
    vt_now = vt.model_copy(update={"effective_on": None})
    p = solve(snap, [C.ValueTerms(values_usd={"ad1": 30, "ad2": 5}, span=q)])
    assert set(p.allocation_map()) == {("ad1", "A")}   # 10*30-50 = 250 vs 20*5-50 = 50
    s.incentive = 2.0
    p2 = solve(s.build(), [C.ValueTerms(values_usd={"ad1": 30, "ad2": 5}, span=q, subtract_request_incentive=True)])
    f = next(f for f in p2.facts if f.ad_id == "ad1")
    assert f.primary.value == 10 * 28 - 50
    assert vt_now  # silence linters


def test_quality_floor_pending_defers_and_redundancy():
    q = "The audited rate must be at least 80%."
    s = Synth(question=q).scope("A")
    s.pair("ad1", "A", 20, 10, 0, 10, extra={"audit_share": (None, None)})
    s.pair("ad2", "A", 40, 10, 0, 10, extra={"audit_share": (9, 10)})
    s.pair("ad3", "A", 30, 10, 0, 10, extra={"audit_share": (7, 10)})
    p = solve(s.build(), [C.QualityFloor(metric="audit_share", limit_pct=80, span=q)])
    assert p.entry("ad1", "A").reason == "quality_floor_pending"
    assert p.entry("ad3", "A").reason == "quality_floor_failed"
    assert set(p.allocation_map()) == {("ad2", "A")}
    same = C.QualityFloor(metric="bad_rate", operator="<=", limit_pct=10, span="must be at least 80%".replace("80", "10")
                          if False else q.replace("80", "10"))
    s.question = q.replace("80", "10")
    assert verify([same], s.build()).verdicts[0].status == "redundant"


def test_source_precedence_prefers_signed_over_newer_dashboard():
    from schemas.records import OutcomeReport
    q = "The latest signed seven-day reconciliation replaces earlier snapshots. A dashboard export can explain demand."
    s = Synth(question=q).scope("A")
    did = s.pair("ad1", "A", 50, 10, 0, 10, definition="Signed seven-day reconciliation.")
    s.superseded.append(s.outcomes[(did, "win")])
    s.outcomes[(did, "win")] = OutcomeReport("o_dash", did, "win", "outcome", 30, "2030-01-09", None,
                                             "Operational dashboard export.")
    snap = s.build()
    assert solve(snap).facts[0].m.outcomes == 30
    sp = C.SourcePrecedence(prefer="signed seven-day reconciliation", over="dashboard export", span=q)
    p = solve(snap, [sp])
    assert p.facts[0].m.outcomes == 10 and "source_precedence" in p.facts[0].m.flags
    assert verify([C.SourcePrecedence(prefer="audited ledger", span=q)], snap).verdicts[0].status == "rejected"


def test_reference_evidence_is_checked_for_comparability(scored, fixture_constraints):
    found = 0
    for cid, s in scored.items():
        refs = [c for c in fixture_constraints[cid] if c.kind == "reference_evidence"]
        if not refs:
            continue
        found += 1
        v = verify(refs, s)
        assert v.verdicts[0].status == "applied"
        chk = reference_check(s, refs[0].source_id)
        assert isinstance(chk["comparable"], bool) and chk["reasons"]
        assert solve(s, refs).allocation_map() == solve(s).allocation_map()  # never moves money
    assert found >= 50


# ---- twins from the scored set (selected by query) -------------------------------

@pytest.mark.parametrize("kind,min_twins", [("min_outcomes", 5), ("shared_cap", 5), ("conditional_test", 5),
                                            ("creative_requirement", 3), ("reference_evidence", 5),
                                            ("value_terms", 3), ("source_precedence", 1),
                                            ("worst_case_rate", 1)])
def test_twins_split_exactly_where_data_differs(kind, min_twins, twin_groups, scored, fixture_constraints):
    pairs = twins_for(kind, twin_groups, scored, fixture_constraints)
    assert len(pairs) >= min_twins, (kind, len(pairs))
    splits = 0
    for sa, sb, ca, cb in pairs:
        assert all(v.status != "rejected" for v in verify(ca, sa).verdicts)
        splits += bool(assert_split_exactly_where_data_differs(sa, sb, ca, cb)[3])
    # Not vacuous: twins of every money-moving type split somewhere in the data. Types that
    # never move money must not split; creative twins are all held as creative_unverified
    # (visual rules, Phase 5), so they cannot split either.
    if kind in C.NO_MONEY_KINDS or kind == "creative_requirement":
        assert splits == 0, (kind, splits)
    else:
        assert splits > 0, (kind, splits)


def test_min_outcomes_twins_rule_holds(twin_groups, scored, fixture_constraints):
    for sa, sb, ca, cb in twins_for("min_outcomes", twin_groups, scored, fixture_constraints):
        for s, cs in ((sa, ca), (sb, cb)):
            n = next(c.n for c in cs if c.kind == "min_outcomes")
            p = solve(s, cs)
            for e in p.ledger:
                f = next(f for f in p.facts if f.key == (e.ad_id, e.scope_id))
                if e.fate == "funded":
                    assert f.m.outcomes >= n
                if e.reason == "below_min_outcomes":
                    assert f.m.outcomes < n


def test_shared_cap_twins_follow_the_cap_in_force(twin_groups, scored, fixture_constraints):
    for sa, sb, ca, cb in twins_for("shared_cap", twin_groups, scored, fixture_constraints):
        for s, cs in ((sa, ca), (sb, cb)):
            p = solve(s, cs)
            (cap,) = p.verified.applied("shared_cap")
            assert cap.effective_on.isoformat() <= s.as_of
            assert sum(a for (ad, _), a in p.allocation_map().items() if ad in cap.ad_ids) <= cap.amount_usd + 1e-9


def test_value_terms_twins_rank_on_signed_values(twin_groups, scored, fixture_constraints):
    for sa, sb, ca, cb in twins_for("value_terms", twin_groups, scored, fixture_constraints):
        for s, cs in ((sa, ca), (sb, cb)):
            p = solve(s, cs)
            (vt,) = [c for c in p.verified.applied("value_terms")]
            for f in p.facts:
                if f.side == "client" and f.ad_id in vt.values_usd and f.m.outcomes is not None:
                    assert f.m.value_per_outcome == vt.values_usd[f.ad_id]


def test_source_precedence_twins_use_signed_reports(twin_groups, scored, fixture_constraints):
    pairs = twins_for("source_precedence", twin_groups, scored, fixture_constraints)
    for sa, sb, ca, cb in pairs:
        for s, cs in ((sa, ca), (sb, cb)):
            p = solve(s, cs)
            for f in p.facts:
                if f.side != "client":
                    continue
                for sid in f.m.source_ids:
                    rec = next((o for o in s.outcomes.values() if o.report_id == sid), None) or \
                        next((o for o in s.superseded if getattr(o, "report_id", None) == sid
                              and getattr(o, "event", None)), None)
                    if rec is not None and rec.measurement_definition:
                        assert "dashboard" not in rec.measurement_definition.lower()


def test_conditional_test_twins_follow_settled_zero(twin_groups, scored, fixture_constraints):
    verdict_splits = 0
    for sa, sb, ca, cb in twins_for("conditional_test", twin_groups, scored, fixture_constraints):
        verdict_splits += solve(sa, ca).tests[0]["verdict"] != solve(sb, cb).tests[0]["verdict"]
        for s, cs in ((sa, ca), (sb, cb)):
            p = solve(s, cs)
            assert p.allocation_map() == solve(s, [c for c in cs if c.kind != "conditional_test"]).allocation_map()
            (t,) = p.tests
            fs = [f for f in p.facts if f.side == "client" and f.ad_id == t["ad_id"]]
            settled = fs and all(f.m.outcome_status == "confirmed" for f in fs)
            if t["verdict"] == "recommend_test":
                assert settled and sum(f.m.outcomes for f in fs) == 0
            if settled and sum(f.m.outcomes for f in fs) == 0:
                assert t["verdict"] == "recommend_test"
    assert verdict_splits > 0  # the twins differ in the named ad's settled count, and so do the verdicts


# ---- families without exact twins: rule asserted on every case of the type ----------

def test_whole_block_family(scored, fixture_constraints):
    n = 0
    for cid, s in scored.items():
        cs = [c for c in fixture_constraints[cid] if c.kind == "whole_block"]
        if not cs:
            continue
        n += 1
        p = solve(s, fixture_constraints[cid])
        alloc = p.allocation_map()
        assert len(alloc) <= 1
        prices = {(b.ad_id, b.scope_id): b.price_usd for b in cs[0].blocks}
        assert all(prices[k] == a for k, a in alloc.items())
        funded = [e for e in p.ledger if e.fate == "funded"]
        others = [e for e in p.ledger if e.reason in ("block_not_selected",)]
        for e in others:   # the booked block ranks at least as well as every unbooked feasible block
            assert funded and funded[0].rank < e.rank
    assert n >= 15


def test_quality_floor_family_is_redundant_with_request_guardrail(scored, fixture_constraints):
    n = 0
    for cid, s in scored.items():
        cs = [c for c in fixture_constraints[cid] if c.kind == "quality_floor"]
        if not cs:
            continue
        n += 1
        v = verify(cs, s)
        assert v.verdicts[0].status == "redundant"
        assert solve(s, fixture_constraints[cid]).allocation_map() == \
            solve(s, [c for c in fixture_constraints[cid] if c.kind != "quality_floor"]).allocation_map()
    assert n == 10


def test_draft_test_never_changes_todays_allocation(scored):
    """Engine rule (intent 11): a proposed or draft test is not a constraint; the plan is the
    same whatever the draft question says. Checked by removing the draft sentences."""
    n = 0
    for cid, s in scored.items():
        q = s.request.question
        if "The draft creative question is" not in q:
            continue
        n += 1
        from dataclasses import replace
        stripped = re.sub(r"The draft creative question is[^.]*\.( The test is awaiting approval\.)?", "", q)
        s2 = replace(s, request=replace(s.request, question=stripped))
        cons = [c for c in extract(s2) if c.kind not in ("conditional_test",)]
        assert solve(s, extract(s)).allocation_map() == solve(s2, cons).allocation_map()
    assert n >= 10


def test_worst_case_twins_split_on_known_failures(twin_groups, scored, fixture_constraints):
    pairs = twins_for("worst_case_rate", twin_groups, scored, fixture_constraints)
    assert pairs
    for sa, sb, ca, cb in pairs:
        for s, cs in ((sa, ca), (sb, cb)):
            (c,) = [x for x in cs if x.kind == "worst_case_rate"]
            passes = 100 * (c.known_failures + c.unresolved) <= c.limit_pct * c.denominator
            funded = (c.ad_id, c.scope_id) in solve(s, cs).allocation_map()
            assert funded == passes


def test_projected_options_family_splits_on_the_per_market_cap(scored, fixture_constraints):
    """Selected by query: requests whose options 'cannot be prorated'. Requests with the same
    options differ only by an extra per-market cap; the plans differ exactly there."""
    fam = [(s, fixture_constraints[cid]) for cid, s in scored.items()
           if "cannot be prorated" in s.request.question]
    assert len(fam) >= 2
    by_options = defaultdict(list)
    for s, cs in fam:
        (po,) = [c for c in cs if c.kind == "projected_options"]
        key = tuple((o.label, tuple((l.ad_id, l.spend_usd, l.outcomes, l.secondary_numerator,
                                     l.secondary_denominator) for l in o.legs)) for o in po.options)
        by_options[key].append((s, cs, po))
    groups = [g for g in by_options.values() if len(g) > 1]
    assert groups
    for g in groups:
        plans = []
        for s, cs, po in g:
            p = solve(s, cs)
            assert p.verified.applied("projected_options")
            plans.append((po.per_leg_limit_pct, tuple(sorted(p.options["chosen"]))))
        caps = {c for c, _ in plans}
        chosen = {ch for _, ch in plans}
        assert (len(caps) > 1) == (len(chosen) > 1), plans   # split exactly where the rule differs


def test_projected_options_rejects_ungrounded_leg():
    q = "Seattle video: spend $60 on ad1 in A for 12 orders from 20 installs with 3 expected uninstalls."
    s = Synth(question=q).scope("A")
    s.pair("ad1", "A", 50, 10, 0, 10)
    bad = C.ProjectedOptions(span=q, options=(C.Option(label="Seattle video", legs=(
        C.Leg(ad_id="ad1", scope_id="A", spend_usd=65, outcomes=12, secondary_numerator=3,
              secondary_denominator=20),)),))
    assert verify([bad], s.build()).verdicts[0].status == "rejected"


def test_value_terms_date_from_the_cited_record_is_grounded():
    """A record-stated value may carry that record's own effective date (shown to the extractor in
    the case records); any other date is still rejected."""
    from schemas.records import AdLimit
    s = Synth(objective="net_value", question="Use the signed contribution terms for each ad.").scope("A")
    s.pair("ad1", "A", 50, 10, 0, 10)
    s.limits[("A", "ad1")] = AdLimit("lv1", "A", "ad1", 50.0, None, "2030-01-02", "2030-01-02",
                                     "Signed terms: contribution is $30 per qualifying order.")
    snap = s.build()
    ok = C.ValueTerms(values_usd={"ad1": 30}, effective_on=date(2030, 1, 2), evidence=("lv1",))
    bad = ok.model_copy(update={"effective_on": date(2030, 1, 3)})
    assert verify([ok], snap).verdicts[0].status == "applied"
    v = verify([bad], snap).verdicts[0]
    assert v.status == "rejected" and "effective date" in v.reason
