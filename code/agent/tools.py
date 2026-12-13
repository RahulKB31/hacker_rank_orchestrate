"""Analyst tools in four capability groups. Every handler is scoped to one Snapshot and
asserts each record it returns is visible at as_of (CLAUDE.md rule 4).

Values come back with the placeholder key that renders them, so the analyst can cite a
value in its text without typing it.

  Data Retrieval        get_brief, get_delivery, query_performance
  Performance Analysis  compare_breakdown, compute, get_comparison
  Creative Intelligence inspect_creative, list_peer_ads, ask_creative (media cards: Phase 5)
  Experimentation       cost_test, what_if
"""
from __future__ import annotations

import json
from typing import Callable

from agent.assemble import CaseContext
from agent.renderer import usd, window
from core.compute import compare_breakdown, compute
from data_pipeline.media import ad_media_hashes
from optimisation.solver import solve

GROUPS = {
    "Data Retrieval": ("get_brief", "get_delivery", "query_performance"),
    "Performance Analysis": ("compare_breakdown", "compute", "get_comparison"),
    "Creative Intelligence": ("inspect_creative", "list_peer_ads", "ask_creative"),
    "Experimentation": ("cost_test", "what_if"),
}


def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def tool_specs(ctx: CaseContext) -> list[dict]:
    snap = ctx.snap
    ids = sorted(snap.scopes)
    ads = sorted(snap.ads)
    dels = sorted(snap.deliveries)
    cmps = sorted(snap.comparisons()) or ["none"]
    specs = [
        ("get_brief", "Data Retrieval: the campaign brief text (goal, audience, qualifying outcome, budget, deadline).",
         _obj({}, [])),
        ("get_delivery", "Data Retrieval: one visible delivery record with its outcome and secondary reports.",
         _obj({"delivery_id": {"type": "string", "enum": dels}}, ["delivery_id"])),
        ("query_performance", "Data Retrieval: pooled primary and secondary metrics (with status and the "
         "placeholder keys to cite them) for client pairs in one scope, optionally one ad.",
         _obj({"scope_id": {"type": "string", "enum": ids},
               "ad_id": {"type": ["string", "null"], "enum": ads + [None]}}, ["scope_id", "ad_id"])),
        ("compare_breakdown", "Performance Analysis: metrics per group and pooled per ad, with a Simpson's "
         "paradox warning when the pooled winner differs from the per-group winners.",
         _obj({"by": {"type": "string", "enum": ["scope_id", "region", "audience", "platform", "channel",
                                                   "device", "os", "language", "age_band"]}}, ["by"])),
        ("compute", "Performance Analysis: exact arithmetic on record fields. operands are references like "
         "'<ad>@<scope>.spend', '<ad>@<scope>.outcomes', '<report_id>.numerator' (never typed numbers). "
         "Returns a placeholder key for the result.",
         _obj({"op": {"type": "string", "enum": ["sum", "difference", "product", "min", "max", "ratio", "rate_pct"]},
               "operands": {"type": "array", "items": {"type": "string"}}}, ["op", "operands"])),
        ("get_comparison", "Performance Analysis: a completed A/B comparison: arms, pooled results, what the "
         "records show changed, and whether one element is isolated (only then may an element get credit).",
         _obj({"comparison_id": {"type": "string", "enum": cmps}}, ["comparison_id"])),
        ("inspect_creative", "Creative Intelligence: an ad's copy, CTA, media files (hash per frame) and any "
         "video segment engagement reports.",
         _obj({"ad_id": {"type": "string", "enum": ads}}, ["ad_id"])),
        ("list_peer_ads", "Creative Intelligence: peer ads with their deliveries and comparability notes.",
         _obj({}, [])),
        ("ask_creative", "Creative Intelligence: a question about what a media file shows or says. Media "
         "cards (OCR/ASR/vision) arrive in a later phase; until then this reports that the answer is unverified.",
         _obj({"ad_id": {"type": "string", "enum": ads}, "question": {"type": "string"}}, ["ad_id", "question"])),
        ("cost_test", "Experimentation: cost and feasibility of a two-arm test with the request's verified "
         "prices and the budget left after the rollout.", _obj({}, [])),
        ("what_if", "Experimentation: rerun the decision engine with a different total budget (sensitivity). "
         "Does not change the plan.", _obj({"budget_change": {"type": "string",
                                                               "enum": ["minus_25pct", "minus_10pct", "plus_10pct", "plus_25pct"]}},
                                          ["budget_change"])),
    ]
    return [{"name": n, "description": d, "input_schema": s, "strict": True} for n, d, s in specs]


