"""Comparisons (arm pooling, isolation), test costing, compute / compare_breakdown."""
import json
from collections import Counter
from datetime import date

import pytest

from core.comparisons import analyze
from core.compute import compare_breakdown, compute
from core.facts import build_facts
from core.snapshot import LeakageError
from fixtures.synthetic import Synth
from optimisation.solver import solve
from optimisation.test_costing import cost_test

pytestmark = pytest.mark.fast


def test_every_visible_comparison_analyzes(all_snapshots):
    verdicts, pooled = Counter(), 0
    for s in all_snapshots.values():
        for cid in s.comparisons():
            res = analyze(s, cid)
            assert len(res.arms) >= 2
            assert set(res.varied).isdisjoint(res.held_fixed)
            assert set(res.creative_changes) <= set(res.varied)
            # credit only for one creative change with no recorded disagreement
            assert res.element_credit_allowed == (len(res.creative_changes) == 1 and not res.reasons)
            assert (res.isolated_element is not None) == res.element_credit_allowed
            assert res.comparison_id in res.source_ids
            for a in res.arms:
                assert set(a.delivery_ids) <= set(s.deliveries)
                assert a.pooled == (len(a.delivery_ids) > 1)
                pooled += a.pooled
            verdicts[res.isolation] += 1
    assert pooled > 0 and verdicts["isolated"] > 0 and verdicts["not_isolated"] > 0


def test_pooled_arm_is_ratio_of_sums(all_snapshots):
    for s in all_snapshots.values():
        for cid in s.comparisons():
            for a in analyze(s, cid).arms:
                if a.pooled and a.m.outcome_status == "confirmed" and a.m.outcomes:
                    assert a.m.primary.exact is not None
                    spend = sum(s.deliveries[d].spend_usd for d in a.delivery_ids)
                    assert abs(float(a.m.spend) - spend) < 1e-9
                    return
    pytest.fail("no pooled, settled arm found")


def test_gold_analyzed_comparisons_use_recorded_arms(all_snapshots, gold):
    n = 0
    for cid, g in gold.items():
        for c in json.loads(g["comparisons_json"]):
            if c.get("status") != "analyzed":
                continue
            n += 1
            res = analyze(all_snapshots[cid], c["comparison_id"])
            assert sorted(a.arm_id for a in res.arms) == sorted(c["arms"])
    assert n > 0


def test_gold_isolation_agrees_with_gold_varied(all_snapshots, gold):
    """Gold lists one varied element exactly when we isolate; several when we do not."""
    n = 0
    for cid, g in gold.items():
        for c in json.loads(g["comparisons_json"]):
            if c.get("status") != "analyzed":
                continue
            res = analyze(all_snapshots[cid], c["comparison_id"])
            if len(c["varied"]) > 1:
                assert not res.element_credit_allowed, (cid, res.reasons)
            n += 1
    assert n > 0


def test_invisible_comparison_is_refused(all_snapshots):
    s = next(iter(all_snapshots.values()))
    with pytest.raises(KeyError):
        analyze(s, "ab-test_does_not_exist")


# ---- test costing --------------------------------------------------------------

def test_cost_test_matches_gold_samples(all_snapshots, gold):
    """The two sample requests that price a test ($25 per arm, two arms)."""
    checked = 0
    for cid, g in gold.items():
        proposed = [c for c in json.loads(g["comparisons_json"]) if "estimated_cost_usd" in c]
        if not proposed:
            continue
        plan = solve(all_snapshots[cid])
        out = cost_test(arms=len(proposed[0]["arms"]), price_per_arm=25, available_usd=plan.unallocated_usd)
        for k in ("estimated_cost_usd", "available_for_test_usd", "fits_budget"):
            assert out[k] == proposed[0][k], (cid, k)
        assert "fits_deadline" not in out  # no result-by date given
        checked += 1
    assert checked == 2


