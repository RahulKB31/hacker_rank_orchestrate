"""Warehouse: read-only access, view correctness, typed load, media path split, briefs."""
import sqlite3

import pytest

from data_pipeline.warehouse import DATABASES, split_media_path

pytestmark = pytest.mark.fast


def test_every_database_is_attached_read_only(warehouse):
    con = warehouse.connect()
    for schema in DATABASES:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            con.execute(f"DELETE FROM {schema}.{schema}")
    con.close()


def test_typed_load_matches_sql_row_counts(warehouse, tables):
    con = warehouse.connect()
    count = lambda s: con.execute(f"SELECT count(*) FROM {s}.{s}").fetchone()[0]
    assert len(tables.scopes) == count("case_scopes")
    assert len(tables.ads) == count("ads")
    assert len(tables.deliveries) == count("delivery_report")
    assert len(tables.outcomes) == count("outcome_reports")
    assert len(tables.secondaries) == count("secondary_reports")
    assert len(tables.limits) == count("ad_limits")
    assert len(tables.ab_arms) == count("ab_tests")
    assert len(tables.segments) == count("video_segment_metrics")
    con.close()


def test_v_deliveries_joins_every_delivery_once(warehouse, tables):
    con = warehouse.connect()
    rows = con.execute("SELECT delivery_id, ad_source, campaign_id, case_id FROM v_deliveries").fetchall()
    assert len(rows) == len(tables.deliveries)
    assert len({r["delivery_id"] for r in rows}) == len(rows)
    for r in rows:
        assert tables.ads[tables.deliveries[r["delivery_id"]].ad_id].campaign_id == r["campaign_id"]
    con.close()


def test_v_client_scopes_excludes_peer_scopes(warehouse, tables):
    con = warehouse.connect()
    n = con.execute("SELECT count(*) FROM v_client_scopes").fetchone()[0]
    assert n == sum(1 for s in tables.scopes.values() if not s.is_peer)
    con.close()


def test_requests_parse_and_ids_are_disjoint(tables):
    scored = {r.case_id for r in tables.scored_requests}
    sample = {r.case_id for r in tables.sample_requests}
    assert len(scored) == len(tables.scored_requests)  # unique
    assert not scored & sample
    assert all(r.secondary_operator in ("<=", ">=") for r in tables.requests.values())


def test_split_media_path_handles_carousels_and_empty():
    assert split_media_path("") == ()
    assert split_media_path(None) == ()
    assert split_media_path("media/a/x.jpg") == ("media/a/x.jpg",)
    assert split_media_path("media/a/1.jpg\nmedia/a/2.jpg\r\nmedia/a/3.jpg\n") == (
        "media/a/1.jpg", "media/a/2.jpg", "media/a/3.jpg")


def test_every_split_media_path_exists(warehouse, tables):
    paths = [p for a in tables.ads.values() for p in a.media_paths]
    assert paths, "no media paths loaded"
    missing = [p for p in paths if not warehouse.media_file(p).is_file()]
    assert missing == []


def test_sql_media_view_agrees_with_python_split(warehouse, tables):
    con = warehouse.connect()
    sql = {(r["ad_id"], r["frame_index"], r["path"]) for r in con.execute("SELECT * FROM v_ads_media")}
    py = {(a.ad_id, i, p) for a in tables.ads.values() for i, p in enumerate(a.media_paths)}
    assert sql == py
    con.close()


def test_carousels_are_detected(tables):
    carousels = [a for a in tables.ads.values() if a.is_carousel]
    assert carousels and all(len(a.media_paths) > 1 for a in carousels)


def test_media_file_refuses_paths_outside_dataset(warehouse):
    with pytest.raises(ValueError):
        warehouse.media_file("../CLAUDE.md")


def test_every_request_campaign_has_exactly_one_brief(tables):
    assert len(tables.briefs) == len({b.path for b in tables.briefs.values()})
    missing = {r.campaign_id for r in tables.requests.values()} - set(tables.briefs)
    assert missing == set()
