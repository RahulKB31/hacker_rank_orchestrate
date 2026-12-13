"""Synthetic cases built directly as Snapshots (no dataset IDs), for unit and property tests."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from core.snapshot import Snapshot
from schemas.records import ABArm, Ad, AdLimit, Delivery, OutcomeReport, Request, Scope, SecondaryReport

AS_OF = "2030-01-10"


@dataclass
class Synth:
    budget: float = 100.0
    objective: str = "cost_per_outcome"
    operator: str = "<="
    limit: float = 10.0
    question: str = "Where should the money go?"
    outcome_value: Optional[float] = None
    incentive: Optional[float] = None
    secondary_metric: str = "bad_rate"
    scopes: dict = field(default_factory=dict)
    ads: dict = field(default_factory=dict)
    deliveries: list = field(default_factory=list)
    outcomes: dict = field(default_factory=dict)
    secondaries: dict = field(default_factory=dict)
    limits: dict = field(default_factory=dict)
    superseded: list = field(default_factory=list)
    ab_arms: list = field(default_factory=list)
    _n: int = 0

    def scope(self, sid: str, eligible: bool = True, cap: Optional[float] = None, audience: str = "aud") -> "Synth":
        self.scopes[sid] = Scope(sid, "case_x", "US", sid, audience, "fb", "feed", None, None, None, None, eligible, cap)
        return self

    def ad(self, ad_id: str, copy: str = "copy", cta: str = "Learn More", media=("m.jpg",)) -> "Synth":
        self.ads[ad_id] = Ad(ad_id, "camp_x", copy, cta, tuple(media), "campaign", "Brand")
        return self

    def pair(self, ad: str, sid: str, spend: float, outcomes: Optional[int], num: Optional[int], den: Optional[int],
             ad_cap: Optional[float] = None, definition: Optional[str] = None, date: str = "2030-01-01",
             extra: Optional[dict] = None) -> str:
        if ad not in self.ads:
            self.ad(ad)
        self._n += 1
        did = f"d{self._n}"
        self.deliveries.append(Delivery(did, sid, date, 1000, 50, None, None, spend, ad))
        self.outcomes[(did, "win")] = OutcomeReport(f"o{self._n}", did, "win", "outcome", outcomes, "2030-01-05",
                                                    None if outcomes is not None else "2030-02-01", definition)
        self.secondaries[(did, self.secondary_metric)] = SecondaryReport(
            f"s{self._n}", did, self.secondary_metric, num, den, 7, "2030-01-05",
            None if num is not None else "2030-02-01")
        for metric, (en, ed) in (extra or {}).items():
            self.secondaries[(did, metric)] = SecondaryReport(f"x{self._n}{metric}", did, metric, en, ed, 7,
                                                              "2030-01-05", None if en is not None else "2030-02-01")
        if ad_cap is not None:
            self.limits[(sid, ad)] = AdLimit(f"l{self._n}", sid, ad, ad_cap, None, "2030-01-02", "2030-01-02",
                                             "Current signed spend clearance.")
        return did

    def ab(self, comparison_id: str, arms: dict, changed: str, held: str, method: str = "random split") -> "Synth":
        """arms: {arm_id: [delivery_id, ...]}."""
        for arm_id, dids in arms.items():
            for did in dids:
                self.ab_arms.append(ABArm(comparison_id, arm_id, did, method, changed, held, "2030-01-06"))
        return self

    def build(self) -> Snapshot:
        req = Request("case_x", "camp_x", self.question, AS_OF, "2030-01-12", self.budget, self.objective, "win",
                      self.outcome_value, self.incentive, self.secondary_metric, self.operator, self.limit)
        return Snapshot(request=req, brief=None, scopes=dict(self.scopes), peer_scopes={}, ads=dict(self.ads),
                        deliveries={d.delivery_id: d for d in self.deliveries}, outcomes=dict(self.outcomes),
                        secondaries=dict(self.secondaries), limits=dict(self.limits), limits_announced=[],
                        ab_arms=list(self.ab_arms), segments=[], superseded=list(self.superseded))
