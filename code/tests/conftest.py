import sys
from pathlib import Path

import pytest

CODE_DIR = Path(__file__).resolve().parents[1]
for p in (CODE_DIR, CODE_DIR / "tests"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from config.settings import dataset_dir  # noqa: E402
from data_pipeline.warehouse import Warehouse, load_tables  # noqa: E402


def pytest_configure(config):
    config.addinivalue_line("markers", "fast: regression gate, runs on every change (pytest -m fast)")


@pytest.fixture(scope="session")
def warehouse() -> Warehouse:
    if not dataset_dir().is_dir():
        pytest.skip("dataset/ not present")
    return Warehouse()


@pytest.fixture(scope="session")
def tables(warehouse):
    return load_tables(warehouse.root)


@pytest.fixture(scope="session")
def all_snapshots(tables):
    from core.snapshot import build_snapshot
    return {cid: build_snapshot(tables, cid) for cid in tables.requests}


@pytest.fixture(scope="session")
def gold():
    """sample_output.csv rows by case_id (evaluation only, never used by the engine)."""
    import csv
    with open(dataset_dir() / "sample_output.csv", newline="", encoding="utf-8") as fh:
        return {r["case_id"]: r for r in csv.DictReader(fh)}


@pytest.fixture(scope="session")
def fixture_constraints(all_snapshots):
    """Hand-written (regex) constraints for every case: stand-in for the Phase 4 extractor."""
    from fixtures.constraint_fixtures import extract
    return {cid: extract(s) for cid, s in all_snapshots.items()}
