"""Phase 2 acceptance: the 37 samples' visible-evidence sets reproduce gold citations.

Gold is used only as an evaluation target here, never as a lookup by the code under test.
"""
import csv
import json

import pytest

from config.settings import dataset_dir
from core.snapshot import build_snapshot

pytestmark = pytest.mark.fast


@pytest.fixture(scope="module")
def gold():
    with open(dataset_dir() / "sample_output.csv", encoding="utf-8", newline="") as f:
        return {g["case_id"]: g for g in csv.DictReader(f)}


def _cited(g):
    return {e["source_id"] for e in json.loads(g["evidence_refs_json"])}


def test_gold_citation_recall_at_least_90_percent(tables, gold):
    hit = total = 0
    for r in tables.sample_requests:
        cited = _cited(gold[r.case_id])
        hit += len(cited & build_snapshot(tables, r.case_id).source_ids())
        total += len(cited)
    assert total > 0
    assert hit / total >= 0.90, f"recall {hit}/{total}"


def test_gold_never_cites_superseded_or_not_yet_effective_records(tables, gold):
    """Supports A1 (latest restatement wins) and A2 (future-effective limits not applied)."""
    for r in tables.sample_requests:
        snap = build_snapshot(tables, r.case_id)
        stale = {x.source_id for x in snap.superseded} | {l.limit_id for l in snap.limits_announced}
        assert _cited(gold[r.case_id]) & stale == set(), r.case_id


def test_gold_decision_metric_pairs_are_inside_the_snapshot(tables, gold):
    for r in tables.sample_requests:
        snap = build_snapshot(tables, r.case_id)
        for m in json.loads(gold[r.case_id]["decision_metrics_json"]):
            assert m["scope"]["scope_id"] in snap.scopes
            assert m["ad_variant_id"] in snap.ads


def test_ignoring_the_cutoff_breaks_gold(tables, gold):
    """Teeth check: the 37/37 regression must fail if the cutoff were ignored."""
    from data_pipeline.probe import probe_on_snapshot as _probe_on_snapshot
    broken = 0
    for r in tables.sample_requests:
        want = sorted((a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"]))
                      for a in json.loads(gold[r.case_id]["allocations_json"]))
        got, _ = _probe_on_snapshot(build_snapshot(tables, r.case_id, as_of="2099-12-31"))
        broken += got != want
    assert broken > 0
