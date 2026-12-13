"""The data validation report's blocking checks are part of the fast gate."""
import pytest

from data_pipeline.validate_data import build

pytestmark = pytest.mark.fast


def test_all_blocking_data_checks_pass(warehouse, tables):
    report = build(tables, warehouse)
    failed = [(name, detail) for name, ok, detail in report.checks if not ok]
    assert failed == []
    assert len(report.checks) >= 25
