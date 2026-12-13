"""Arithmetic helpers for the agent's Performance Analysis tools.

Operands are references to facts or visible records, never numbers typed by a
model (CLAUDE.md rule 5): `"<ad_id>@<scope_id>.spend"`, `"<delivery_id>.spend_usd"`,
`"<report_id>.numerator"`. Results carry the source IDs they used.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from typing import Optional

from core import stats
from core.facts import Fact, FactOptions, measure
from core.snapshot import Snapshot

FACT_FIELDS = {"spend": lambda f: f.m.spend, "outcomes": lambda f: f.m.outcomes,
               "numerator": lambda f: f.secondary.numerator, "denominator": lambda f: f.secondary.denominator,
               "primary": lambda f: f.primary.exact, "secondary": lambda f: f.secondary.exact}
RECORD_FIELDS = {"spend_usd", "impressions", "clicks", "interactions", "video_starts", "count",
                 "numerator", "denominator", "max_spend_usd", "playbacks_at_start", "playbacks_at_end",
                 "cta_clicks"}
OPS = {"sum", "difference", "ratio", "rate_pct", "product", "min", "max"}


@dataclass(frozen=True)
class Computed:
    op: str
    value: Optional[float]
    exact: Optional[Fraction]
    status: str  # confirmed | unavailable
    source_ids: tuple[str, ...]


def resolve(ref: str, snap: Snapshot, facts: list[Fact]) -> tuple[Optional[Fraction], tuple[str, ...]]:
    target, _, fld = ref.rpartition(".")
    if "@" in target:
        ad, sid = target.split("@", 1)
        f = next((f for f in facts if f.ad_id == ad and f.scope_id == sid), None)
        if f is None or fld not in FACT_FIELDS:
            raise KeyError(f"unknown fact reference {ref!r}")
        v = FACT_FIELDS[fld](f)
        return (None if v is None else stats.frac(v)), f.m.source_ids
    if fld not in RECORD_FIELDS:
        raise KeyError(f"field {fld!r} is not computable")
    rec = next((r for r in snap.all_visible_records() if r.source_id == target and hasattr(r, fld)), None)
    if rec is None:
        raise KeyError(f"{target} is not a visible record with {fld!r} at {snap.as_of}")
    snap.assert_visible(rec)
    v = getattr(rec, fld)
    return (None if v is None else stats.frac(v)), (target,)


def compute(snap: Snapshot, facts: list[Fact], op: str, operands: list[str]) -> Computed:
    if op not in OPS:
        raise ValueError(f"op must be one of {sorted(OPS)}")
    vals, sids = [], []
    for ref in operands:
        v, s = resolve(ref, snap, facts)
        vals.append(v)
        sids += s
    sids = tuple(dict.fromkeys(sids))
    if any(v is None for v in vals) or not vals:
        return Computed(op, None, None, "unavailable", sids)
    if op == "sum":
        x = sum(vals, Fraction(0))
    elif op == "difference":
        x = vals[0] - sum(vals[1:], Fraction(0))
    elif op == "product":
        x = Fraction(1)
        for v in vals:
            x *= v
    elif op == "min":
        x = min(vals)
    elif op == "max":
        x = max(vals)
    else:
        if len(vals) != 2:
            raise ValueError(f"{op} takes exactly two operands")
        x = stats.ratio(*vals) if op == "ratio" else stats.rate_pct(*vals)
    if x is None:
        return Computed(op, None, None, "unavailable", sids)
    return Computed(op, stats.display(x), x, "confirmed", sids)


def compare_breakdown(snap: Snapshot, by: str = "scope_id", opts: FactOptions = FactOptions(),
                      ad_ids: Optional[list[str]] = None) -> dict:
    """Pooled metrics per (group, ad) and per ad overall, client deliveries only.
    `simpson_warning` is set when the ad that wins pooled is not the winner in any
    group where both compete (ratio-of-sums across groups can mislead)."""
    def group_of(d):
        if by in ("scope_id", "ad_id", "delivery_date"):
            return getattr(d, by)
        return getattr(snap.scopes[d.scope_id], by)

    ds = [d for d in snap.client_deliveries() if ad_ids is None or d.ad_id in ad_ids]
    cells: dict[tuple, list] = defaultdict(list)
    per_ad: dict[str, list] = defaultdict(list)
    for d in ds:
        cells[(group_of(d), d.ad_id)].append(d)
        per_ad[d.ad_id].append(d)
    rows = [{"group": g, "ad_id": ad, "m": measure(snap, v, opts, ad)} for (g, ad), v in sorted(cells.items(), key=str)]
    pooled = {ad: measure(snap, v, opts, ad) for ad, v in sorted(per_ad.items())}

    def best(ms: dict):
        ok = {a: m.primary.exact for a, m in ms.items() if m.primary.exact is not None}
        if not ok:
            return None
        rev = snap.request.objective != "cost_per_outcome"
        return sorted(ok, key=lambda a: (-ok[a] if rev else ok[a], a))[0]

    pooled_best = best(pooled)
    group_best = {}
    for g in sorted({r["group"] for r in rows}, key=str):
        ms = {r["ad_id"]: r["m"] for r in rows if r["group"] == g}
        if len(ms) > 1:
            group_best[g] = best(ms)
    simpson = bool(group_best) and pooled_best is not None and pooled_best not in group_best.values()
    return {"by": by, "rows": rows, "pooled": pooled, "pooled_best": pooled_best,
            "group_best": group_best, "simpson_warning": simpson}
