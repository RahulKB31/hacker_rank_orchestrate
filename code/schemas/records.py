"""Typed, immutable records for every dataset table.

Plain frozen dataclasses: the data is read-only and small, and these records are
never produced by a model (LLM-facing schemas will be Pydantic, from Phase 3/4).
Every record exposes `source_id`, the ID a plan may cite in `evidence_refs_json`.
Dates are kept as ISO `YYYY-MM-DD` strings; validate_data.py checks the format,
so string comparison is date comparison.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True, slots=True)
class Request:
    case_id: str
    campaign_id: str
    question: str
    as_of: str
    decision_deadline: str
    budget_usd: float
    objective: str
    success_event: str
    outcome_value_usd: Optional[float]
    incentive_cost_usd: Optional[float]
    secondary_metric: str
    secondary_operator: str
    secondary_limit_pct: float
    is_sample: bool = False

    @property
    def source_id(self) -> str:
        return self.case_id


@dataclass(frozen=True, slots=True)
class Brief:
    campaign_id: str
    path: str  # relative to the dataset dir
    text: str

    @property
    def source_id(self) -> str:
        return self.campaign_id


@dataclass(frozen=True, slots=True)
class Scope:
    scope_id: str
    case_id: Optional[str]  # None = peer scope
    country: str
    region: Optional[str]
    audience: str
    platform: str
    channel: str
    device: Optional[str]
    os: Optional[str]
    language: Optional[str]
    age_band: Optional[str]
    eligible: Optional[bool]  # None for peer scopes
    max_spend_usd: Optional[float]  # None = no scope cap stated

    @property
    def source_id(self) -> str:
        return self.scope_id

    @property
    def is_peer(self) -> bool:
        return self.case_id is None


@dataclass(frozen=True, slots=True)
class Ad:
    ad_id: str
    campaign_id: str
    ad_copy: Optional[str]
    cta: Optional[str]
    media_paths: tuple[str, ...]  # newline-split; () when the ad has no media
    ad_source: str  # 'campaign' | 'peer'
    brand: str

    @property
    def source_id(self) -> str:
        return self.ad_id

    @property
    def is_carousel(self) -> bool:
        return len(self.media_paths) > 1


@dataclass(frozen=True, slots=True)
class Delivery:
    delivery_id: str
    scope_id: str
    delivery_date: str
    impressions: int
    clicks: int
    interactions: Optional[int]
    video_starts: Optional[int]
    spend_usd: float
    ad_id: str

    @property
    def source_id(self) -> str:
        return self.delivery_id


@dataclass(frozen=True, slots=True)
class OutcomeReport:
    report_id: str
    delivery_id: str
    event: str
    stage: str  # 'funnel' | 'outcome'
    count: Optional[int]  # None = pending (settles_on set)
    reported_on: str
    settles_on: Optional[str]
    measurement_definition: Optional[str]

    @property
    def source_id(self) -> str:
        return self.report_id

    @property
    def is_pending(self) -> bool:
        return self.count is None


@dataclass(frozen=True, slots=True)
class SecondaryReport:
    report_id: str
    delivery_id: str
    metric: str
    numerator: Optional[int]  # None = pending
    denominator: Optional[int]
    window_days: int
    reported_on: str
    settles_on: Optional[str]

    @property
    def source_id(self) -> str:
        return self.report_id

    @property
    def is_pending(self) -> bool:
        return self.numerator is None


@dataclass(frozen=True, slots=True)
class AdLimit:
    limit_id: str
    scope_id: str
    ad_id: str
    max_spend_usd: Optional[float]
    remaining_capacity: Optional[int]  # units, not dollars
    effective_on: str
    reported_on: str
    reason: str

    @property
    def source_id(self) -> str:
        return self.limit_id


@dataclass(frozen=True, slots=True)
class ABArm:
    comparison_id: str
    arm_id: str
    delivery_id: str
    assignment_method: str
    changed_element: str
    held_fixed: str
    reported_on: str

    @property
    def source_id(self) -> str:
        return self.comparison_id


@dataclass(frozen=True, slots=True)
class VideoSegment:
    segment_report_id: str
    delivery_id: str
    segment_start_ms: int
    segment_end_ms: int
    playbacks_at_start: int
    playbacks_at_end: int
    cta_clicks: Optional[int]
    reported_on: str

    @property
    def source_id(self) -> str:
        return self.segment_report_id
