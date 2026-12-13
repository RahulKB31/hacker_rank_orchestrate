"""Case manifest (IDs and labels only, no metric values) and the retrieval checklist.

The analyst starts from the manifest and must retrieve values through tools. The
checklist lists the retrievals a plan for this case needs; `submit_plan` is refused
until every item is done, so retrieval is real and visible in the trace.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.snapshot import Snapshot


def manifest(snap: Snapshot, plan, parsed=None) -> dict:
    r = snap.request
    pairs = {}
    for d in snap.client_deliveries():
        pairs.setdefault(f"{d.ad_id}@{d.scope_id}", []).append(d.delivery_id)
    ledger = [{"pair": f"{e.ad_id}@{e.scope_id}", "fate": e.fate, "reason": e.reason,
               **({"flags": list(e.flags)} if e.flags else {})} for e in plan.ledger]
    out = {
        "request": {"objective": r.objective, "success_event": r.success_event,
                    "secondary_metric": r.secondary_metric, "secondary_operator": r.secondary_operator,
                    "campaign_brief": r.campaign_id if snap.brief else None, "as_of": "[[as_of]]",
                    "budget": "[[budget]]", "limit": "[[limit]]"},
        "scopes": [{"scope_id": s, "label": sc.region or sc.country, "audience": sc.audience,
                    "placement": f"{sc.platform} {sc.channel}", "language": sc.language, "eligible": sc.eligible}
                   for s, sc in sorted(snap.scopes.items())],
        "ads": [{"ad_id": a, "source": ad.ad_source, "cta": ad.cta,
                 "media": [p.rsplit(".", 1)[-1] for p in ad.media_paths]}
                for a, ad in sorted(snap.ads.items()) if ad.ad_source == "campaign"],
        "client_pairs": [{"pair": k, "delivery_ids": v} for k, v in sorted(pairs.items())],
        "peer_ads": sorted({d.ad_id for d in snap.peer_deliveries()}),
        "comparisons": {cid: sorted({a.arm_id for a in arms}) for cid, arms in sorted(snap.comparisons().items())},
        "video_segments": sorted({s.source_id for s in snap.segments}),
        "engine_plan": {"ledger": ledger, "unallocated": "[[unallocated]]",
                        "options": plan.options},
    }
    if parsed is not None:
        out["verified_constraints"] = [{"kind": c.kind, "span": c.span} for c in parsed.applied()]
        out["rejected_constraints"] = [{"kind": x.kind, "reason": x.reason} for x in parsed.rejected]
        out["test_pricing_given"] = parsed.pricing is not None
    return out


@dataclass
class Checklist:
    required: dict[str, str] = field(default_factory=dict)  # item -> human description
    done: set = field(default_factory=set)

    def mark(self, item: str) -> None:
        if item in self.required:
            self.done.add(item)

    def missing(self) -> list[str]:
        return [f"{k}: {v}" for k, v in self.required.items() if k not in self.done]


def checklist(snap: Snapshot, plan, parsed=None) -> Checklist:
    req: dict[str, str] = {}
    if snap.brief:
        req["get_brief"] = "read the campaign brief"
    for sid, sc in sorted(snap.scopes.items()):
        if sc.eligible:
            req[f"query_performance:{sid}"] = f"query performance in eligible scope {sid}"
    for cid in sorted(snap.comparisons()):
        req[f"get_comparison:{cid}"] = f"read completed comparison {cid}"
    funded_ads = sorted({a["ad_variant_id"] for a in plan.allocations})
    creative_relevant = bool(snap.comparisons() or snap.segments) or (
        parsed is not None and any("creative" in t for t in parsed.tags.values()))
    if creative_relevant:
        for ad in funded_ads:
            req[f"inspect_creative:{ad}"] = f"inspect the funded creative {ad}"
    if parsed is not None and parsed.pricing is not None:
        req["cost_test"] = "cost the proposed test with the verified prices"
    return Checklist(req)
