"""Feasibility of a proposed test: cost, room left after rollout, budget and deadline fit.

Prices come from the request text or a limit reason (via a verified span in
Phase 4); the room comes from the solver's unallocated amount. A proposed test
never changes today's allocation: this module only reads the plan.
"""
from __future__ import annotations

from datetime import date, timedelta
from fractions import Fraction
from typing import Optional

from core.stats import display, frac


def cost_test(*, arms: int, price_per_arm, available_usd, fees=0, min_per_arm=None,
              result_by: Optional[date] = None, start_on: Optional[date] = None,
              run_days: int = 0, settle_days: int = 0) -> dict:
    """`fits_deadline` is present only when the request gives a result-by date."""
    if arms < 2:
        raise ValueError("a test needs at least two arms")
    price = frac(price_per_arm)
    avail = frac(available_usd)
    est = arms * price + frac(fees)
    out = {
        "arms": arms,
        "estimated_cost_usd": display(est),
        "available_for_test_usd": display(avail),
        "fits_budget": est <= avail,
    }
    per_arm_afford = (avail - frac(fees)) / arms if avail > frac(fees) else Fraction(0)
    out["affordable_per_arm_usd"] = display(per_arm_afford)
    floor = frac(min_per_arm) if min_per_arm is not None else price
    if per_arm_afford < floor:
        out["shortfall_per_arm_usd"] = display(floor - per_arm_afford)
        out["shortfall_usd"] = display(arms * floor + frac(fees) - avail)
    if result_by is not None:
        if start_on is None:
            raise ValueError("fits_deadline needs a start date")
        result_on = start_on + timedelta(days=run_days + settle_days)
        out["expected_result_on"] = result_on.isoformat()
        out["fits_deadline"] = result_on <= result_by
    return out
