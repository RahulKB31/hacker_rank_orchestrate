"""A/B comparison analysis: arm pooling, and an isolation verdict that cross-checks records.

Two independent readings of "what changed" are compared:

1. **Records**: the arms' actual ad fields. Copy (an added opening line is told apart
   from a rewritten copy), CTA label, and media identity by sha256 of every file,
   frame by frame for carousels. Plus scope fields (market, audience, ...),
   delivery dates and spend per arm.
2. **Test text**: the `changed_element` sentences that state a change, and the
   `held_fixed` list, mapped to the same element vocabulary.

Verdict:
* `isolated`: exactly one creative element differs in the records, nothing else
  differs (scope, dates, spend), and the text agrees (it names that element or
  no element, and does not claim it was held fixed). Only then may a plan credit
  the element (`element_credit_allowed`).
* `not_isolated`: anything else. `reasons` lists every disagreement or confound,
  for example "text reports a CTA change the ad records do not show".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from core.constraint_verifier import norm
from core.facts import FactOptions, Measurement, measure
from core.snapshot import Snapshot
from data_pipeline.media import ad_media_hashes

SCOPE_DIMS = {"country": "country", "region": "market", "audience": "audience", "platform": "platform",
              "channel": "placement", "device": "device", "os": "OS", "language": "language",
              "age_band": "age band"}

CHANGE_SENTENCE = re.compile(r"chang|differ|replac|swap|instead|versus|\bvs\.?\b|written in different", re.I)
CLAIM_PATTERNS = [  # order matters: media words before copy words ("video to text only" is media)
    ("destination", re.compile(r"destination|landing page|edition|\bPDF\b", re.I)),
    ("media", re.compile(r"attachment|image|video|render|still|photo|thumbnail|footage|clip|\bcut\b|frame|"
                         r"visual|artwork|media|product shot|composition", re.I)),
    ("CTA", re.compile(r"\bCTA\b|button|call to action", re.I)),
    ("copy", re.compile(r"caption|copy|headline|opening line|wording|language|message|text\b", re.I)),
]
HELD_PATTERNS = [
    ("media", re.compile(r"media asset|same media|\bmedia\b|attachment|image|video", re.I)),
    ("body_copy", re.compile(r"original body copy|body copy", re.I)),
    ("copy", re.compile(r"(?<!body )\bcopy\b|caption", re.I)),
    ("CTA", re.compile(r"\bCTA\b", re.I)),
    ("spend", re.compile(r"spend", re.I)),
    ("audience", re.compile(r"audience", re.I)),
    ("dates", re.compile(r"delivery dates", re.I)),
]


@dataclass(frozen=True)
class ArmResult:
    arm_id: str
    delivery_ids: tuple[str, ...]
    ad_ids: tuple[str, ...]
    scope_ids: tuple[str, ...]
    m: Measurement
    pooled: bool

    def to_json(self) -> dict:
        return {"arm_id": self.arm_id, "delivery_ids": list(self.delivery_ids), "ad_ids": list(self.ad_ids),
                "pooled": self.pooled, "spend_usd": self.m.spend_usd, "qualifying_outcomes": self.m.outcomes,
                "primary": self.m.primary.to_json(), "secondary": self.m.secondary.to_json()}


@dataclass(frozen=True)
class ComparisonResult:
    comparison_id: str
    arms: tuple[ArmResult, ...]
    varied: tuple[str, ...]               # from records
    held_fixed: tuple[str, ...]           # from records
    creative_changes: tuple[str, ...]     # subset of varied: copy / opening line / CTA / media
    text_claims_changed: tuple[str, ...]  # from changed_element sentences
    text_claims_held: tuple[str, ...]     # from held_fixed text
    isolation: str                        # isolated | not_isolated
    isolated_element: Optional[str]
    reasons: tuple[str, ...]
    changed_element_text: tuple[str, ...]
    held_fixed_text: tuple[str, ...]
    assignment_text: tuple[str, ...]
    source_ids: tuple[str, ...]

    @property
    def element_credit_allowed(self) -> bool:
        return self.isolation == "isolated"

    @property
    def pending_arms(self) -> list[str]:
        return [a.arm_id for a in self.arms if "pending" in (a.m.primary.status, a.m.secondary.status)]

    @property
    def arms_meeting_limit(self) -> list[str]:
        return [a.arm_id for a in self.arms if a.m.secondary.meets_limit]


BUNDLED = re.compile(r"\bboth\b[^.]*\band\b|\bas well as\b|\balong with\b", re.I)


def bundled_changes(changed_texts) -> list[str]:
    """Change sentences that say several attributes changed together inside one element."""
    out = []
    for t in changed_texts:
        for sent in re.split(r"(?<=[.”])\s+", t):
            if CHANGE_SENTENCE.search(sent) and BUNDLED.search(re.sub(r"“[^”]*”", "", sent)):
                out.append(sent.strip())
    return list(dict.fromkeys(out))


def text_claims(changed_texts, held_texts) -> tuple[set[str], set[str], bool]:
    """(claimed changed elements, claimed held-fixed elements, change stated without an element)."""
    changed, unspecified = set(), False
    for t in changed_texts:
        for sent in re.split(r"(?<=[.”])\s+", t):
            if not CHANGE_SENTENCE.search(sent):
                continue
            hits = {name for name, pat in CLAIM_PATTERNS if pat.search(re.sub(r"“[^”]*”", "", sent))}
            if "media" in hits and "copy" in hits and re.search(r"text only", sent, re.I):
                hits.discard("copy")  # "video to text only" is an attachment change
            if hits:
                changed |= hits
            else:
                unspecified = True
    held = set()
    for t in held_texts:
        for name, pat in HELD_PATTERNS:
            if pat.search(t):
                held.add(name)
    return changed, held, unspecified


def _copy_change(copies: list[str]) -> Optional[str]:
    """None if equal; 'opening line' when one copy is the other plus added text; else 'copy'."""
    ns = [norm(c) for c in copies]
    if len(set(ns)) <= 1:
        return None
    base = min(ns, key=len)
    return "opening line" if all(base in c for c in ns) else "copy"


def analyze(snap: Snapshot, comparison_id: str, opts: FactOptions = FactOptions()) -> ComparisonResult:
    rows = snap.comparisons().get(comparison_id)
    if not rows:
        raise KeyError(f"{comparison_id} is not visible in {snap.case_id} at {snap.as_of}")
    for a in rows:
        snap.assert_visible(a)
    by_arm: dict[str, list] = {}
    for a in rows:
        by_arm.setdefault(a.arm_id, []).append(a)
    arms = []
    for arm_id in sorted(by_arm):
        ds = [snap.deliveries[a.delivery_id] for a in by_arm[arm_id]]
        ads = tuple(sorted({d.ad_id for d in ds}))
        arms.append(ArmResult(arm_id, tuple(sorted(d.delivery_id for d in ds)), ads,
                              tuple(sorted({d.scope_id for d in ds})),
                              measure(snap, ds, opts, ads[0] if len(ads) == 1 else None), len(ds) > 1))

    reasons: list[str] = []
    if any(len(a.ad_ids) > 1 for a in arms):
        reasons.append("an arm mixes several ads")

    def arm_ad(arm):
        return snap.ads[arm.ad_ids[0]]

    def scope_of(sid):
        return snap.scopes.get(sid) or snap.peer_scopes.get(sid)

    varied, fixed, creative = [], [], []
    copy_kind = _copy_change([arm_ad(a).ad_copy or "" for a in arms])
    if copy_kind:
        varied.append(copy_kind)
        creative.append(copy_kind)
    else:
        fixed.append("copy")
    if len({norm(arm_ad(a).cta) for a in arms}) > 1:
        varied.append("CTA")
        creative.append("CTA")
    else:
        fixed.append("CTA")
    media = [ad_media_hashes(arm_ad(a).media_paths) for a in arms]
    if any(None in m for m in media):
        reasons.append("a media file is missing, so media identity cannot be checked")
    if len(set(media)) > 1:
        varied.append("media asset")
        creative.append("media asset")
    else:
        fixed.append("media asset")
    for attr, label in SCOPE_DIMS.items():
        vals = [frozenset(getattr(scope_of(s), attr) for s in a.scope_ids) for a in arms]
        if len(set(vals)) > 1:
            varied.append(label)
            reasons.append(f"{label} differs between arms")
        elif any(v != frozenset({None}) for v in vals):
            fixed.append(label)
    dates = [frozenset(snap.deliveries[d].delivery_date for d in a.delivery_ids) for a in arms]
    (varied if len(set(dates)) > 1 else fixed).append("delivery dates")
    if len(set(dates)) > 1:
        reasons.append("delivery dates differ between arms")
    if len({a.m.spend for a in arms}) > 1:
        varied.append("spend per arm")
        reasons.append("spend per arm was not held fixed")
    else:
        fixed.append("spend per arm")

    changed_txt = tuple(dict.fromkeys(a.changed_element for a in rows))
    held_txt = tuple(dict.fromkeys(a.held_fixed for a in rows))
    claimed, held, _unspecified = text_claims(changed_txt, held_txt)

    record_elems = {"opening line": "copy", "copy": "copy", "CTA": "CTA", "media asset": "media"}
    rec = {record_elems[c] for c in creative}
    if len(creative) > 1:
        reasons.append("records show several creative changes: " + ", ".join(creative))
    if not creative:
        reasons.append("the ad records show no creative difference")
    for sent in bundled_changes(changed_txt):
        reasons.append(f"the test text says several attributes changed together: {sent!r}")
    for c in sorted(claimed - rec):
        reasons.append(f"text reports a {c} change the ad records do not show")
    if claimed:
        for c in sorted(rec - claimed):
            reasons.append(f"records show a {c} change the test text does not report")
    for c in creative:
        e = record_elems[c]
        if e == "copy":
            if c == "copy" and ("copy" in held or "body_copy" in held):
                reasons.append("copy differs but the test says copy was held fixed")
            if c == "opening line" and "copy" in held:
                reasons.append("an opening line was added but the test says copy was held fixed")
        elif e in held:
            reasons.append(f"{c} differs but the test says it was held fixed")

    reasons = list(dict.fromkeys(reasons))
    isolated = len(creative) == 1 and not reasons
    sids = [comparison_id] + [s for a in arms for s in a.m.source_ids]
    return ComparisonResult(
        comparison_id, tuple(arms), tuple(varied), tuple(fixed), tuple(creative),
        tuple(sorted(claimed)), tuple(sorted(held)),
        "isolated" if isolated else "not_isolated", creative[0] if isolated else None, tuple(reasons),
        changed_txt, held_txt, tuple(dict.fromkeys(a.assignment_method for a in rows)),
        tuple(dict.fromkeys(sids)),
    )


def reference_check(snap: Snapshot, source_id: str, opts: FactOptions = FactOptions()) -> dict:
    """Comparability of a named reference/benchmark (delivery or report) with the client's
    eligible pairs: same goal (success event reported), audience, and measurement window."""
    did = source_id
    if source_id not in snap.deliveries:
        rec = next((r for r in snap.all_visible_records() if r.source_id == source_id), None)
        did = getattr(rec, "delivery_id", None)
    if did not in snap.deliveries:
        return {"source_id": source_id, "comparable": False, "reasons": ["not a visible delivery or report"]}
    d = snap.deliveries[did]
    r = snap.request
    sc = snap.scopes.get(d.scope_id) or snap.peer_scopes.get(d.scope_id)
    m = measure(snap, [d], opts, d.ad_id)
    client = [s for s in snap.scopes.values() if s.eligible]
    reasons, ok = [], True
    if (did, r.success_event) not in snap.outcomes:
        ok = False
        reasons.append(f"goal differs: no {r.success_event} report")
    if client and sc.audience not in {s.audience for s in client}:
        ok = False
        reasons.append("audience differs from the client's eligible scopes")
    client_windows = {x.window_days for (dd, met), x in snap.secondaries.items()
                      if met == r.secondary_metric and snap.deliveries[dd].scope_id in snap.scopes}
    if m.secondary.window_days is None:
        ok = False
        reasons.append(f"no {r.secondary_metric} report")
    elif client_windows and m.secondary.window_days not in client_windows:
        ok = False
        reasons.append(f"window {m.secondary.window_days}d vs client {sorted(client_windows)}d")
    return {"source_id": source_id, "delivery_id": did, "side": "peer" if d.scope_id in snap.peer_scopes else "client",
            "comparable": ok, "reasons": reasons or ["same goal, audience and window"],
            "measurement": m}
