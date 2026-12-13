"""Deterministic verification of typed constraints against the request text and snapshot.

A constraint reaches the solver only if it is `applied`. Verdicts:

* `applied`   — grounded and in force at as_of;
* `redundant` — grounded, but identical to a rule the engine already enforces
                (kept for the rationale, no extra effect);
* `inactive`  — grounded but not in force: takes effect after as_of, or superseded
                by a later statement of the same rule (mentioned, never applied: A2);
* `rejected`  — not grounded: span not verbatim in the question, an ID outside the
                snapshot, or a number that appears in neither the span nor the evidence.

Grounding rules (all kinds):
1. `span`, if given, must occur verbatim in the request question (whitespace-normalised).
2. Every `evidence` ID must be a citable ID of the snapshot (`Snapshot.source_ids()`).
3. Every ad/scope/report ID a constraint names must exist in the snapshot.
4. Every number and phrase a constraint carries must appear in its span or in the
   text of one of its evidence records.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from typing import Iterable, Optional

from core import constraints as C
from core.facts import FactOptions
from core.snapshot import Snapshot
from core.stats import frac

_WS = re.compile(r"\s+")
_NUM = re.compile(r"(?<![\w.])\$?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?")
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


def norm(text: Optional[str]) -> str:
    return _WS.sub(" ", (text or "").translate(_QUOTES)).strip().lower()


_WORDS = {w: i for i, w in enumerate(["zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
                                        "nine", "ten", "eleven", "twelve"])}
_WORD_RE = re.compile(r"\b(" + "|".join(_WORDS) + r")\b", re.I)


def numbers_in(text: Optional[str]) -> set[Fraction]:
    """Numerals and small number words ("two are unresolved") in a text."""
    out = {Fraction(_WORDS[m.group(1).lower()]) for m in _WORD_RE.finditer(text or "")}
    for m in _NUM.finditer(text or ""):
        whole = m.group(1).replace(",", "")
        out.add(Fraction(f"{whole}.{m.group(2)}") if m.group(2) else Fraction(int(whole)))
    return out


@dataclass(frozen=True)
class Verdict:
    constraint: object
    status: str  # applied | redundant | inactive | rejected
    reason: str

    @property
    def kind(self) -> str:
        return self.constraint.kind


@dataclass
class Verified:
    verdicts: list[Verdict] = field(default_factory=list)
    incentive: Optional[float] = None  # request incentive_cost_usd, for value_terms

    def applied(self, kind: Optional[str] = None) -> list:
        return [v.constraint for v in self.verdicts
                if v.status == "applied" and (kind is None or v.kind == kind)]

    def by_status(self, status: str) -> list[Verdict]:
        return [v for v in self.verdicts if v.status == status]

    def fact_options(self) -> FactOptions:
        values: dict[str, Fraction] = {}
        for vt in self.applied("value_terms"):
            for ad, v in vt.values_usd.items():
                values[ad] = frac(v) - (frac(self.incentive or 0) if vt.subtract_request_incentive else 0)
        prefer = demote = None
        for sp in self.applied("source_precedence"):
            prefer, demote = sp.prefer, sp.over
        extra = tuple((q.metric, q.operator, q.limit_pct) for q in self.applied("quality_floor"))
        return FactOptions(value_per_outcome=values, prefer_definition=prefer,
                           demote_definition=demote, extra_rates=extra)


class _Ctx:
    def __init__(self, snap: Snapshot):
        self.snap = snap
        self.question = norm(snap.request.question)
        self.ids = snap.source_ids()
        self.as_of = date.fromisoformat(snap.as_of)
        self.client_ads = {a for a, ad in snap.ads.items() if ad.ad_source == "campaign"}
        self.records = {}
        for r in snap.all_visible_records():
            self.records.setdefault(r.source_id, r)
        for l in snap.limits_announced:
            self.records.setdefault(l.limit_id, l)

    def evidence_text(self, ids: Iterable[str], ad_id: Optional[str] = None) -> str:
        """Text of the evidence records. With `ad_id`, only records about that ad (or
        about no particular ad) count, so a value is tied to the ad it is stated for."""
        parts = []
        for sid in ids:
            if self.snap.brief and sid == self.snap.brief.source_id:
                parts.append(self.snap.brief.text)
                continue
            r = self.records.get(sid)
            if r is None:
                continue
            if ad_id is not None and getattr(r, "ad_id", ad_id) != ad_id:
                continue
            for attr in ("ad_id", "scope_id", "delivery_id"):
                v = getattr(r, attr, None)
                if v:
                    parts.append(v)
            for attr in ("reason", "measurement_definition", "changed_element", "held_fixed",
                         "effective_on"):  # a record's own effective date is stated by that record
                v = getattr(r, attr, None)
                if v:
                    parts.append(v)
            for attr in ("max_spend_usd", "count", "numerator", "denominator", "spend_usd"):
                v = getattr(r, attr, None)
                if v is not None:
                    parts.append(str(v))
        return " ".join(parts)

    def grounded_text(self, c, ad_id: Optional[str] = None) -> str:
        return norm((c.span or "") + " " + self.evidence_text(c.evidence, ad_id))

    def grounded_for_ad(self, c, ad_id: str) -> str:
        """Span sentences naming the ad, or evidence records about the ad."""
        span_part = c.span if (c.span and ad_id.lower() in norm(c.span)) else ""
        return norm(span_part + " " + self.evidence_text(c.evidence, ad_id))


def _num_ok(value, text: str) -> bool:
    return frac(value) in numbers_in(text)


def _date_in(d: Optional[date], text: str) -> bool:
    return d is None or d.isoformat() in text


def _common(c, x: _Ctx) -> Optional[str]:
    if c.span and norm(c.span) not in x.question:
        return "span is not verbatim in the request question"
    bad = [e for e in c.evidence if e not in x.ids]
    if bad:
        return f"evidence {bad} not citable in this snapshot"
    return None


def _check(c, x: _Ctx) -> tuple[str, str]:
    """(status, reason) for one constraint, ignoring interactions between constraints."""
    err = _common(c, x)
    if err:
        return "rejected", err
    g = x.grounded_text(c)
    snap, r = x.snap, x.snap.request

    if c.kind == "min_outcomes":
        if not _num_ok(c.n, g):
            return "rejected", f"threshold {c.n} not stated in span/evidence"
        return "applied", f"fund only pairs with at least {c.n} confirmed outcomes"

    if c.kind == "shared_cap":
        missing = [a for a in c.ad_ids if a not in x.client_ads]
        if missing:
            return "rejected", f"ads {missing} are not client ads of this campaign"
        if any(a.lower() not in g for a in c.ad_ids):
            return "rejected", "ad IDs not named in span/evidence"
        if not _num_ok(c.amount_usd, g):
            return "rejected", f"amount {c.amount_usd} not stated in span/evidence"
        if not _date_in(c.effective_on, g):
            return "rejected", "effective date not stated in span/evidence"
        if c.effective_on and c.effective_on > x.as_of:
            return "inactive", f"takes effect {c.effective_on}, after as_of {snap.as_of}"
        return "applied", f"shared cap ${c.amount_usd:g} over {', '.join(c.ad_ids)}"

    if c.kind == "whole_block":
        for b in c.blocks:
            if b.ad_id not in x.client_ads or b.scope_id not in snap.scopes:
                return "rejected", f"block {b.ad_id}/{b.scope_id} is not a client ad/scope of this case"
            if b.evidence:
                if b.evidence not in x.ids:
                    return "rejected", f"block evidence {b.evidence} not citable"
                rec = x.records.get(b.evidence)
                if getattr(rec, "max_spend_usd", None) is not None and frac(rec.max_spend_usd) != frac(b.price_usd):
                    return "rejected", f"block price {b.price_usd} differs from {b.evidence}"
                if getattr(rec, "scope_id", b.scope_id) != b.scope_id or getattr(rec, "ad_id", b.ad_id) != b.ad_id:
                    return "rejected", f"{b.evidence} is not about {b.ad_id}/{b.scope_id}"
                if rec in snap.limits_announced:
                    return "rejected", f"{b.evidence} is not in force at as_of"
            elif not _num_ok(b.price_usd, g):
                return "rejected", f"block price {b.price_usd} not stated"
        return "applied", f"{len(c.blocks)} indivisible block(s), " + ("at most one" if c.at_most_one else "any number")

    if c.kind == "conditional_test":
        if c.ad_id not in snap.ads or c.ad_id.lower() not in g:
            return "rejected", f"{c.ad_id} not in snapshot or not named in span"
        return "applied", "evaluated for the test recommendation; never moves today's money"

    if c.kind == "creative_requirement":
        bad = [a for a in c.ad_ids if a not in snap.ads] + [s for s in c.scope_ids if s not in snap.scopes]
        if bad:
            return "rejected", f"{bad} not in snapshot"
        for chk in c.checks:
            ga = g if not c.ad_ids else " ".join(x.grounded_text(c, a) for a in c.ad_ids)
            if norm(chk.value) not in ga:
                return "rejected", f"check value {chk.value!r} not stated in span/evidence"
        return "applied", f"{len(c.checks)} creative check(s)"

    if c.kind == "reference_evidence":
        if c.source_id not in x.ids:
            return "rejected", f"{c.source_id} is not visible at as_of"
        if c.source_id.lower() not in g:
            return "rejected", f"{c.source_id} not named in span/evidence"
        return "applied", f"{c.role}: {c.source_id}"

    if c.kind == "value_terms":
        for ad, v in c.values_usd.items():
            ga = x.grounded_for_ad(c, ad)
            if ad not in snap.ads or ad.lower() not in ga:
                return "rejected", f"{ad} not in snapshot or not named in span/evidence about it"
            if not _num_ok(v, ga):
                return "rejected", f"value {v} for {ad} not stated for that ad"
        if not _date_in(c.effective_on, g):
            return "rejected", "effective date not stated in span/evidence"
        if c.effective_on and c.effective_on > x.as_of:
            return "inactive", f"terms take effect {c.effective_on}, after as_of {snap.as_of}"
        if r.objective != "net_value":
            return "redundant", f"objective is {r.objective}; unit values do not rank"
        return "applied", "per-ad signed value per outcome"

    if c.kind == "quality_floor":
        metrics = {m for (did, m) in snap.secondaries if did in {d.delivery_id for d in snap.client_deliveries()}}
        if c.metric not in metrics:
            return "rejected", f"metric {c.metric} has no visible client report"
        if not _num_ok(c.limit_pct, g):
            return "rejected", f"floor {c.limit_pct} not stated"
        if (c.metric == r.secondary_metric and c.operator == r.secondary_operator
                and frac(c.limit_pct) == frac(r.secondary_limit_pct)):
            return "redundant", "same metric, operator and limit as the request guardrail"
        return "applied", f"{c.metric} {c.operator} {c.limit_pct:g}%"

    if c.kind == "source_precedence":
        if norm(c.prefer) not in g or (c.over and norm(c.over) not in g):
            return "rejected", "precedence phrases not stated in span/evidence"
        defs = [norm(o.measurement_definition) for o in snap.outcomes.values()] + \
               [norm(getattr(o, "measurement_definition", "")) for o in snap.superseded]
        if not any(norm(c.prefer) in d for d in defs):
            return "rejected", f"no visible report is marked {c.prefer!r}"
        return "applied", f"prefer reports marked {c.prefer!r}" + (f" over {c.over!r}" if c.over else "")

    if c.kind == "worst_case_rate":
        if c.ad_id not in x.client_ads or c.scope_id not in snap.scopes:
            return "rejected", f"{c.ad_id}/{c.scope_id} is not a client pair of this case"
        rows = [snap.secondaries.get((d.delivery_id, r.secondary_metric)) for d in snap.client_deliveries(c.scope_id)
                if d.ad_id == c.ad_id]
        rows = [x_ for x_ in rows if x_ is not None]
        if not rows:
            return "rejected", f"no visible {r.secondary_metric} report for {c.ad_id}/{c.scope_id}"
        if not any(x_.is_pending for x_ in rows):
            return "redundant", "the report has settled; the confirmed rate decides"
        if any(x_.denominator is not None and x_.denominator != c.denominator for x_ in rows if x_.is_pending):
            return "rejected", f"denominator {c.denominator} differs from the pending report"
        for v in (c.known_failures, c.unresolved, c.denominator, c.limit_pct):
            if not _num_ok(v, g):
                return "rejected", f"{v} not stated in span/evidence"
        return "applied", (f"worst case {c.known_failures}+{c.unresolved} of {c.denominator} "
                           f"vs {c.operator} {c.limit_pct:g}%")

    if c.kind == "projected_options":
        labels = {o.label for o in c.options}
        if any(a not in labels or b not in labels for a, b in c.overlaps):
            return "rejected", "overlap names an unknown option"
        for o in c.options:
            if norm(o.label) not in g:
                return "rejected", f"option {o.label!r} not named in span"
            for leg in o.legs:
                if leg.ad_id not in x.client_ads or leg.scope_id not in snap.scopes:
                    return "rejected", f"leg {leg.ad_id}/{leg.scope_id} is not a client pair"
                if leg.ad_id.lower() not in g:
                    return "rejected", f"{leg.ad_id} not named in span"
                region = snap.scopes[leg.scope_id].region
                if region and norm(region) not in g:
                    return "rejected", f"market {region!r} of {leg.scope_id} not named in span"
                for v in (leg.spend_usd, leg.outcomes, leg.secondary_numerator, leg.secondary_denominator):
                    if v is not None and not _num_ok(v, g):
                        return "rejected", f"{v} in option {o.label!r} not stated"
        if c.per_leg_limit_pct is not None and not _num_ok(c.per_leg_limit_pct, g):
            return "rejected", f"per-market limit {c.per_leg_limit_pct} not stated"
        return "applied", f"{len(c.options)} fixed option(s), each at most once"

    return "rejected", f"unknown kind {c.kind}"



def verify(constraints: Iterable, snap: Snapshot) -> Verified:
    x = _Ctx(snap)
    verdicts = [Verdict(c, *_check(c, x)) for c in constraints]

    # statements of the same shared cap: the latest one in force wins, earlier ones are superseded
    caps = [v for v in verdicts if v.kind == "shared_cap" and v.status == "applied"]
    by_set: dict[frozenset, list[Verdict]] = {}
    for v in caps:
        by_set.setdefault(frozenset(v.constraint.ad_ids), []).append(v)
    out = {id(v): v for v in verdicts}
    for group in by_set.values():
        group.sort(key=lambda v: v.constraint.effective_on or date.min)
        for v in group[:-1]:
            out[id(v)] = Verdict(v.constraint, "inactive",
                                 f"superseded by the statement effective {group[-1].constraint.effective_on}")
    # value terms: per ad, the latest statement in force wins
    vts = sorted([v for v in verdicts if v.kind == "value_terms" and v.status == "applied"],
                 key=lambda v: v.constraint.effective_on or date.min)
    for i, v in enumerate(vts):
        later = set().union(*[set(w.constraint.values_usd) for w in vts[i + 1:]]) if vts[i + 1:] else set()
        if set(v.constraint.values_usd) <= later:
            out[id(v)] = Verdict(v.constraint, "inactive", "superseded by later value terms for the same ads")
    return Verified([out[id(v)] for v in verdicts], incentive=snap.request.incentive_cost_usd)
