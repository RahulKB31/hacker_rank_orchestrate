"""Hand-written constraint fixtures: a regex stand-in for the Phase 4 LLM extractor.

TEST/ANALYSIS SCAFFOLDING ONLY. The agent never imports this module. It knows the
phrasing of the dataset's request templates (which the production code must not),
so it can produce the constraints a correct extractor would produce. That lets
Phase 3 test the verifier and solver on real requests before any LLM exists.

Every constraint it emits carries a verbatim span copied from the question, or an
evidence ID of a record in the snapshot. The verifier, not this module, decides
whether the constraint is grounded.
"""
from __future__ import annotations

import re
from datetime import date

from core import constraints as C
from core.snapshot import Snapshot

D = r"(\d{4}-\d{2}-\d{2})"
MONEY = r"\$(\d+(?:\.\d+)?)"


def _sentence(text: str, pattern: str):
    """The full sentence containing a regex match, plus the match."""
    m = re.search(pattern, text)
    if not m:
        return None, None
    start = text.rfind(". ", 0, m.start())
    start = 0 if start < 0 else start + 2
    end = text.find(". ", m.end() - 1)
    end = len(text) if end < 0 else end + 1
    return text[start:end].strip(), m


def min_outcomes(snap: Snapshot) -> list:
    span, m = _sentence(snap.request.question, r"Require at least (\d+) confirmed outcomes")
    return [C.MinOutcomes(n=int(m.group(1)), span=span)] if m else []


def shared_caps(snap: Snapshot) -> list:
    q = snap.request.question
    cov = re.search(r"The shared cap covers (ad_\d+) and (ad_\d+) together\.", q)
    if not cov:
        return []
    out = []
    for m in re.finditer(rf"The shared cap published and effective on {D} (?:was|is) {MONEY}\.", q):
        out.append(C.SharedCap(ad_ids=(cov.group(1), cov.group(2)), amount_usd=float(m.group(2)),
                               effective_on=date.fromisoformat(m.group(1)), span=q[cov.start():m.end()]))
    return out


BLOCK_TEXT = r"(Book at most one complete block|full-budget alternatives|Use at most one)"
BLOCK_REASON = re.compile(r"(indivisible booking|for this full \$\d+(?:\.\d+)? booking)")


def whole_block(snap: Snapshot) -> list:
    span, m = _sentence(snap.request.question, BLOCK_TEXT)
    if not m:
        return []
    blocks = tuple(C.Block(ad_id=l.ad_id, scope_id=l.scope_id, price_usd=l.max_spend_usd, evidence=l.limit_id)
                   for l in sorted(snap.limits.values(), key=lambda l: l.limit_id)
                   if BLOCK_REASON.search(l.reason) and l.max_spend_usd)
    if not blocks:
        return []
    positive = "positive net value" in snap.request.question
    return [C.WholeBlock(blocks=blocks, at_most_one=True, require_positive_net_value=positive, span=span,
                         evidence=tuple(b.evidence for b in blocks))]


def conditional_test(snap: Snapshot) -> list:
    span, m = _sentence(snap.request.question,
                        r"Recommend a follow-up creative test for (ad_\d+) only if the current cohort has a settled count of zero")
    return [C.ConditionalTest(ad_id=m.group(1), span=span)] if m else []


VISUAL = re.compile(r"\b(artwork|image|still|render|footage|shot|visible|visibly|show|shows|photo|frame|"
                    r"opening|clip|cover|scene|display|played|crop|pack shot|thumbnail|on-screen)\b", re.I)
RULE = re.compile(r"\b(must|only|cannot|excluded|requires|required|keep|retain|approved)\b", re.I)