class Tools:
    def __init__(self, ctx: CaseContext):
        self.ctx = ctx
        self.snap = ctx.snap
        self.n_calc = 0
        self.handlers: dict[str, Callable[..., dict]] = {
            "get_brief": self.get_brief, "get_delivery": self.get_delivery,
            "query_performance": self.query_performance, "compare_breakdown": self.compare_breakdown,
            "compute": self.compute, "get_comparison": self.get_comparison,
            "inspect_creative": self.inspect_creative, "list_peer_ads": self.list_peer_ads,
            "ask_creative": self.ask_creative, "cost_test": self.cost_test, "what_if": self.what_if}

    def run(self, name: str, args: dict) -> tuple[str, bool]:
        """(JSON result, is_error)."""
        h = self.handlers.get(name)
        if h is None:
            return json.dumps({"error": f"unknown tool {name}"}), True
        try:
            return json.dumps(h(**args), ensure_ascii=False, default=str), False
        except (KeyError, ValueError, TypeError) as e:
            return json.dumps({"error": f"{type(e).__name__}: {e}"}), True

    # ---- Data Retrieval -----------------------------------------------------------
    def get_brief(self) -> dict:
        b = self.snap.brief
        if b is None:
            return {"brief": None}
        return {"source_id": b.source_id, "text": b.text}

    def get_delivery(self, delivery_id: str) -> dict:
        d = self.snap.deliveries[delivery_id]
        self.snap.assert_visible(d)
        r = self.snap.request
        out = {"source_id": d.delivery_id, "ad_id": d.ad_id, "scope_id": d.scope_id, "date": d.delivery_date,
               "spend": usd(d.spend_usd), "impressions": d.impressions, "clicks": d.clicks}
        o = self.snap.outcomes.get((delivery_id, r.success_event))
        if o is not None:
            self.snap.assert_visible(o)
            out["outcome_report"] = {"source_id": o.source_id, "count": o.count, "pending": o.is_pending,
                                     "definition": o.measurement_definition}
        s = self.snap.secondaries.get((delivery_id, r.secondary_metric))
        if s is not None:
            self.snap.assert_visible(s)
            out["secondary_report"] = {"source_id": s.source_id, "numerator": s.numerator,
                                       "denominator": s.denominator, "window_days": s.window_days}
        return out

    def query_performance(self, scope_id: str, ad_id=None) -> dict:
        if scope_id not in self.snap.scopes:
            raise KeyError(f"{scope_id} is not a client scope of this case")
        rows = []
        for f in self.ctx.plan.facts:
            if f.side != "client" or f.scope_id != scope_id or (ad_id and f.ad_id != ad_id):
                continue
            for did in f.m.delivery_ids:
                self.snap.assert_visible(self.snap.deliveries[did])
            k = f"{f.ad_id}@{f.scope_id}"
            e = self.ctx.plan.entry(f.ad_id, f.scope_id)
            rows.append({"pair": k, "eligible": f.eligible, "spend": usd(f.spend), "outcomes": f.outcomes,
                         "outcome_status": f.m.outcome_status, "primary": f.primary.to_json(),
                         "secondary": f.secondary.to_json(), "secondary_counts": [f.secondary.numerator, f.secondary.denominator],
                         "settles_on": f.m.settles_on or f.secondary.settles_on,
                         "ad_cap": usd(f.ad_cap), "source_ids": list(f.m.source_ids),
                         "engine": {"fate": e.fate, "reason": e.reason} if e else None,
                         "placeholders": [p for p in (f"{k}.{x}" for x in
                                          ("spend", "outcomes", "primary", "rate", "num", "den", "alloc", "ad_cap", "settles_on"))
                                          if self.ctx.registry.values.get(p) is not None]})
        sc = self.snap.scopes[scope_id]
        return {"scope_id": scope_id, "label": sc.region or sc.country, "eligible": sc.eligible,
                "cap": usd(sc.max_spend_usd), "cap_placeholder": f"{scope_id}.cap", "pairs": rows}

    # ---- Performance Analysis -------------------------------------------------------
    def compare_breakdown(self, by: str) -> dict:
        return compare_breakdown(self.snap, by=by)

    def compute(self, op: str, operands: list) -> dict:
        r = compute(self.snap, self.ctx.plan.facts, op, list(operands))
        self.n_calc += 1
        key = f"calc.{self.n_calc}"
        disp = None if r.value is None else (f"{r.value:g}%" if op == "rate_pct" else f"{r.value:g}")
        self.ctx.registry.put(key, disp)
        return {"value": r.value, "status": r.status, "source_ids": list(r.source_ids),
                "placeholder": key if disp is not None else None}

    def get_comparison(self, comparison_id: str) -> dict:
        res = self.ctx.comparisons[comparison_id]
        return {"comparison_id": comparison_id,
                "arms": [{"arm_id": a.arm_id, "ad_ids": list(a.ad_ids), "delivery_ids": list(a.delivery_ids),
                          "pooled": a.pooled, "spend": usd(a.m.spend), "outcomes": a.m.outcomes,
                          "primary": a.m.primary.to_json(), "secondary": a.m.secondary.to_json(),
                          "placeholders": [f"{comparison_id}/{a.arm_id}.{x}" for x in
                                           ("spend", "outcomes", "primary", "rate", "num", "den")]}
                         for a in res.arms],
                "changed_in_records": list(res.creative_changes), "varied": list(res.varied),
                "held_fixed": list(res.held_fixed), "test_text_changed": list(res.changed_element_text),
                "test_text_held": list(res.held_fixed_text), "assignment": list(res.assignment_text),
                "isolates_one_element": res.element_credit_allowed, "isolated_element": res.isolated_element,
                "isolation_notes": list(res.reasons), "arms_meeting_limit": res.arms_meeting_limit,
                "pending_arms": res.pending_arms}

    # ---- Creative Intelligence ----------------------------------------------------
    def inspect_creative(self, ad_id: str) -> dict:
        ad = self.snap.ads[ad_id]
        segs = []
        dels = {d.delivery_id for d in self.snap.deliveries.values() if d.ad_id == ad_id}
        for s in self.snap.segments:
            if s.delivery_id in dels:
                self.snap.assert_visible(s)
                segs.append({"source_id": s.source_id, "delivery_id": s.delivery_id,
                             "window": window(s.segment_start_ms / 1000, s.segment_end_ms / 1000),
                             "window_placeholder": f"{s.source_id}.window",
                             "playbacks_at_start": s.playbacks_at_start, "playbacks_at_end": s.playbacks_at_end,
                             "cta_clicks": s.cta_clicks})
        return {"source_id": ad_id, "source": ad.ad_source, "brand": ad.brand, "copy": ad.ad_copy, "cta": ad.cta,
                "media": [{"path": p, "sha256": h[:16] if h else None}
                          for p, h in zip(ad.media_paths, ad_media_hashes(ad.media_paths))],
                "carousel": ad.is_carousel, "video_segments": segs,
                "media_cards": "not available until Phase 5: do not claim what an image or video shows"}

    def list_peer_ads(self) -> dict:
        from core.comparisons import reference_check
        out = []
        for d in sorted(self.snap.peer_deliveries(), key=lambda d: d.delivery_id):
            ad = self.snap.ads.get(d.ad_id)
            out.append({"delivery_id": d.delivery_id, "ad_id": d.ad_id, "brand": ad.brand if ad else None,
                        "copy": ad.ad_copy if ad else None, "cta": ad.cta if ad else None,
                        "comparability": reference_check(self.snap, d.delivery_id)})
        return {"peer_deliveries": out}

    def ask_creative(self, ad_id: str, question: str) -> dict:
        self.snap.ads[ad_id]
        return {"answer": None, "status": "unverified",
                "note": "media cards (OCR/ASR/vision) are a Phase 5 item; use copy and CTA only"}

    # ---- Experimentation -------------------------------------------------------------
    def cost_test(self) -> dict:
        if self.ctx.test is None:
            return {"available": False, "note": "the request gives no verified test prices"}
        return {**self.ctx.test, "placeholders": [k for k in self.ctx.registry.values if k.startswith("test.")]}

    def what_if(self, budget_change: str) -> dict:
        factor = {"minus_25pct": 0.75, "minus_10pct": 0.9, "plus_10pct": 1.1, "plus_25pct": 1.25}[budget_change]
        b = round(self.snap.request.budget_usd * factor, 2)
        p = solve(self.snap, verified=self.ctx.plan.verified, budget=b)
        return {"budget": usd(b), "allocations": p.allocations, "unallocated": usd(p.unallocated_usd),
                "note": "sensitivity only; today's plan is unchanged"}
