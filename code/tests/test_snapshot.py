"""Snapshot: leakage, completeness, restatement selection, limit selection.

Restatement and limit selection are cross-checked against independent SQL
window-function queries, so the Python selection logic is not tested against itself.
"""
from dataclasses import replace

import pytest

from core.snapshot import LeakageError, build_snapshot

pytestmark = pytest.mark.fast


def test_no_visible_record_is_dated_after_as_of(all_snapshots):
    for snap in all_snapshots.values():
        for r in snap.all_visible_records():
            date = getattr(r, "reported_on", None) or r.delivery_date
            assert date <= snap.as_of, (snap.case_id, r.source_id)
        for d in snap.deliveries.values():
            assert d.delivery_date <= snap.as_of


def test_every_visible_report_describes_a_visible_delivery(all_snapshots):
    for snap in all_snapshots.values():
        for r in list(snap.outcomes.values()) + list(snap.secondaries.values()) + snap.ab_arms + snap.segments:
            assert r.delivery_id in snap.deliveries


def test_invisible_records_are_really_invisible(all_snapshots):
    for snap in all_snapshots.values():
        visible = snap.source_ids()
        for inv in snap.invisible:
            assert inv.source_id not in visible or inv.kind == "ab_test", (snap.case_id, inv)
            hidden_delivery = inv.delivery_id is not None and inv.delivery_id not in snap.deliveries
            assert inv.date > snap.as_of or hidden_delivery


def test_partition_is_complete(tables, all_snapshots):
    """Each report of a case delivery is either visible (latest or superseded) or invisible."""
    for snap in all_snapshots.values():
        client_scope_deliveries = {d.delivery_id for s in snap.scopes
                                   for d in tables.deliveries_by_scope.get(s, [])}
        expected = {o.report_id for did in client_scope_deliveries
                    for o in tables.outcomes_by_delivery.get(did, [])}
        seen = {o.report_id for o in snap.outcomes.values()}
        seen |= {r.source_id for r in snap.superseded if hasattr(r, "event")}
        seen |= {i.source_id for i in snap.invisible if i.kind == "outcome_report"}
        assert expected <= seen, snap.case_id


def test_assert_visible_rejects_future_record(tables, all_snapshots):
    snap = next(s for s in all_snapshots.values() if s.outcomes)
    rec = next(iter(snap.outcomes.values()))
    with pytest.raises(LeakageError):
        snap.assert_visible(replace(rec, reported_on="9999-12-31"))
    with pytest.raises(LeakageError):
        snap.assert_visible(replace(rec, delivery_id="delivery_does_not_exist"))


def _sql_latest(con, table, key_col, as_of, delivery_ids):
    qmarks = ",".join("?" * len(delivery_ids))
    sql = f"""
        SELECT report_id FROM (
            SELECT report_id, ROW_NUMBER() OVER (
                PARTITION BY delivery_id, {key_col} ORDER BY reported_on DESC) AS rn
            FROM {table}.{table}
            WHERE reported_on <= ? AND delivery_id IN ({qmarks}))
        WHERE rn = 1"""
    return {r[0] for r in con.execute(sql, (as_of, *delivery_ids))}


def test_latest_restatement_matches_sql_window_function(warehouse, all_snapshots):
    con = warehouse.connect()
    for snap in all_snapshots.values():
        dids = sorted(snap.deliveries)
        if not dids:
            continue
        assert {o.report_id for o in snap.outcomes.values()} == \
            _sql_latest(con, "outcome_reports", "event", snap.as_of, dids), snap.case_id
        assert {s.report_id for s in snap.secondaries.values()} == \
            _sql_latest(con, "secondary_reports", "metric", snap.as_of, dids), snap.case_id
    con.close()


def test_restated_series_resolve_to_latest_visible(all_snapshots):
    """At least one case sees a restated series; the chosen row is the newest visible one."""
    checked = 0
    for snap in all_snapshots.values():
        for old in snap.superseded:
            if hasattr(old, "event"):
                cur = snap.outcomes[(old.delivery_id, old.event)]
                assert cur.reported_on > old.reported_on
                checked += 1
    assert checked > 0


def test_applicable_limit_matches_sql(warehouse, all_snapshots):
    con = warehouse.connect()
    for snap in all_snapshots.values():
        sids = sorted(snap.scopes)
        qmarks = ",".join("?" * len(sids))
        sql = f"""
            SELECT limit_id FROM (
                SELECT limit_id, ROW_NUMBER() OVER (
                    PARTITION BY scope_id, ad_id ORDER BY reported_on DESC, effective_on DESC, limit_id DESC) rn
                FROM ad_limits.ad_limits
                WHERE reported_on <= ? AND effective_on <= ? AND scope_id IN ({qmarks}))
            WHERE rn = 1"""
        expected = {r[0] for r in con.execute(sql, (snap.as_of, snap.as_of, *sids))}
        assert {l.limit_id for l in snap.limits.values()} == expected, snap.case_id
    con.close()


def test_announced_limits_are_not_applied(all_snapshots):
    n = 0
    for snap in all_snapshots.values():
        applied = {l.limit_id for l in snap.limits.values()}
        for l in snap.limits_announced:
            assert l.effective_on > snap.as_of and l.limit_id not in applied
            n += 1
    assert n > 0


def test_moving_as_of_earlier_never_adds_evidence(tables, all_snapshots):
    """Metamorphic: an earlier cutoff can only shrink the visible set."""
    for cid, snap in list(all_snapshots.items())[::25]:
        early = build_snapshot(tables, cid, as_of="2026-01-01")
        assert early.source_ids() - snap.source_ids() == set()
        assert len(early.deliveries) <= len(snap.deliveries)


def test_peer_ads_only_enter_through_their_campaign(all_snapshots):
    for snap in all_snapshots.values():
        for a in snap.ads.values():
            assert a.campaign_id == snap.request.campaign_id
        for d in snap.peer_deliveries():
            assert snap.ads[d.ad_id].ad_source == "peer"
        for d in snap.client_deliveries():
            assert snap.ads[d.ad_id].ad_source == "campaign"


def test_reopened_series_is_pending_inside_the_reopened_window(tables):
    """A confirmed value that is later reopened (pending) must not leak through as confirmed
    for a cutoff inside the pending window: the latest visible row wins (A1)."""
    groups = {}
    for s in tables.secondaries:
        groups.setdefault((s.delivery_id, s.metric), []).append(s)
    for o in tables.outcomes:
        groups.setdefault((o.delivery_id, o.event), []).append(o)
    checked = 0
    case_of_scope = {s.scope_id: s.case_id for s in tables.scopes.values()}
    for (did, key), rows in groups.items():
        rows.sort(key=lambda r: r.reported_on)
        for prev, cur in zip(rows, rows[1:]):
            if not prev.is_pending and cur.is_pending:
                case_id = case_of_scope[tables.deliveries[did].scope_id]
                if case_id is None:
                    continue
                snap = build_snapshot(tables, case_id, as_of=cur.reported_on)
                latest = (snap.secondaries if hasattr(cur, "metric") else snap.outcomes).get((did, key))
                assert latest is not None and latest.is_pending and latest.source_id == cur.source_id
                checked += 1
    assert checked > 0
