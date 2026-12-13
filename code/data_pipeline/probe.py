"""Baseline allocation rule from code/docs/investigation/probe_alloc.py, ported onto the snapshot.

Investigation baseline only: used by the 37/37 regression test and by
validate_data.py to test assumptions against gold. optimisation/solver.py
(Phase 3) replaces it as the real decision engine; it must not be called by the agent.
"""
from __future__ import annotations

import collections


def probe_on_snapshot(snap, limits=None):
    """Capped greedy fill of the probe. `limits` overrides snap.limits (for assumption checks)."""
    limits = snap.limits if limits is None else limits
    r = snap.request
    op, limit = r.secondary_operator, r.secondary_limit_pct
    cands = []
    for s in snap.scopes.values():
        if not s.eligible:
            continue
        per_ad = collections.defaultdict(lambda: {"spend": 0.0, "out": 0, "num": 0, "den": 0, "pending": False})
        for d in snap.client_deliveries(s.scope_id):
            a = per_ad[d.ad_id]
            a["spend"] += d.spend_usd
            o = snap.outcomes.get((d.delivery_id, r.success_event))
            m = snap.secondaries.get((d.delivery_id, r.secondary_metric))
            if o is None or o.count is None or m is None or m.numerator is None:
                a["pending"] = True
                continue
            a["out"] += o.count
            a["num"] += m.numerator
            a["den"] += m.denominator
        for ad, a in per_ad.items():
            if a["pending"] or a["out"] == 0 or a["den"] == 0:
                continue
            rate = 100 * a["num"] / a["den"]
            if not (rate <= limit if op == "<=" else rate >= limit):
                continue
            lim = limits.get((s.scope_id, ad))
            adcap = lim.max_spend_usd if lim and lim.max_spend_usd is not None else float("inf")
            value = (r.outcome_value_usd or 0) - (r.incentive_cost_usd or 0)
            key = {"cost_per_outcome": a["spend"] / a["out"],
                   "max_confirmed_outcomes": -a["out"],
                   "net_value": -((a["out"] * value - a["spend"]) / a["spend"])}[r.objective]
            cands.append((key, ad, s.scope_id, adcap))
    cands.sort()
    scope_left = {sid: (s.max_spend_usd if s.max_spend_usd is not None else float("inf"))
                  for sid, s in snap.scopes.items()}
    left, alloc = r.budget_usd, []
    for _, ad, sid, adcap in cands:
        amt = min(adcap, scope_left[sid], left)
        if amt <= 0:
            continue
        alloc.append((ad, sid, round(amt, 2)))
        scope_left[sid] -= amt
        left -= amt
    return sorted(alloc), round(left, 2)