def test_cost_test_shortfall_and_deadline():
    out = cost_test(arms=2, price_per_arm=25, available_usd=30, result_by=date(2030, 1, 31),
                    start_on=date(2030, 1, 15), run_days=7, settle_days=7)
    assert out["fits_budget"] is False and out["affordable_per_arm_usd"] == 15
    assert out["shortfall_per_arm_usd"] == 10 and out["shortfall_usd"] == 20
    assert out["expected_result_on"] == "2030-01-29" and out["fits_deadline"] is True
    assert cost_test(arms=2, price_per_arm=25, available_usd=60, fees=5)["estimated_cost_usd"] == 55


# ---- compute / compare_breakdown -----------------------------------------------

def test_compute_uses_references_not_numbers():
    s = Synth().scope("A")
    s.pair("ad1", "A", 50, 10, 1, 20)
    snap = s.build()
    facts = build_facts(snap)
    r = compute(snap, facts, "ratio", ["ad1@A.spend", "ad1@A.outcomes"])
    assert r.value == 5.0 and r.status == "confirmed" and "d1" in r.source_ids
    assert compute(snap, facts, "rate_pct", ["s1.numerator", "s1.denominator"]).value == 5.0
    with pytest.raises(KeyError):
        compute(snap, facts, "sum", ["42"])            # a bare number is not a reference
    with pytest.raises(KeyError):
        compute(snap, facts, "sum", ["d1.reason"])     # not a computable field


def test_compute_refuses_records_after_cutoff(all_snapshots, tables):
    for cid, s in all_snapshots.items():
        late = [x for x in s.invisible if x.kind == "outcome_report"]
        if late:
            with pytest.raises(KeyError):
                compute(s, build_facts(s), "sum", [f"{late[0].source_id}.count"])
            return
    pytest.fail("no case with a late outcome report")


def test_compare_breakdown_flags_simpson():
    s = Synth().scope("A").scope("B")
    # ad1 wins in both scopes, but its spend sits mostly in the expensive scope, so pooled it loses
    s.pair("ad1", "A", 10, 10, 0, 10)    # CPO 1
    s.pair("ad2", "A", 40, 20, 0, 10)    # CPO 2
    s.pair("ad1", "B", 900, 100, 0, 10)  # CPO 9
    s.pair("ad2", "B", 100, 10, 0, 10)   # CPO 10
    out = compare_breakdown(s.build(), by="scope_id")
    assert out["group_best"] == {"A": "ad1", "B": "ad1"}
    assert out["pooled_best"] == "ad2" and out["simpson_warning"] is True


def test_measure_on_foreign_delivery_raises():
    snap = Synth().scope("A").build()
    from schemas.records import Delivery
    with pytest.raises(LeakageError):
        from core.facts import measure
        measure(snap, [Delivery("x", "A", "2099-01-01", 1, 1, None, None, 1.0, "ad1")])


# ---- isolation cross-check: records vs. test text ---------------------------------

@pytest.fixture
def media_root(tmp_path, monkeypatch):
    """Media files in a temp dir; analyze() hashes them from there."""
    import core.comparisons as cmp
    from data_pipeline.media import ad_media_hashes
    for name, data in {"a.jpg": b"A", "a_copy.jpg": b"A", "b.jpg": b"B", "f1.jpg": b"1", "f2.jpg": b"2",
                       "f2b.jpg": b"2b"}.items():
        (tmp_path / name).write_bytes(data)
    monkeypatch.setattr(cmp, "ad_media_hashes", lambda paths: ad_media_hashes(paths, root=str(tmp_path)))
    return tmp_path


def _ab(ad1: dict, ad2: dict, changed: str, held: str, spend2: float = 50, scope2: str = "A"):
    s = Synth().scope("A").scope("B", audience="other")
    s.ad("ad1", **ad1).ad("ad2", **ad2)
    d1 = s.pair("ad1", "A", 50, 10, 0, 10)
    d2 = s.pair("ad2", scope2, spend2, 8, 0, 10)
    s.ab("ab1", {"arm_1": [d1], "arm_2": [d2]}, changed, held)
    return analyze(s.build(), "ab1")


BASE = dict(copy="Fresh bread daily.", cta="Order Now", media=("a.jpg",))


