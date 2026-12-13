"""Small exact statistics: Wilson intervals and what-if arithmetic.

All ratios that decide pass/fail use `Fraction`, so a rate exactly at the limit
is never mis-classified by float rounding (EDGE_CASE_MATRIX #11). Rounded floats
are produced only for display.
"""
from __future__ import annotations

import math
from fractions import Fraction
from typing import Optional


def frac(x) -> Fraction:
    """Exact Fraction from an int, float or str (floats via their shortest repr)."""
    if isinstance(x, Fraction):
        return x
    if isinstance(x, float):
        return Fraction(repr(x))
    return Fraction(x)


def ratio(num, den) -> Optional[Fraction]:
    """num/den, or None when the denominator is zero (status `unavailable`)."""
    if den in (None, 0) or num is None:
        return None
    return frac(num) / frac(den)


def rate_pct(num, den) -> Optional[Fraction]:
    r = ratio(num, den)
    return None if r is None else r * 100


def passes(value_pct: Fraction, operator: str, limit_pct) -> bool:
    """The operator decides equality: `<=` and `>=` both pass when value == limit."""
    lim = frac(limit_pct)
    if operator == "<=":
        return value_pct <= lim
    if operator == ">=":
        return value_pct >= lim
    if operator == "<":
        return value_pct < lim
    if operator == ">":
        return value_pct > lim
    raise ValueError(f"unknown operator {operator!r}")


def display(x: Optional[Fraction], places: int = 2) -> Optional[float]:
    """Round half to even for output, as sample_output does (82/16 = 5.125 -> 5.12)."""
    if x is None:
        return None
    return float(round(frac(x), places))


def wilson(k: int, n: int, z: float = 1.96) -> Optional[tuple[float, float]]:
    """Wilson score interval for k successes in n trials, as proportions."""
    if n <= 0 or not 0 <= k <= n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def fragile(num: int, den: int, operator: str, limit_pct) -> Optional[bool]:
    """True when a confirmed pass/fail would flip somewhere inside the 95% Wilson interval."""
    w = wilson(num, den)
    if w is None:
        return None
    lo, hi = (Fraction(repr(w[0] * 100)), Fraction(repr(w[1] * 100)))
    return passes(lo, operator, limit_pct) != passes(hi, operator, limit_pct)


# ---- what-if arithmetic -------------------------------------------------------

def failures_tolerated(num: int, den: int, operator: str, limit_pct) -> Optional[int]:
    """How many more failures (each adds 1 to numerator and denominator) a passing
    `<=` rate absorbs before it fails. None if not applicable or already failing."""
    if operator not in ("<=", "<") or den <= 0 or not passes(Fraction(100 * num, den), operator, limit_pct):
        return None
    k = 0
    while passes(Fraction(100 * (num + k + 1), den + k + 1), operator, limit_pct):
        k += 1
        if k > 10_000:
            return None
    return k


def worst_best_case(num: int, den: int, unresolved: int, fixed_denominator: bool = True):
    """Rates when `unresolved` items all fail (worst) or all pass (best).
    With a fixed denominator the unresolved items are already inside `den`."""
    d = den if fixed_denominator else den + unresolved
    return rate_pct(num, d), rate_pct(num + unresolved, d)


def cpo_if(spend, outcomes: int, extra_outcomes: int = 0, extra_spend=0) -> Optional[Fraction]:
    return ratio(frac(spend) + frac(extra_spend), outcomes + extra_outcomes)


def project_outcomes(price, hist_spend, hist_outcomes: int) -> Optional[int]:
    """floor(price × hist_outcomes / hist_spend): whole projected outcomes for a block."""
    if not hist_spend:
        return None
    return math.floor(frac(price) * hist_outcomes / frac(hist_spend))
