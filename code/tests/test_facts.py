"""Fact table: gold agreement on decision metrics, ratio of sums, statuses."""
import json

import pytest

from core.facts import build_facts, decision_metrics, measure
from fixtures.synthetic import Synth

pytestmark = pytest.mark.fast


def _key(m):
    return m["ad_variant_id"], m["scope"]["scope_id"]


def test_decision_metric_status_agreement_with_gold(all_snapshots, gold):
    rows = agree_status = agree_value = 0
    for cid, g in gold.items():
        mine = {_key(m): m for m in decision_metrics(build_facts(all_snapshots[cid]))}
        theirs = {_key(m): m for m in json.loads(g["decision_metrics_json"])}
        assert set(mine) == set(theirs), cid  # same inclusion rule: eligible client pairs
        for k, t in theirs.items():
            m = mine[k]
            rows += 1
            agree_status += all(m[p]["status"] == t[p]["status"] for p in ("primary", "secondary")) and \
                m["secondary"]["meets_limit"] == t["secondary"]["meets_limit"]
            agree_value += all(m[p]["value"] == t[p]["value"] for p in ("primary", "secondary"))
    assert rows == 270
    assert agree_status / rows >= 0.95, (agree_status, rows)
    assert agree_status == rows and agree_value == rows  # currently exact; keep it that way


def test_ratio_of_sums_not_mean_of_ratios():
    s = Synth().scope("A")
    s.pair("ad1", "A", 10, 10, 1, 10)   # CPO 1.0, 10%
    s.pair("ad1", "A", 90, 10, 0, 90)   # CPO 9.0, 0%
    f = [f for f in build_facts(s.build()) if f.ad_id == "ad1"][0]
    assert f.primary.value == 5.0          # 100/20, not mean(1, 9) = 5 by luck -> check rate too
    assert f.secondary.value == 1.0        # 1/100, not mean(10%, 0%) = 5%
    assert f.m.outcomes == 20 and len(f.m.delivery_ids) == 2


def test_pending_any_delivery_makes_pool_pending():
    s = Synth().scope("A")
    s.pair("ad1", "A", 10, 5, 1, 10)
    s.pair("ad1", "A", 10, None, None, None)
    f = build_facts(s.build())[0]
    assert f.primary.status == "pending" and f.primary.value is None
    assert f.secondary.status == "pending" and f.secondary.meets_limit is None


def test_zero_denominator_and_missing_report_are_unavailable():
    s = Synth().scope("A")
    s.pair("ad1", "A", 10, 5, 0, 0)
    snap = s.build()
    f = build_facts(snap)[0]
    assert f.secondary.status == "unavailable" and f.secondary.value is None
    del snap.outcomes[next(iter(snap.outcomes))]
    f = build_facts(snap)[0]
    assert f.primary.status == "unavailable"


def test_zero_outcomes_cpo_unavailable_but_count_confirmed():
    s = Synth().scope("A")
    s.pair("ad1", "A", 10, 0, 0, 5)
    assert build_facts(s.build())[0].primary.status == "unavailable"
    s.objective = "max_confirmed_outcomes"
    f = build_facts(s.build())[0]
    assert f.primary.status == "confirmed" and f.primary.value == 0


def test_definition_conflict_blocks_pooling():
    s = Synth().scope("A")
    s.pair("ad1", "A", 10, 5, 0, 5, definition="Signed review A")
    s.pair("ad1", "A", 10, 5, 0, 5, definition="Dashboard export B")
    f = build_facts(s.build())[0]
    assert f.primary.status == "unavailable" and "definition_conflict" in f.m.flags


def test_net_value_absolute_and_unit_value():
    s = Synth(objective="net_value", outcome_value=26.0).scope("A")
    s.pair("ad1", "A", 58, 19, 1, 20)
    assert build_facts(s.build())[0].primary.value == 436.0   # 19*26 - 58
    s.outcome_value = None
    f = build_facts(s.build())[0]
    assert f.primary.status == "unavailable" and "no_unit_value" in f.m.flags


def test_measure_rejects_invisible_delivery():
    from core.snapshot import LeakageError
    from schemas.records import Delivery
    snap = Synth().scope("A").build()
    late = Delivery("late", "A", "2031-01-01", 1, 1, None, None, 1.0, "ad1")
    with pytest.raises(LeakageError):
        measure(snap, [late])
