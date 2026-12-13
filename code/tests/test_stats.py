"""Exact arithmetic: rounding, operator equality, Wilson, what-if, block projection."""
from fractions import Fraction

import pytest

from core import stats

pytestmark = pytest.mark.fast


def test_display_rounds_half_to_even_like_gold():
    assert stats.display(Fraction(82, 16)) == 5.12   # 5.125
    assert stats.display(Fraction(5135, 1000)) == 5.14
    assert stats.display(None) is None


@pytest.mark.parametrize("num,den,op,lim,ok", [(1, 10, "<=", 10, True), (11, 100, "<=", 11, True),
                                               (12, 100, "<=", 11.99, False), (88, 100, ">=", 88, True),
                                               (7, 100, "<", 7, False)])
def test_operator_decides_equality_exactly(num, den, op, lim, ok):
    assert stats.passes(stats.rate_pct(num, den), op, lim) is ok


def test_zero_denominator_is_unavailable():
    assert stats.ratio(3, 0) is None and stats.rate_pct(0, 0) is None


def test_wilson_known_value():
    lo, hi = stats.wilson(1, 16)
    assert lo == pytest.approx(0.0111, abs=1e-3) and hi == pytest.approx(0.2833, abs=1e-3)
    assert stats.wilson(0, 0) is None


def test_fragile_pass():
    assert stats.fragile(1, 16, "<=", 9) is True        # 6.25% passes, interval spans 9%
    assert stats.fragile(1, 1000, "<=", 9) is False


def test_failures_tolerated():
    # 1/16 at <= 9%: 2/17 = 11.8% fails -> tolerates 0 more failures
    assert stats.failures_tolerated(1, 16, "<=", 9) == 0
    # 1/40 at <= 10%: 5/44 = 11.4% fails, 4/43 = 9.3% passes -> 3
    assert stats.failures_tolerated(1, 40, "<=", 10) == 3
    assert stats.failures_tolerated(5, 10, "<=", 10) is None


def test_worst_best_case_fixed_denominator():
    best, worst = stats.worst_best_case(0, 100, 2)
    assert best == 0 and worst == 2


def test_block_projection_floors_exactly():
    assert stats.project_outcomes(150, 1453.08, 108) == 11
    assert stats.project_outcomes(50, 100, 10) == 5      # exact integer stays
    assert stats.project_outcomes(0.3, 0.1, 1) == 3      # float noise does not drop to 2
    assert stats.project_outcomes(10, 0, 5) is None
