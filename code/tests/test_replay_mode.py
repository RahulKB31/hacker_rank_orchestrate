"""extract-constrained mode: replayed extraction only (no network); a cache miss keeps the
unconstrained plan and is listed; every hard gate runs."""
import pytest

import models.client as mc
from optimisation.solver import solve
from runner import pipeline

pytestmark = pytest.mark.fast


def test_cache_miss_keeps_plan_without_constraints(all_snapshots, tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setenv("EXTRACTION_REPLAY_DIR", str(tmp_path / "empty"))
    snap = next(iter(all_snapshots.values()))
    res = pipeline.extract_constrained(snap, run_id="t")
    assert res.gates.ok and res.error and res.error.startswith("extract_missing")
    assert any(t["step"] == "extract_missing" for t in res.trace)
    assert res.row["allocations_json"] == solve(snap).allocations


def test_shipped_cache_replays_without_network(all_snapshots, tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.delenv("EXTRACTION_REPLAY_DIR", raising=False)
    if not pipeline.replay_dir().is_dir():
        pytest.skip("extraction cache not present")
    scored = [s for s in all_snapshots.values() if not s.request.is_sample][:5]
    assert scored
    for snap in scored:
        res = pipeline.extract_constrained(snap, run_id="t")
        assert res.gates.ok and res.error is None, (snap.case_id, res.error)