def creative_requirements(snap: Snapshot) -> list:
    out = []
    q = snap.request.question
    span, m = _sentence(q, r"Placement approval requires the shipped creative to use ([^.]+)")
    if m:
        out.append(C.CreativeRequirement(span=span, checks=(C.CreativeCheck(kind="media_shows", value=m.group(1)),)))
    ctas = {a.cta for a in snap.ads.values() if a.cta}
    for l in sorted(snap.limits.values(), key=lambda l: l.limit_id):
        checks = []
        for sent in re.split(r"(?<=\.)\s+", l.reason):
            if not RULE.search(sent):
                continue
            named_cta = [c for c in ctas if c.lower() in sent.lower()]
            quoted = re.findall(r"“([^”]+)”", sent)
            if named_cta and re.search(r"\b(action|button|CTA)\b", sent, re.I):
                checks.append(C.CreativeCheck(kind="cta_equals", value=max(named_cta, key=len)))
            elif quoted and re.search(r"\b(caption|copy|line|wording|headline)\b", sent, re.I):
                checks += [C.CreativeCheck(kind="copy_contains", value=x) for x in quoted]
            elif VISUAL.search(sent):
                checks.append(C.CreativeCheck(kind="media_shows", value=sent.rstrip(".")))
        if checks:
            out.append(C.CreativeRequirement(ad_ids=(l.ad_id,), scope_ids=(l.scope_id,), checks=tuple(checks),
                                             evidence=(l.limit_id,)))
    return out


def reference_evidence(snap: Snapshot) -> list:
    span, m = _sentence(snap.request.question, r"Use (delivery_\d+) as the reference extract")
    return [C.ReferenceEvidence(source_id=m.group(1), role="reference", span=span)] if m else []


def value_terms(snap: Snapshot) -> list:
    q = snap.request.question
    out = []
    span, m = _sentence(q, rf"signed contribution terms published and effective on {D} are {MONEY} per qualifying unit "
                           rf"for (ad_\d+) and {MONEY} for (ad_\d+)")
    if m:
        out.append(C.ValueTerms(values_usd={m.group(3): float(m.group(2)), m.group(5): float(m.group(4))},
                                effective_on=date.fromisoformat(m.group(1)), span=span))
    signed = [l for l in sorted(snap.limits.values(), key=lambda l: l.limit_id)
              if re.search(r"Contribution is \$(\d+(?:\.\d+)?) per qualifying", l.reason)]
    if signed:
        vals = {l.ad_id: float(re.search(r"Contribution is \$(\d+(?:\.\d+)?)", l.reason).group(1)) for l in signed}
        sub = "subtract the per-order incentive in this request" in q
        sp, _ = _sentence(q, r"subtract the per-order incentive in this request")
        out.append(C.ValueTerms(values_usd=vals, subtract_request_incentive=sub, span=sp,
                                evidence=tuple(l.limit_id for l in signed)))
    return out


def quality_floor(snap: Snapshot) -> list:
    span, m = _sentence(snap.request.question, r"The audited rate must be at least (\d+)%")
    r = snap.request
    if not m or r.secondary_operator != ">=":
        return []
    return [C.QualityFloor(metric=r.secondary_metric, operator=">=", limit_pct=float(m.group(1)), span=span)]


def source_precedence(snap: Snapshot) -> list:
    q = snap.request.question
    m = re.search(r"For each delivery, the latest signed seven-day reconciliation available at the cutoff replaces "
                  r"earlier signed snapshots\. A dashboard export marked operational can help explain demand\.", q)
    if not m:
        return []
    return [C.SourcePrecedence(prefer="signed seven-day reconciliation", over="dashboard export", span=m.group(0))]


