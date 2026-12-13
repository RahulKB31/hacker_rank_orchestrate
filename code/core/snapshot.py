"""Cutoff snapshot: everything a case may see at its `as_of`, and nothing else.

This is the single choke point for cutoff discipline (CLAUDE.md rule 4). Every
tool must read a `Snapshot`, never `Tables`.

Visibility rules (PROJECT_UNDERSTANDING.md A1, A2, A8):

* A delivery is visible when `delivery_date <= as_of` (A8).
* A report/limit/comparison/segment row is visible when `reported_on <= as_of`
  and the delivery it describes is visible.
* For each (delivery, event) and (delivery, metric) the latest visible
  `reported_on` wins (A1). Earlier visible rows are kept as `superseded`.
* An ad limit **applies** when visible and `effective_on <= as_of`; the latest
  such row per (scope, ad) wins. Visible rows that take effect later are
  `limits_announced` (A2): they can be mentioned, not applied.
* Rows that are not visible go to `invisible` with their dates, so a plan can say
  "arrives on X" without ever counting them.

Scope of a case: its client scopes (`case_scopes.case_id`), the deliveries in
them, the campaign's own ad catalog, and the campaign's peer ads with their peer
scopes and deliveries (peer ads carry the client `campaign_id`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Optional, Union

from data_pipeline.warehouse import Tables
from schemas.records import (
    ABArm, Ad, AdLimit, Brief, Delivery, OutcomeReport, Request, Scope,
    SecondaryReport, VideoSegment,
)

Record = Union[OutcomeReport, SecondaryReport, AdLimit, ABArm, VideoSegment, Delivery]


class LeakageError(AssertionError):
    """A record dated after the case cutoff reached code that would count it."""


@dataclass(frozen=True, slots=True)
class InvisibleRecord:
    source_id: str
    kind: str  # delivery | outcome_report | secondary_report | ad_limit | ab_test | video_segment
    delivery_id: Optional[str]
    date: str  # reported_on, or delivery_date for deliveries
    settles_on: Optional[str] = None


@dataclass
class Snapshot:
    request: Request
    brief: Optional[Brief]
    scopes: dict[str, Scope]  # client scopes of this case
    peer_scopes: dict[str, Scope]
    ads: dict[str, Ad]  # campaign catalog + peer ads of this campaign
    deliveries: dict[str, Delivery]  # visible, client + peer
    outcomes: dict[tuple[str, str], OutcomeReport]  # (delivery_id, event) -> latest visible
    secondaries: dict[tuple[str, str], SecondaryReport]  # (delivery_id, metric) -> latest visible
    limits: dict[tuple[str, str], AdLimit]  # (scope_id, ad_id) -> applicable now
    limits_announced: list[AdLimit]
    ab_arms: list[ABArm]
    segments: list[VideoSegment]
    superseded: list[Union[OutcomeReport, SecondaryReport, AdLimit]] = field(default_factory=list)
    invisible: list[InvisibleRecord] = field(default_factory=list)

    @property
    def as_of(self) -> str:
        return self.request.as_of

    @property
    def case_id(self) -> str:
        return self.request.case_id

    # ---- views used by later phases ------------------------------------
    def client_deliveries(self, scope_id: Optional[str] = None) -> list[Delivery]:
        return [d for d in self.deliveries.values()
                if d.scope_id in self.scopes and (scope_id is None or d.scope_id == scope_id)]

    def peer_deliveries(self) -> list[Delivery]:
        return [d for d in self.deliveries.values() if d.scope_id in self.peer_scopes]

    def comparisons(self) -> dict[str, list[ABArm]]:
        out: dict[str, list[ABArm]] = {}
        for a in self.ab_arms:
            out.setdefault(a.comparison_id, []).append(a)
        return out

    def history(self, delivery_id: str, key: str, kind: str = "outcome") -> list:
        """Every visible row for (delivery, event|metric), oldest first. The last one is
        the A1 winner; earlier ones are superseded. Used by source-precedence rules."""
        latest = (self.outcomes if kind == "outcome" else self.secondaries).get((delivery_id, key))
        attr = "event" if kind == "outcome" else "metric"
        cls = OutcomeReport if kind == "outcome" else SecondaryReport
        rows = [r for r in self.superseded if isinstance(r, cls)
                and r.delivery_id == delivery_id and getattr(r, attr) == key]
        if latest is not None:
            rows.append(latest)
        return sorted(rows, key=lambda r: r.reported_on)

    def all_visible_records(self) -> Iterable[Record]:
        yield from self.deliveries.values()
        yield from self.outcomes.values()
        yield from self.secondaries.values()
        yield from self.limits.values()
        yield from self.limits_announced
        yield from self.ab_arms
        yield from self.segments
        yield from self.superseded

    def source_ids(self) -> frozenset[str]:
        """Every ID a plan for this case may cite. Becomes the citation enum in Phase 4."""
        ids = {self.case_id}
        if self.brief:
            ids.add(self.brief.source_id)
        ids.update(self.scopes)
        ids.update(self.peer_scopes)
        ids.update(self.ads)
        ids.update(r.source_id for r in self.all_visible_records())
        return frozenset(ids)

    # ---- cutoff guard ----------------------------------------------------
    def assert_visible(self, record: Record) -> None:
        """Tool handlers call this on every record they return (CLAUDE.md rule 4)."""
        date = record.delivery_date if isinstance(record, Delivery) else record.reported_on
        if date > self.as_of:
            raise LeakageError(f"{record.source_id} dated {date} is after as_of {self.as_of} "
                               f"for {self.case_id}")
        did = getattr(record, "delivery_id", None)
        if did is not None and not isinstance(record, Delivery) and did not in self.deliveries:
            raise LeakageError(f"{record.source_id} describes {did}, which is not visible "
                               f"at {self.as_of} for {self.case_id}")

    def assert_no_leakage(self) -> None:
        for r in self.all_visible_records():
            self.assert_visible(r)


def _latest(rows: list, key) -> tuple[dict, list]:
    """Group rows by key; latest reported_on wins. Returns (latest_by_key, superseded)."""
    best: dict = {}
    superseded: list = []
    for r in sorted(rows, key=lambda r: r.reported_on):
        k = key(r)
        if k in best:
            superseded.append(best[k])
        best[k] = r
    return best, superseded


def build_snapshot(tables: Tables, case_id: str, as_of: Optional[str] = None) -> Snapshot:
    """Build the cutoff view for one case. `as_of` defaults to the request's own cutoff;
    passing another date is for what-if and metamorphic tests only."""
    request = tables.requests[case_id]
    if as_of is not None and as_of != request.as_of:
        from dataclasses import replace
        request = replace(request, as_of=as_of)
    cutoff = request.as_of
    invisible: list[InvisibleRecord] = []

    scopes = {s.scope_id: s for s in tables.scopes_by_case.get(case_id, [])}
    ads = {a.ad_id: a for a in tables.ads_by_campaign.get(request.campaign_id, [])}
    peer_ad_ids = {a.ad_id for a in ads.values() if a.ad_source == "peer"}

    # candidate deliveries: client scopes of this case + peer ads of this campaign
    candidates: list[Delivery] = [d for sid in scopes for d in tables.deliveries_by_scope.get(sid, [])]
    peer_scopes: dict[str, Scope] = {}
    if peer_ad_ids:
        for sid, s in tables.scopes.items():
            if s.is_peer:
                for d in tables.deliveries_by_scope.get(sid, []):
                    if d.ad_id in peer_ad_ids:
                        candidates.append(d)
                        peer_scopes[sid] = s

    deliveries: dict[str, Delivery] = {}
    hidden_deliveries: set[str] = set()
    for d in candidates:
        if d.delivery_date <= cutoff:
            deliveries[d.delivery_id] = d
        else:
            hidden_deliveries.add(d.delivery_id)
            invisible.append(InvisibleRecord(d.delivery_id, "delivery", d.delivery_id, d.delivery_date))

    def split(rows: list, kind: str) -> list:
        visible = []
        for r in rows:
            if r.delivery_id in deliveries and r.reported_on <= cutoff:
                visible.append(r)
            else:
                invisible.append(InvisibleRecord(r.source_id, kind, r.delivery_id, r.reported_on,
                                                 getattr(r, "settles_on", None)))
        return visible

    all_ids = list(deliveries) + sorted(hidden_deliveries)
    outcome_rows = split([o for did in all_ids for o in tables.outcomes_by_delivery.get(did, [])],
                         "outcome_report")
    secondary_rows = split([s for did in all_ids for s in tables.secondaries_by_delivery.get(did, [])],
                           "secondary_report")
    ab_rows = split([a for did in all_ids for a in tables.ab_by_delivery.get(did, [])], "ab_test")
    seg_rows = split([v for did in all_ids for v in tables.segments_by_delivery.get(did, [])],
                     "video_segment")

    outcomes, sup_o = _latest(outcome_rows, lambda o: (o.delivery_id, o.event))
    secondaries, sup_s = _latest(secondary_rows, lambda s: (s.delivery_id, s.metric))

    # ad limits (client scopes only; limits are keyed by scope + ad, not delivery)
    applicable_rows: list[AdLimit] = []
    announced: list[AdLimit] = []
    for sid in scopes:
        for l in tables.limits_by_scope.get(sid, []):
            if l.reported_on > cutoff:
                invisible.append(InvisibleRecord(l.limit_id, "ad_limit", None, l.reported_on))
            elif l.effective_on > cutoff:
                announced.append(l)
            else:
                applicable_rows.append(l)
    limits: dict[tuple[str, str], AdLimit] = {}
    sup_l: list[AdLimit] = []
    for l in sorted(applicable_rows, key=lambda l: (l.reported_on, l.effective_on, l.limit_id)):
        k = (l.scope_id, l.ad_id)
        if k in limits:
            sup_l.append(limits[k])
        limits[k] = l

    snap = Snapshot(
        request=request, brief=tables.briefs.get(request.campaign_id), scopes=scopes,
        peer_scopes=peer_scopes, ads=ads, deliveries=deliveries, outcomes=outcomes,
        secondaries=secondaries, limits=limits, limits_announced=announced,
        ab_arms=ab_rows, segments=seg_rows, superseded=sup_o + sup_s + sup_l,
        invisible=invisible,
    )
    snap.assert_no_leakage()
    return snap
