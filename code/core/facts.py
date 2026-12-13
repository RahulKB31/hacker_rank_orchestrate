"""Fact table: one row per (ad, scope) and per arbitrary delivery set (comparison arm).

Arithmetic rules (CLAUDE.md rule 6):

* Ratio of sums: CPO = Σspend / Σoutcomes; rate = Σnumerator / Σdenominator.
* Every decision is per scope; pooling across scopes happens only for comparison
  arms, and the arm records that it pooled.
* Status:
  - `confirmed`: every delivery in the set has a settled visible report;
  - `pending`: some report is visible but unsettled (count/numerator NULL);
    value is null, `meets_limit` null;
  - `unavailable`: a report is missing, a denominator is zero, two different
    measurement definitions would be pooled, or net value has no unit value;
  - `partial_window`: settled, but a report's window is shorter than a window the
    request requires (only when a requirement is given).
* Pass/fail uses exact fractions; the operator decides equality.

Pooling (A7): deliveries of the same ad in the same scope are pooled when they
measure the same event; two different non-NULL measurement definitions make the
pool `unavailable` (flag `definition_conflict`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Iterable, Optional

from core import stats
from core.snapshot import Snapshot
from schemas.records import Delivery, OutcomeReport, SecondaryReport

PRIMARY_UNITS = {"cost_per_outcome": "USD", "max_confirmed_outcomes": "count", "net_value": "USD"}


@dataclass(frozen=True)
class FactOptions:
    """Inputs that come from verified constraints, never from the LLM directly."""
    value_per_outcome: dict[str, Fraction] = field(default_factory=dict)  # ad_id -> value (value_terms)
    prefer_definition: Optional[str] = None  # source_precedence
    demote_definition: Optional[str] = None
    extra_rates: tuple[tuple[str, str, float], ...] = ()  # (metric, operator, limit) for quality_floor
    required_window_days: Optional[int] = None


@dataclass(frozen=True)
class Metric:
    name: str
    value: Optional[float]
    unit: str
    status: str
    exact: Optional[Fraction] = None

    def to_json(self) -> dict:
        return {"name": self.name, "value": self.value, "unit": self.unit, "status": self.status}


@dataclass(frozen=True)
class Rate:
    name: str
    value: Optional[float]
    status: str
    operator: str
    limit: float
    meets_limit: Optional[bool]
    numerator: Optional[int]
    denominator: Optional[int]
    window_days: Optional[int]
    exact: Optional[Fraction] = None
    settles_on: Optional[str] = None
    fragile: Optional[bool] = None
    source_ids: tuple[str, ...] = ()

    def to_json(self) -> dict:
        return {"name": self.name, "value": self.value, "unit": "percent", "status": self.status,
                "operator": self.operator, "limit": self.limit, "meets_limit": self.meets_limit}

    @property
    def headroom(self) -> Fraction:
        """Distance to the limit in the passing direction (larger = safer); 0 if not confirmed."""
        if self.exact is None:
            return Fraction(0)
        lim = stats.frac(self.limit)
        return lim - self.exact if self.operator in ("<=", "<") else self.exact - lim


@dataclass(frozen=True)
class Measurement:
    """Pooled metrics for one set of deliveries."""
    delivery_ids: tuple[str, ...]
    spend: Fraction
    outcomes: Optional[int]
    outcome_status: str
    primary: Metric
    secondary: Rate
    extra: dict[str, Rate]
    funnel: dict[str, int]
    value_per_outcome: Optional[Fraction]
    flags: tuple[str, ...]
    source_ids: tuple[str, ...]
    settles_on: Optional[str]

    @property
    def spend_usd(self) -> float:
        return float(self.spend)


@dataclass(frozen=True)
class Fact:
    ad_id: str
    scope_id: str
    side: str  # client | peer
    eligible: Optional[bool]
    scope_cap: Optional[float]
    ad_cap: Optional[float]
    ad_cap_source: Optional[str]
    m: Measurement

    # convenience pass-throughs
    @property
    def primary(self) -> Metric:
        return self.m.primary

    @property
    def secondary(self) -> Rate:
        return self.m.secondary

    @property
    def outcomes(self) -> Optional[int]:
        return self.m.outcomes

    @property
    def spend(self) -> Fraction:
        return self.m.spend

    @property
    def key(self) -> tuple[str, str]:
        return self.ad_id, self.scope_id

    def to_decision_metric(self) -> dict:
        """One `decision_metrics_json` entry (dataset/output_json.md)."""
        return {
            "ad_variant_id": self.ad_id,
            "scope": {"scope_id": self.scope_id},
            "spend_usd": stats.display(self.m.spend),
            "qualifying_outcomes": self.m.outcomes,
            "primary": self.primary.to_json(),
            "secondary": self.secondary.to_json(),
        }


# ---- report selection ---------------------------------------------------------

def _pick_outcome(snap: Snapshot, did: str, event: str, opts: FactOptions) -> tuple[Optional[OutcomeReport], Optional[str]]:
    """Latest visible report (A1), unless a verified source_precedence prefers another source."""
    if not opts.prefer_definition and not opts.demote_definition:
        return snap.outcomes.get((did, event)), None
    rows = snap.history(did, event, "outcome")
    if not rows:
        return None, None
    prefer = (opts.prefer_definition or "").lower()
    demote = (opts.demote_definition or "").lower()
    preferred = [r for r in rows if prefer and prefer in (r.measurement_definition or "").lower()]
    if preferred:
        chosen = preferred[-1]
    else:
        kept = [r for r in rows if not (demote and demote in (r.measurement_definition or "").lower())]
        chosen = (kept or rows)[-1]
    flag = "source_precedence" if chosen is not rows[-1] else None
    return chosen, flag


def _rate(snap: Snapshot, ds: list[Delivery], metric: str, operator: str, limit: float,
          opts: FactOptions) -> Rate:
    rows: list[Optional[SecondaryReport]] = [snap.secondaries.get((d.delivery_id, metric)) for d in ds]
    sids = tuple(r.report_id for r in rows if r is not None)
    windows = {r.window_days for r in rows if r is not None}
    window = min(windows) if windows else None
    base = dict(name=metric, operator=operator, limit=limit, window_days=window, source_ids=sids)
    if not ds or any(r is None for r in rows):
        return Rate(value=None, status="unavailable", meets_limit=None, numerator=None, denominator=None, **base)
    pend = [r for r in rows if r.is_pending]
    if pend:
        settle = max((r.settles_on for r in pend if r.settles_on), default=None)
        return Rate(value=None, status="pending", meets_limit=None, numerator=None, denominator=None,
                    settles_on=settle, **base)
    num = sum(r.numerator for r in rows)
    den = sum(r.denominator or 0 for r in rows)
    exact = stats.rate_pct(num, den) if 0 <= num <= den else None  # num > den: invalid report
    if exact is None:
        return Rate(value=None, status="unavailable", meets_limit=None, numerator=num, denominator=den, **base)
    status = "confirmed"
    if opts.required_window_days and window is not None and window < opts.required_window_days:
        status = "partial_window"
    meets = stats.passes(exact, operator, limit) if status == "confirmed" else None
    return Rate(value=stats.display(exact), status=status, meets_limit=meets, numerator=num,
                denominator=den, exact=exact, fragile=stats.fragile(num, den, operator, limit), **base)


def measure(snap: Snapshot, deliveries: Iterable[Delivery], opts: FactOptions = FactOptions(),
            ad_id: Optional[str] = None) -> Measurement:
    """Pool a set of visible deliveries. `ad_id` selects the per-ad unit value (value_terms)."""
    r = snap.request
    ds = sorted(deliveries, key=lambda d: d.delivery_id)
    for d in ds:
        snap.assert_visible(d)
    flags: list[str] = []
    picked = []
    for d in ds:
        o, flag = _pick_outcome(snap, d.delivery_id, r.success_event, opts)
        if o is not None:
            snap.assert_visible(o)
        picked.append(o)
        if flag:
            flags.append(flag)
    spend = sum((stats.frac(d.spend_usd) for d in ds), Fraction(0))

    defs = {o.measurement_definition for o in picked if o is not None and o.measurement_definition}
    if not ds or any(o is None for o in picked):
        outcomes, ostatus = None, "unavailable"
        flags.append("no_deliveries" if not ds else "missing_outcome_report")
    elif any(o.is_pending for o in picked):
        outcomes, ostatus = None, "pending"
    elif len(defs) > 1 and len(ds) > 1:
        outcomes, ostatus = None, "unavailable"
        flags.append("definition_conflict")
    else:
        outcomes, ostatus = sum(o.count for o in picked), "confirmed"
    settles = max((o.settles_on for o in picked if o is not None and o.is_pending and o.settles_on),
                  default=None)

    if ad_id is not None and ad_id in opts.value_per_outcome:
        unit_value: Optional[Fraction] = opts.value_per_outcome[ad_id]
    elif r.outcome_value_usd is not None:
        unit_value = stats.frac(r.outcome_value_usd) - stats.frac(r.incentive_cost_usd or 0)
    else:
        unit_value = None

    name = r.objective
    unit = PRIMARY_UNITS.get(name, "USD")
    if ostatus != "confirmed":
        primary = Metric(name, None, unit, ostatus)
    elif name == "cost_per_outcome":
        v = stats.ratio(spend, outcomes)
        primary = Metric(name, stats.display(v), unit, "confirmed" if v is not None else "unavailable", v)
    elif name == "max_confirmed_outcomes":
        primary = Metric(name, outcomes, unit, "confirmed", Fraction(outcomes))
    elif name == "net_value":
        if unit_value is None:
            primary = Metric(name, None, unit, "unavailable")
            flags.append("no_unit_value")
        else:
            v = outcomes * unit_value - spend
            primary = Metric(name, stats.display(v), unit, "confirmed", v)
    else:
        raise ValueError(f"unknown objective {name!r}")

    secondary = _rate(snap, ds, r.secondary_metric, r.secondary_operator, r.secondary_limit_pct, opts)
    extra = {m: _rate(snap, ds, m, op, lim, opts) for m, op, lim in opts.extra_rates}

    funnel: dict[str, int] = {
        "impressions": sum(d.impressions for d in ds),
        "clicks": sum(d.clicks for d in ds),
    }
    if any(d.interactions is not None for d in ds):
        funnel["interactions"] = sum(d.interactions or 0 for d in ds)
    if any(d.video_starts is not None for d in ds):
        funnel["video_starts"] = sum(d.video_starts or 0 for d in ds)
    for (did, ev), o in snap.outcomes.items():
        if ev != r.success_event and o.count is not None and did in {d.delivery_id for d in ds}:
            funnel[ev] = funnel.get(ev, 0) + o.count

    sids = [d.delivery_id for d in ds] + [o.report_id for o in picked if o is not None]
    sids += list(secondary.source_ids)
    for x in extra.values():
        sids += list(x.source_ids)
    return Measurement(
        delivery_ids=tuple(d.delivery_id for d in ds), spend=spend, outcomes=outcomes,
        outcome_status=ostatus, primary=primary, secondary=secondary, extra=extra, funnel=funnel,
        value_per_outcome=unit_value, flags=tuple(dict.fromkeys(flags)),
        source_ids=tuple(dict.fromkeys(sids)), settles_on=settles,
    )


def build_facts(snap: Snapshot, opts: FactOptions = FactOptions()) -> list[Fact]:
    """Facts for every (ad, scope) with a visible delivery: client pairs, then peer pairs."""
    out: list[Fact] = []
    groups: dict[tuple[str, str], list[Delivery]] = {}
    for d in snap.deliveries.values():
        groups.setdefault((d.scope_id, d.ad_id), []).append(d)
    for (sid, ad), ds in sorted(groups.items()):
        if sid in snap.scopes:
            sc = snap.scopes[sid]
            lim = snap.limits.get((sid, ad))
            out.append(Fact(ad, sid, "client", sc.eligible, sc.max_spend_usd,
                            lim.max_spend_usd if lim else None, lim.limit_id if lim else None,
                            measure(snap, ds, opts, ad)))
        else:
            out.append(Fact(ad, sid, "peer", None, None, None, None, measure(snap, ds, opts, ad)))
    return out


def decision_metrics(facts: list[Fact]) -> list[dict]:
    """`decision_metrics_json`: every client pair in an eligible scope (gold's inclusion rule)."""
    return [f.to_decision_metric() for f in facts if f.side == "client" and f.eligible]