WORD = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def worst_case_rate(snap: Snapshot) -> list:
    q = snap.request.question
    m = re.search(r"It covers a fixed (\d+)-\w+ cohort: (\d+) have been adjudicated and (\w+) are unresolved\.", q)
    k = re.search(r"records (\d+) \w+ among the \d+ adjudicated", q)
    lim = re.search(r"worst-case rate to be at or below the (\d+(?:\.\d+)?)% limit", q)
    if not (m and k and lim):
        return []
    den = int(m.group(1))
    unresolved = WORD.get(m.group(3).lower()) or int(m.group(3))
    r = snap.request
    pending = [(d.ad_id, d.scope_id) for d in snap.client_deliveries()
               if (x := snap.secondaries.get((d.delivery_id, r.secondary_metric))) is not None
               and x.is_pending and x.denominator == den]
    if len(pending) != 1:
        return []
    start = q.index("It covers a fixed")
    span = q[start:lim.end() + q[lim.end():].index(".") + 1]
    return [C.WorstCaseRate(ad_id=pending[0][0], scope_id=pending[0][1], known_failures=int(k.group(1)),
                            unresolved=unresolved, denominator=den, limit_pct=float(lim.group(1)), span=span)]


def projected_options(snap: Snapshot) -> list:
    q = snap.request.question
    if "cannot be prorated" not in q:
        return []
    region_scope = {s.region: sid for sid, s in snap.scopes.items() if s.eligible}

    def scope_of(text):
        return next((sid for reg, sid in region_scope.items() if reg and reg in text), None)

    opts = []
    single = re.finditer(r"([A-Z][\w ]+?): spend \$(\d+) on (ad_\d+) in (\w[\w ]*?) for (\d+) qualifying \w+ from "
                         r"(\d+) installs with (\d+) expected uninstalls?\.", q)
    for m in single:
        opts.append(C.Option(label=m.group(1).strip(), legs=(C.Leg(
            ad_id=m.group(3), scope_id=scope_of(m.group(4)), spend_usd=float(m.group(2)), outcomes=int(m.group(5)),
            secondary_numerator=int(m.group(7)), secondary_denominator=int(m.group(6))),)))
    b = re.search(r"([A-Z][\w-]+ bundle): spend \$(\d+) on (\w+) (ad_\d+) for (\d+) qualifying \w+ and \$(\d+) on "
                  r"(\w+) (ad_\d+) for (\d+)\. The bundle projects (\d+) uninstalls? from (\d+) \w+ installs and "
                  r"(\d+) from (\d+) \w+ installs\.", q)
    overlaps = ()
    if b:
        opts.append(C.Option(label=b.group(1), legs=(
            C.Leg(ad_id=b.group(4), scope_id=scope_of(b.group(3)), spend_usd=float(b.group(2)), outcomes=int(b.group(5)),
                  secondary_numerator=int(b.group(10)), secondary_denominator=int(b.group(11))),
            C.Leg(ad_id=b.group(8), scope_id=scope_of(b.group(7)), spend_usd=float(b.group(6)), outcomes=int(b.group(9)),
                  secondary_numerator=int(b.group(12)), secondary_denominator=int(b.group(13))))))
        if "overlaps both standalone buys" in q:
            overlaps = tuple((b.group(1), o.label) for o in opts[:-1])
    if not opts or any(leg.scope_id is None for o in opts for leg in o.legs):
        return []
    per_leg = re.search(r"There is also a (\d+)% \w+ cap in every funded market\.", q)
    start = q.index("The signed media plan offers")
    end = (per_leg.end() if per_leg else q.index("cannot be prorated.") + len("cannot be prorated."))
    return [C.ProjectedOptions(options=tuple(opts), overlaps=overlaps, span=q[start:end],
                               per_leg_limit_pct=float(per_leg.group(1)) if per_leg else None)]


EXTRACTORS = {
    "min_outcomes": min_outcomes, "shared_cap": shared_caps, "whole_block": whole_block,
    "conditional_test": conditional_test, "creative_requirement": creative_requirements,
    "reference_evidence": reference_evidence, "value_terms": value_terms,
    "quality_floor": quality_floor, "source_precedence": source_precedence,
    "worst_case_rate": worst_case_rate, "projected_options": projected_options,
}


def extract(snap: Snapshot, kinds=None) -> list:
    out = []
    for k, fn in EXTRACTORS.items():
        if kinds is None or k in kinds:
            out += fn(snap)
    return out