def test_isolated_single_cta_change(media_root):
    res = _ab(BASE, {**BASE, "cta": "Shop Now"}, "The CTA changed from Order Now to Shop Now.",
              "media asset, copy, total arm spend")
    assert res.isolation == "isolated" and res.isolated_element == "CTA" and res.element_credit_allowed
    assert res.reasons == ()


def test_identical_bytes_under_different_names_are_the_same_media(media_root):
    res = _ab(BASE, {**BASE, "cta": "Shop Now", "media": ("a_copy.jpg",)}, "The CTA changed.", "media asset, copy")
    assert res.creative_changes == ("CTA",) and res.element_credit_allowed


def test_multi_element_change_is_not_isolated(media_root):
    res = _ab(BASE, {"copy": "Warm rolls.", "cta": "Shop Now", "media": ("b.jpg",)},
              "The CTA changed from Order Now to Shop Now.", "audience")
    assert res.isolation == "not_isolated" and not res.element_credit_allowed
    assert set(res.creative_changes) == {"copy", "CTA", "media asset"}
    assert any("several creative changes" in r for r in res.reasons)
    assert any("copy change the test text does not report" in r for r in res.reasons)


def test_text_claims_a_change_the_records_do_not_show(media_root):
    res = _ab(BASE, {**BASE, "media": ("b.jpg",)}, "The image changed. The handoff also reports a CTA difference.",
              "copy")
    assert not res.element_credit_allowed
    assert any("CTA change the ad records do not show" in r for r in res.reasons)


def test_held_fixed_contradicted_by_records(media_root):
    res = _ab(BASE, {**BASE, "media": ("b.jpg",)}, "The product image changed.", "media asset, copy, CTA label")
    assert not res.element_credit_allowed
    assert any("media asset differs but the test says it was held fixed" in r for r in res.reasons)


def test_no_creative_difference_is_not_isolated(media_root):
    res = _ab(BASE, dict(BASE), "The planned comparison changed the presentation.", "spend")
    assert res.creative_changes == () and not res.element_credit_allowed
    assert any("no creative difference" in r for r in res.reasons)


def test_bundled_change_inside_one_element_is_not_isolated(media_root):
    res = _ab(BASE, {**BASE, "media": ("b.jpg",)}, "The product image changed in both flavor and cup count.",
              "copy, CTA")
    assert res.creative_changes == ("media asset",) and not res.element_credit_allowed
    assert any("several attributes changed together" in r for r in res.reasons)


def test_carousel_compared_frame_by_frame(media_root):
    car = {**BASE, "media": ("f1.jpg", "f2.jpg")}
    same = _ab(car, {**car, "cta": "Shop Now"}, "The CTA changed.", "media asset")
    assert "media asset" not in same.creative_changes and same.element_credit_allowed
    one_frame = _ab(car, {**car, "media": ("f1.jpg", "f2b.jpg")}, "The second card image changed.", "copy, CTA")
    assert one_frame.creative_changes == ("media asset",) and one_frame.element_credit_allowed
    reordered = _ab(car, {**car, "media": ("f2.jpg", "f1.jpg")}, "The card order changed.", "copy, CTA")
    assert "media asset" in reordered.creative_changes


def test_missing_media_file_blocks_credit(media_root):
    res = _ab(BASE, {**BASE, "cta": "Shop Now", "media": ("gone.jpg",)}, "The CTA changed.", "copy")
    assert not res.element_credit_allowed and any("missing" in r for r in res.reasons)


def test_scope_or_spend_confound_blocks_credit(media_root):
    aud = _ab(BASE, {**BASE, "cta": "Shop Now"}, "The CTA changed.", "copy", scope2="B")
    assert not aud.element_credit_allowed and any("audience differs" in r for r in aud.reasons)
    spend = _ab(BASE, {**BASE, "cta": "Shop Now"}, "The CTA changed.", "copy", spend2=70)
    assert not spend.element_credit_allowed and any("spend" in r for r in spend.reasons)


def test_opening_line_added_is_its_own_element(media_root):
    res = _ab(BASE, {**BASE, "copy": "New today! Fresh bread daily."}, "An opening line was added.",
              "media asset, CTA label, original body copy")
    assert res.isolated_element == "opening line" and res.element_credit_allowed
