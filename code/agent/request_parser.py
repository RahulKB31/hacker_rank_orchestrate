"""Request extraction (small LLM): sentence coverage tags, typed constraints, test prices.

Pipeline:
1. Code splits the question into numbered sentences (deterministic).
2. Two passes (default; EXTRACTION_MODE=single keeps the one-call version). Pass A tags every
   sentence and every ad-limit reason with rule kinds; pass B runs one focused call per tagged
   kind (catalog entry, kind rules, invented filled example). Either way the model emits
   constraint candidates as
   {kind, span, evidence, params_json} plus test prices. It sees the request, the
   case's records as IDs and labels (scopes, ads, limits with their reason text, pair
   report status), and a catalog of the 11 constraint kinds generated from the
   pydantic models. It never sees gold, fixtures or other cases.
3. Code checks every span is verbatim, validates params against the kind's model,
   and hands the result to core/constraint_verifier.py. Only `applied` constraints
   reach the solver. Rejections are kept with their reason (trace + evaluator).

Prompts contain general instructions only: no case IDs, no dataset template text.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Optional, Union

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from agent.assemble import PricedTest
from core import constraints as C
from core.constraint_verifier import Verified, numbers_in, verify
from core.snapshot import Snapshot

TAGS = ("objective", "budget", "guardrail", "eligibility", "constraint", "creative", "comparison",
        "test", "deadline", "evidence", "question", "context")

_ADAPTER = TypeAdapter(C.Constraint)

KIND_GUIDE = {
    "min_outcomes": "The request requires a minimum number of confirmed qualifying outcomes before a placement can be funded.",
    "shared_cap": "One spending cap applies jointly to several ads (their combined allocation may not exceed it). Use the cap in force at the cutoff; cite the limit record(s) that state it as evidence when the text comes from a limit reason.",
    "whole_block": "Spend can only be booked as whole fixed-price blocks (no partial amounts). List each bookable block (ad, scope, price) with the limit record that states its price. at_most_one when only one block may be booked; require_positive_net_value when the request asks for positive projected net value.",
    "conditional_test": "A test or follow-up is conditional on an ad's result settling at zero; it never moves today's money.",
    "creative_requirement": "Only ads whose shipped creative meets a stated rule may be funded (copy must contain/exclude a phrase, CTA must equal a label, media must show/exclude something). The rule is often written in an ad limit's reason text (e.g. a placement sign-off saying what may or may not be shown); then cite that limit record in evidence and list the ads/scopes it governs. Use the exact phrase as value.",
    "reference_evidence": "The request names a delivery or report as the benchmark or reference to compare against.",
    "value_terms": "The request (or a signed record) gives a per-outcome value for specific ads, to use for net value. subtract_request_incentive when the request says the incentive is paid out of that value.",
    "quality_floor": "A second guardrail on another metric (an audited/quality rate that must be at or above/below a percentage). metric is the secondary metric name as it appears in the pair reports.",
    "source_precedence": "The request says which report source or measurement definition counts (prefer) over another (over). Use short phrases that appear in the reports' measurement definitions.",
    "worst_case_rate": "A pending rate is described with a fixed cohort: some items adjudicated with K failures and U unresolved out of N. The pair may count as passing only if (K+U)/N meets the limit. Name the ad and scope whose pending report has denominator N.",
    "projected_options": "The request offers fixed booking options with projected spend, outcomes and guardrail counts that cannot be prorated. Copy each option's legs exactly; list overlapping options; per_leg_limit_pct when a percentage cap applies in every funded market.",
}


def split_sentences(text: str) -> list[str]:
    """Deterministic sentence split that keeps quotes and decimals intact."""
    parts = re.split(r"(?:(?<=[.!?])|(?<=[.!?][\"”’)]))\s+(?=[A-Z“\"(])", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _resolve(sch: dict, defs: dict) -> dict:
    if "$ref" in sch:
        return defs[sch["$ref"].split("/")[-1]]
    return sch


def _type_text(sch: dict, defs: dict) -> str:
    """Readable type for a field, e.g. 'list of string (at least 2)', 'date YYYY-MM-DD or null'."""
    sch = _resolve(sch, defs)
    if "anyOf" in sch:
        return " or ".join(_type_text(x, defs) for x in sch["anyOf"])
    if "const" in sch:
        return f"always {json.dumps(sch['const'])}"
    if "enum" in sch:
        return "one of " + ", ".join(json.dumps(v) for v in sch["enum"])
    t = sch.get("type")
    if t == "array":
        extra = f" (at least {sch['minItems']})" if sch.get("minItems") else ""
        return f"list of {_type_text(sch.get('items', {}), defs)}{extra}"
    if t == "object" and "properties" in sch:
        inner = ", ".join(f"{k}: {_type_text(v, defs)}" for k, v in sch["properties"].items())
        return "{" + inner + "}"
    if t == "object":
        return "object mapping ad_id -> " + _type_text(sch.get("additionalProperties", {}), defs)
    if t == "string" and sch.get("format") == "date":
        return "date YYYY-MM-DD"
    bounds = [f">= {sch['minimum']}" if "minimum" in sch else "", f"> {sch['exclusiveMinimum']}" if "exclusiveMinimum" in sch else ""]
    return t + (" " + " ".join(b for b in bounds if b) if any(bounds) else "") if t else "value"


def _example(name: str, sch: dict, defs: dict):
    """A filled example value with generic placeholders (no dataset content)."""
    sch = _resolve(sch, defs)
    if "anyOf" in sch:
        non_null = [x for x in sch["anyOf"] if x.get("type") != "null"]
        return _example(name, non_null[0], defs) if non_null else None
    if "const" in sch:
        return sch["const"]
    if "enum" in sch:
        return sch["enum"][0]
    t = sch.get("type")
    if t == "array":
        n = max(1, sch.get("minItems", 1))
        return [_example(name.rstrip("s"), sch.get("items", {}), defs) for _ in range(n)]
    if t == "object" and "properties" in sch:
        return {k: _example(k, v, defs) for k, v in sch["properties"].items() if k in sch.get("required", sch["properties"])}
    if t == "object":
        return {"<ad_id>": _example("value", sch.get("additionalProperties", {}), defs)}
    if t == "boolean":
        return bool(sch.get("default", True))
    if t == "integer":
        return max(1, int(sch.get("minimum", 1)))
    if t == "number":
        return 1.0
    if t == "string" and sch.get("format") == "date":
        return "YYYY-MM-DD"
    key = name.lower()
    for word in ("ad", "scope", "delivery", "limit", "metric"):
        if key.startswith(word):
            return f"<{word}_id>" if word != "metric" else "<metric name>"
    return f"<{name}>"


KIND_CLASSES = (C.MinOutcomes, C.SharedCap, C.WholeBlock, C.ConditionalTest, C.CreativeRequirement,
                C.ReferenceEvidence, C.ValueTerms, C.QualityFloor, C.SourcePrecedence, C.WorstCaseRate,
                C.ProjectedOptions)


def kind_entry(cls) -> str:
    """One kind: when to use it, each param as a readable type, and a filled params_json example
    built from the pydantic model with generic placeholders (models copy a raw JSON Schema
    into params_json if they are shown one)."""
    schema = cls.model_json_schema()
    defs = schema.get("$defs", {})
    kind = schema["properties"]["kind"]["default"]
    props = {k: v for k, v in schema["properties"].items() if k not in ("kind", "span", "evidence", "note")}
    req = set(schema.get("required", []))
    fields = "\n".join(f"  - {k}{'' if k in req else ' (optional)'}: {_type_text(v, defs)}"
                       + (f" ({v['description']})" if v.get("description") else "") for k, v in props.items())
    example = {k: _example(k, v, defs) for k, v in props.items()}
    return (f"### {kind}\n{KIND_GUIDE[kind]}\nparams:\n{fields}\n"
            f"example params_json (replace every <...> and number with the real values): "
            f"{json.dumps(json.dumps(example, ensure_ascii=False))}")


def kind_catalog() -> str:
    return "\n\n".join(kind_entry(cls) for cls in KIND_CLASSES)


SYSTEM = """You read one marketing budget request and turn its rules into typed, checkable records.
Code verifies everything you return against the request text and the case records; anything
that does not match exactly is discarded, so copy text and IDs exactly.

Return JSON only, matching the schema.

1. sentences: tag EVERY numbered sentence with one or more tags from:
   {tags}.
   "constraint" means the sentence states a rule that should limit, block, rank or price the
   spend beyond the standard objective, budget, eligibility and secondary limit (which the
   structured request fields already carry).
2. constraints: one entry per rule, using exactly one kind from the catalog below.
   Rules can be stated in the request OR in a case record (for example an ad limit's reason
   text). Read the record lines too, and emit a constraint for a rule found there.
   - span: copy the shortest contiguous text from the request that states the whole rule,
     character for character (it must be a substring of the request). If the rule is stated
     only in a record, use the request sentence that refers to it, or "" if none does.
   - evidence: IDs of case records that state the rule or its numbers (for example a limit
     record whose reason text gives the rule, amount or price). Use [] if none.
   - params_json: a JSON object string with the kind's params, holding VALUES (never a schema:
     no "type", "title", "minimum" or "items" keys). Follow the kind's example. Map places
     and ads in the text to scope_id and ad_id using the case records. Numbers must be the
     ones the text or the cited records state.
   Do not emit a constraint for the standard objective, budget, scope eligibility, scope caps,
   ad limits already in force, or the request's own secondary limit; the engine applies those.
   Emit nothing for a kind if the request does not state such a rule. When a rule is only
   described for a future date after the cutoff, still emit it with its effective date if the
   kind has one.
3. test_prices: if the request gives a price for running a test (per arm or in total), any
   one-time fees, a date the result must be ready, a start date, and run/reporting days,
   return them with a verbatim span. Otherwise [].

## Constraint kinds
{catalog}
"""

OUTPUT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["sentences", "constraints", "test_prices"],
    "properties": {
        "sentences": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["n", "tags"],
            "properties": {"n": {"type": "integer"}, "tags": {"type": "array", "items": {"type": "string", "enum": list(TAGS)}}}}},
        "constraints": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["kind", "span", "evidence", "params_json"],
            "properties": {"kind": {"type": "string", "enum": list(C.KINDS)}, "span": {"type": "string"},
                           "evidence": {"type": "array", "items": {"type": "string"}},
                           "params_json": {"type": "string"}}}},
        "test_prices": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["span", "price_per_arm_usd", "arms", "fees_usd", "result_by", "start_on", "run_days", "settle_days"],
            "properties": {"span": {"type": "string"}, "price_per_arm_usd": {"type": ["number", "null"]},
                           "arms": {"type": "integer"}, "fees_usd": {"type": "number"},
                           "result_by": {"type": ["string", "null"]}, "start_on": {"type": ["string", "null"]},
                           "run_days": {"type": "integer"}, "settle_days": {"type": "integer"}}}},
    },
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Sentence(_Strict):
    n: int
    tags: list[str]


class _Candidate(_Strict):
    kind: str
    span: str
    evidence: list[str]
    params_json: Union[str, dict]  # some models return the object itself; interpret() accepts both


class _TestPrice(_Strict):
    span: str
    price_per_arm_usd: Optional[float]
    arms: int
    fees_usd: float
    result_by: Optional[str]
    start_on: Optional[str]
    run_days: int
    settle_days: int


class ExtractionOut(_Strict):
    """Pydantic validator for the extractor's reply (used on plain-JSON models, e.g. Gemma,
    whose structured output is not enforced by the API). Field rules mirror OUTPUT_SCHEMA."""
    sentences: list[_Sentence]
    constraints: list[_Candidate]
    test_prices: list[_TestPrice]

    def model_post_init(self, _ctx) -> None:
        bad = sorted({t for s in self.sentences for t in s.tags if t not in TAGS})
        if bad:
            raise ValueError(f"unknown sentence tags {bad}; allowed: {list(TAGS)}")
        kinds = sorted({c.kind for c in self.constraints if c.kind not in C.KINDS})
        if kinds:
            raise ValueError(f"unknown constraint kinds {kinds}; allowed: {list(C.KINDS)}")
        for c in self.constraints:
            if isinstance(c.params_json, dict):
                continue
            try:
                if not isinstance(json.loads(c.params_json or "{}"), dict):
                    raise ValueError
            except (ValueError, json.JSONDecodeError):
                raise ValueError(f"params_json of the {c.kind} entry is not a JSON object string") from None


def case_records(snap: Snapshot) -> str:
    """IDs and labels the extractor needs to map text to records (no gold, no other cases)."""
    r = snap.request
    lines = [f"request: objective {r.objective}; budget_usd {r.budget_usd}; "
             f"secondary {r.secondary_metric} {r.secondary_operator} {r.secondary_limit_pct}%; as_of {r.as_of}; "
             f"decision_deadline {r.decision_deadline}"]
    lines.append("client scopes:")
    for sid, sc in sorted(snap.scopes.items()):
        lines.append(f"  {sid}: {sc.region or sc.country} | audience {sc.audience} | {sc.platform} {sc.channel}"
                     f"{' | ' + sc.language if sc.language else ''} | eligible {sc.eligible} | cap {sc.max_spend_usd}")
    lines.append("ads:")
    for aid, ad in sorted(snap.ads.items()):
        media = ",".join(p.rsplit(".", 1)[-1] for p in ad.media_paths) or "none"
        lines.append(f"  {aid} [{ad.ad_source}] CTA {ad.cta!r} media {media} copy {(ad.ad_copy or '')[:160]!r}")
    if snap.limits or snap.limits_announced:
        lines.append("ad limits:")
        for l in sorted(list(snap.limits.values()) + list(snap.limits_announced), key=lambda l: l.limit_id):
            lines.append(f"  {l.limit_id}: {l.ad_id} in {l.scope_id} max {l.max_spend_usd} effective {l.effective_on}"
                         f" | {l.reason}")
    lines.append("client pairs (report status):")
    defs = {}
    for (did, ev), o in snap.outcomes.items():
        if o.measurement_definition:
            defs.setdefault(did, set()).add(o.measurement_definition)
    for d in sorted(snap.client_deliveries(), key=lambda d: d.delivery_id):
        sec = snap.secondaries.get((d.delivery_id, r.secondary_metric))
        st = "missing" if sec is None else ("pending" if sec.numerator is None else "confirmed")
        den = f" denominator {sec.denominator}" if sec is not None and sec.denominator else ""
        lines.append(f"  {d.delivery_id}: {d.ad_id} in {d.scope_id}; secondary {st}{den}"
                     + (f"; outcome definitions {sorted(defs[d.delivery_id])}" if d.delivery_id in defs else ""))
    extra = sorted({m for (_, m) in snap.secondaries if m != r.secondary_metric})
    if extra:
        lines.append(f"other secondary metrics reported: {extra}")
    peers = sorted({d.delivery_id for d in snap.peer_deliveries()})
    if peers:
        lines.append(f"peer deliveries: {', '.join(peers)}")
    return "\n".join(lines)


@dataclass
class Rejected:
    kind: str
    span: str
    reason: str


@dataclass
class ParsedRequest:
    sentences: list[str]
    tags: dict[int, list[str]]
    candidates: list = field(default_factory=list)       # pydantic Constraint objects that parsed
    rejected: list[Rejected] = field(default_factory=list)
    verified: Optional[Verified] = None
    pricing: Optional[PricedTest] = None
    raw: Optional[dict] = None
    served_by: Optional[str] = None
    routing: Optional[dict] = None

    @property
    def untagged(self) -> list[int]:
        return [i for i in range(1, len(self.sentences) + 1) if not self.tags.get(i)]

    def applied(self) -> list:
        return self.verified.applied() if self.verified else []


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _verbatim(span: str, text: str) -> bool:
    return bool(span.strip()) and _norm_ws(span) in _norm_ws(text)


def interpret(snap: Snapshot, out: dict) -> ParsedRequest:
    """Deterministic post-processing of the model's JSON (also used by stub tests)."""
    q = snap.request.question
    sents = split_sentences(q)
    tags: dict[int, list[str]] = {}
    for s in out.get("sentences", []):
        if 1 <= s.get("n", 0) <= len(sents):
            tags[s["n"]] = [t for t in s.get("tags", []) if t in TAGS]
    pr = ParsedRequest(sents, tags, raw=out)
    for c in out.get("constraints", []):
        kind, span = c.get("kind", ""), c.get("span", "") or ""
        if span and not _verbatim(span, q):
            pr.rejected.append(Rejected(kind, span, "span is not verbatim request text"))
            continue
        try:
            pj = c.get("params_json")
            params = pj if isinstance(pj, dict) else json.loads(pj or "{}")
            if not isinstance(params, dict):
                raise ValueError("params_json is not an object")
            obj = _ADAPTER.validate_python({**params, "kind": kind, "span": _norm_ws(span) or None,
                                            "evidence": tuple(c.get("evidence") or ())})
        except (ValueError, ValidationError, json.JSONDecodeError) as e:
            pr.rejected.append(Rejected(kind, span, f"params do not fit the {kind} schema: {str(e)[:200]}"))
            continue
        pr.candidates.append(obj)
    pr.verified = verify(pr.candidates, snap)
    for v in pr.verified.verdicts:
        if v.status != "applied":
            pr.rejected.append(Rejected(v.kind, getattr(v.constraint, "span", "") or "", f"{v.status}: {v.reason}"))
    for tp in out.get("test_prices", []):
        span = tp.get("span") or ""
        if not _verbatim(span, q) or tp.get("price_per_arm_usd") is None:
            pr.rejected.append(Rejected("test_price", span, "span not verbatim or no price"))
            continue
        nums = numbers_in(span)
        from fractions import Fraction
        if Fraction(str(tp["price_per_arm_usd"])) not in nums and \
                Fraction(str(tp["price_per_arm_usd"])) * tp.get("arms", 2) not in nums:
            pr.rejected.append(Rejected("test_price", span, "price is not stated in the span"))
            continue
        if tp.get("fees_usd") and Fraction(str(tp["fees_usd"])) not in nums:
            pr.rejected.append(Rejected("test_price", span, "fee is not stated in the span"))
            continue
        pr.pricing = PricedTest(price_per_arm=tp["price_per_arm_usd"], arms=max(2, tp.get("arms") or 2),
                                fees=tp.get("fees_usd") or 0, result_by=tp.get("result_by"),
                                start_on=tp.get("start_on") or (snap.request.decision_deadline if tp.get("result_by") else None),
                                run_days=tp.get("run_days") or 0, settle_days=tp.get("settle_days") or 0, span=span)
        break
    return pr


# ---- two-pass extraction (default) ---------------------------------------------------------
# Pass A tags every request sentence and every record-text rule source (ad-limit reasons) with
# rule kinds. Pass B runs one small call per tagged kind with that kind's catalog entry, focused
# rules and a filled (invented, generic) example. Candidates from all pass-B calls go through
# the same interpret() -> verifier path as single-pass output.

KIND_RULES = {
    "min_outcomes": [
        "Only an explicit minimum: the text requires at least N confirmed/qualifying outcomes before a placement may be funded.",
        "A counting definition (\"count one X once Y\", \"credit one ... after ...\") defines what an outcome is; it is NOT a minimum.",
        "A per-arm sample size for a test, or a target for a test result, is not a funding minimum.",
    ],
    "shared_cap": [
        "The span must include the sentence that states the amount, plus the sentence naming the ads if separate.",
        "When the text gives an earlier and a later amount, use the one in force at the cutoff (as_of); set effective_on only when a date is stated for that amount.",
        "ad_ids: every ad the cap covers jointly (at least two).",
    ],
    "whole_block": [
        "Only when spend can be booked solely as fixed-price units whose price per ad is stated (usually in an ad limit's reason text); cite that record per block.",
        "A request that merely describes its budget as \"a block\" or \"one more $N\" is a budget, not a whole-block rule.",
        "at_most_one only when the text says only one block/unit may be booked; a question asking which ad should lead is a ranking, not an at-most-one rule.",
    ],
    "creative_requirement": [
        "A requirement on what an ad's shipped creative must show, say or not show for that ad to be funded; it may be in the request or in an ad limit's reason (sign-off/clearance) text.",
        "Each check value is the shortest phrase, copied exactly from the span or the cited record, that still carries the whole requirement, including qualifiers that tell ads apart (keep \"<adjective> <object>\", not just a product name).",
        "\"use/show the X video, still, visual, image or footage\" -> media_shows; \"X wording/copy/caption\" -> copy_contains; \"X wording and visual\" -> both checks with the same phrase.",
        "media_excludes / copy_excludes only for what the text says must not appear or is outside the clearance.",
        "cta_equals only when the text quotes the required CTA label; never infer a CTA from an ad's current CTA.",
        "Keep the whole condition in the value: an ordering (\"X visible before Y\"), a negating modifier (\"unpriced\", \"without a price\"), and any qualifier that tells the ads apart. If the same requirement quotes a CTA label, add a cta_equals check with that label.",
        "\"A or B\" is one check whose value is the whole \"A or B\" phrase, never two required checks.",
        "Permissive or optional wording (\"may\", \"can\", \"is allowed\", \"is offered\") is not a requirement.",
        "A message or wording the creative must visibly carry is media_shows unless the text says it belongs in the copy, caption or ad text.",
        "Not requirements: instructions to the analyst (what to cite, what to find, what to keep fixed in a test), test hypotheses, statements that the approved package uses the delivered ad and its own assets, and destination or tracking notes.",
        "ad_ids/scope_ids: the ads and scopes the text or record names (a limit record names its ad and scope). If the rule covers every client ad in a scope, leave ad_ids empty and give the scope; if it names neither, leave both empty.",
    ],
    "reference_evidence": [
        "Only when the request names a specific delivery or report ID as the benchmark/reference; source_id is that ID exactly.",
    ],
    "value_terms": [
        "values_usd: the per-outcome value stated for each ad, by the request or a signed record.",
        "effective_on only when a date is stated for the terms; subtract_request_incentive only when the text says the incentive is paid out of that value.",
    ],
    "quality_floor": [
        "A further limit on another reported metric (not the request's own secondary limit). metric must be a metric name from the case records' reported metrics.",
        "\"zero X\" or \"no X\" is limit_pct 0 with operator <=.",
    ],
    "source_precedence": [
        "prefer / over: copy a short phrase exactly as it appears in a report's outcome definition in the case records.",
    ],
    "projected_options": [
        "The span must cover every option's label and numbers (usually several consecutive sentences).",
        "Copy each leg's spend, outcomes and guardrail counts exactly; list every overlapping pair of options.",
    ],
    "worst_case_rate": [
        "known_failures, unresolved and denominator come from the request text; name the ad and scope whose pending report has that denominator.",
    ],
    "conditional_test": [
        "Only for a test or follow-up that runs only if an ad's result settles at zero.",
    ],
}

# Invented examples (no dataset text, IDs are placeholders) showing a filled answer per kind.
KIND_EXAMPLES = {
    "min_outcomes": ('Sentence: "Do not fund a placement until it has at least 12 confirmed sign-ups."',
                     {"n": 12}),
    "shared_cap": ('Sentence: "<ad_a> and <ad_b> share one $300 cap from the venue contract."',
                   {"ad_ids": ["<ad_a>", "<ad_b>"], "amount_usd": 300.0, "effective_on": None}),
    "whole_block": ('Limit reason (<limit_x>, <ad_a> in <scope_p>): "Inventory sells only as a $90 package."',
                    {"blocks": [{"ad_id": "<ad_a>", "scope_id": "<scope_p>", "price_usd": 90.0, "evidence": "<limit_x>"}],
                     "at_most_one": False, "require_positive_net_value": False}),
    "creative_requirement": ('Limit reason (<limit_x>, <ad_a> in <scope_p>): "The slot is cleared only for footage showing a hand-held '
                             'device in daylight; studio renders are outside clearance."',
                             {"ad_ids": ["<ad_a>"], "scope_ids": ["<scope_p>"],
                              "checks": [{"kind": "media_shows", "value": "a hand-held device in daylight"},
                                         {"kind": "media_excludes", "value": "studio renders"}]}),
    "reference_evidence": ('Sentence: "Use <delivery_r> as the benchmark for this review."',
                           {"role": "benchmark", "source_id": "<delivery_r>"}),
    "value_terms": ('Sentence: "The signed terms value each qualifying order at $18 for <ad_a> and $21 for <ad_b>."',
                    {"values_usd": {"<ad_a>": 18.0, "<ad_b>": 21.0}, "effective_on": None, "subtract_request_incentive": False}),
    "quality_floor": ('Sentence: "Also keep the audited accuracy rate at or above 97% in every funded market."',
                      {"metric": "<metric name from the records>", "operator": ">=", "limit_pct": 97.0}),
    "source_precedence": ('Sentence: "Count orders from the settled ledger, not the dashboard estimate."',
                          {"prefer": "settled ledger", "over": "dashboard estimate"}),
}

SYSTEM_A = """You read one marketing budget request and find where its rules are stated.
Return JSON only, matching the schema.

1. sentences: tag EVERY numbered request sentence with
   - tags: one or more of {tags}. "constraint" means the sentence states a rule that should
     limit, block, rank or price the spend beyond the standard objective, budget, eligibility and
     secondary limit (the structured request fields already carry those).
   - kinds: the rule kinds below that the sentence states (or helps state, e.g. gives the amount
     or names the ads). [] when it states none.
2. sources: for EVERY rule source listed under "Record rule sources" (ad-limit reason text),
   the rule kinds its text states, or [] when it only states an ordinary spend limit.
3. test_prices: if the request gives a price for running a test (per arm or in total), any
   one-time fees, a date the result must be ready, a start date, and run/reporting days,
   return them with a verbatim span. Otherwise [].

Tag a kind only when the text states that kind of rule; do not tag the standard objective,
budget, scope eligibility, scope caps or ad limits already in force.

## Rule kinds
{kinds}
"""

SYSTEM_B = """You turn one kind of rule in a marketing budget request into typed, checkable records.
Code verifies everything you return against the request text and the case records; anything that
does not match exactly is discarded, so copy text and IDs exactly. Return JSON only, matching the schema.

You are given the request sentences and record rule sources that were tagged with this kind.
Re-read them in the full request and records: emit one constraint per distinct rule of this kind
that the text actually states, and [] if, on reading, none is stated.
- span: the shortest contiguous request text that states the whole rule and its numbers,
  character for character. If the rule is stated only in a record, use the request sentence
  that refers to it, or "" if none does.
- evidence: IDs of case records that state the rule or its numbers (for example the limit
  record whose reason text states it). [] if none.
- params_json: a JSON object string with VALUES (never a schema). Map places and ads to
  scope_id and ad_id using the case records. Numbers must be ones the text or cited records state.

## Kind
{entry}

Rules for this kind:
{rules}
{example}"""


def rule_sources(snap: Snapshot) -> list:
    """Record-text rule sources the tagger sees: ad-limit reasons (current and announced)."""
    lims = sorted(list(snap.limits.values()) + list(snap.limits_announced), key=lambda l: l.limit_id)
    seen, out = set(), []
    for l in lims:
        if l.reason and l.limit_id not in seen:
            seen.add(l.limit_id)
            out.append(l)
    return out


def _kinds_text() -> str:
    return "\n".join(f"- {k}: {KIND_GUIDE[k]}" for k in C.KINDS)


def schema_a(source_ids: list[str]) -> dict:
    kinds = {"type": "array", "items": {"type": "string", "enum": list(C.KINDS)}}
    return {
        "type": "object", "additionalProperties": False, "required": ["sentences", "sources", "test_prices"],
        "properties": {
            "sentences": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["n", "tags", "kinds"],
                "properties": {"n": {"type": "integer"},
                               "tags": {"type": "array", "items": {"type": "string", "enum": list(TAGS)}},
                               "kinds": kinds}}},
            "sources": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["id", "kinds"],
                "properties": {"id": {"type": "string", "enum": source_ids or ["none"]}, "kinds": kinds}}},
            "test_prices": OUTPUT_SCHEMA["properties"]["test_prices"],
        }}


def schema_b(kind: str) -> dict:
    item = dict(OUTPUT_SCHEMA["properties"]["constraints"]["items"])
    item["properties"] = {**item["properties"], "kind": {"type": "string", "enum": [kind]}}
    return {"type": "object", "additionalProperties": False, "required": ["constraints"],
            "properties": {"constraints": {"type": "array", "items": item}}}


class _SentenceA(_Strict):
    n: int
    tags: list[str]
    kinds: list[str]


class _SourceA(_Strict):
    id: str
    kinds: list[str]


class PassAOut(_Strict):
    sentences: list[_SentenceA]
    sources: list[_SourceA]
    test_prices: list[_TestPrice]

    def model_post_init(self, _ctx) -> None:
        bad = sorted({t for s in self.sentences for t in s.tags if t not in TAGS})
        kinds = sorted({k for x in [*self.sentences, *self.sources] for k in x.kinds if k not in C.KINDS})
        if bad or kinds:
            raise ValueError(f"unknown tags {bad} / kinds {kinds}; allowed tags {list(TAGS)}, kinds {list(C.KINDS)}")


class PassBOut(_Strict):
    constraints: list[_Candidate]

    def model_post_init(self, _ctx) -> None:
        ExtractionOut(sentences=[], constraints=self.constraints, test_prices=[])


def system_b(kind: str) -> str:
    cls = next(c for c in KIND_CLASSES if c.model_fields["kind"].default == kind)
    ex = KIND_EXAMPLES.get(kind)
    example = ""
    if ex:
        example = (f"\nFilled example (invented text; <...> stand for real IDs):\n{ex[0]}\n"
                   f"params_json: {json.dumps(json.dumps(ex[1], ensure_ascii=False))}\n")
    return SYSTEM_B.format(entry=kind_entry(cls), rules="\n".join(f"- {r}" for r in KIND_RULES.get(kind, [])),
                           example=example)


def user_message_a(snap: Snapshot) -> str:
    srcs = rule_sources(snap)
    src_text = "\n".join(f"{l.limit_id} ({l.ad_id} in {l.scope_id}): {l.reason}" for l in srcs) or "(none)"
    return user_message(snap) + f"\n\n## Record rule sources\n{src_text}"


def user_message_b(snap: Snapshot, kind: str, sent_ns: list[int], src_ids: list[str]) -> str:
    sents = split_sentences(snap.request.question)
    by_id = {l.limit_id: l for l in rule_sources(snap)}
    tagged = "\n".join(f"{n}. {sents[n - 1]}" for n in sent_ns if 1 <= n <= len(sents)) or "(none)"
    srcs = "\n".join(f"{i} ({by_id[i].ad_id} in {by_id[i].scope_id}): {by_id[i].reason}" for i in src_ids if i in by_id) or "(none)"
    return (f"## Kind to extract: {kind}\n\n## Request sentences tagged {kind}\n{tagged}\n\n"
            f"## Record rule sources tagged {kind}\n{srcs}\n\n" + user_message(snap))


def kind_client(client, kind: str):
    """Pass-B client for a kind: the per-kind chain from config KIND_CHAINS (set from measured
    agreement) when one is configured, else the extraction client itself."""
    import os

    from config.settings import KIND_CHAINS
    if getattr(client, "transport", None) is not None or not (
            kind in KIND_CHAINS or os.environ.get(f"EXTRACTION_{kind.upper()}_MODEL")):
        return client
    cache = getattr(client, "_kind_clients", None)
    if cache is None:
        cache = client._kind_clients = {}
    if kind not in cache:
        cache[kind] = type(client)("extraction", run_id=client.run_id, kind=kind, cache=client.cache,
                                   limiter=client.limiter, budget=client.budget)
    return cache[kind]


def parse_request_two_pass(snap: Snapshot, client, *, effort: str = "medium") -> ParsedRequest:
    srcs = rule_sources(snap)
    ids = [l.limit_id for l in srcs]
    resp = client.call(system=SYSTEM_A.format(tags=", ".join(TAGS), kinds=_kinds_text()),
                       messages=[{"role": "user", "content": user_message_a(snap)}], max_tokens=12000,
                       schema=schema_a(ids), effort=effort, case_id=snap.case_id, purpose="extract_tag",
                       validator=PassAOut.model_validate)
    a = client.json_of(resp) or {}
    wanted: dict[str, tuple[list[int], list[str]]] = {}
    for s in a.get("sentences", []):
        for k in s.get("kinds", []):
            wanted.setdefault(k, ([], []))[0].append(s.get("n", 0))
    for x in a.get("sources", []):
        if x.get("id") in ids:
            for k in x.get("kinds", []):
                wanted.setdefault(k, ([], []))[1].append(x["id"])
    candidates, per_kind = [], {}
    for kind in [k for k in C.KINDS if k in wanted]:
        ns, sids = wanted[kind]
        rb = kind_client(client, kind).call(system=system_b(kind), messages=[{"role": "user", "content": user_message_b(snap, kind, ns, sids)}],
                         max_tokens=12000, schema=schema_b(kind), effort=effort, case_id=snap.case_id,
                         purpose=f"extract_{kind}", validator=PassBOut.model_validate)
        got = [c for c in (client.json_of(rb) or {}).get("constraints", []) if c.get("kind") == kind]
        per_kind[kind] = len(got)
        candidates += got
    out = {"sentences": [{"n": s.get("n"), "tags": s.get("tags", [])} for s in a.get("sentences", [])],
           "constraints": candidates, "test_prices": a.get("test_prices", [])}
    pr = interpret(snap, out)
    pr.raw = {"pass_a": a, "pass_b_counts": per_kind, **out}
    pr.served_by = resp.get("model", client.model)
    pr.routing = resp.get("routing")
    return pr


def user_message(snap: Snapshot) -> str:
    sents = split_sentences(snap.request.question)
    numbered = "\n".join(f"{i}. {s}" for i, s in enumerate(sents, 1))
    return (f"## Request (numbered sentences)\n{numbered}\n\n## Full request text\n{snap.request.question}\n\n"
            f"## Case records\n{case_records(snap)}")


def parse_request(snap: Snapshot, client, *, effort: str = "medium") -> ParsedRequest:
    """Two-pass by default; EXTRACTION_MODE=single for the one-call extractor."""
    import os
    if os.environ.get("EXTRACTION_MODE", "two_pass").strip().lower() != "single":
        return parse_request_two_pass(snap, client, effort=effort)
    return parse_request_single(snap, client, effort=effort)


def parse_request_single(snap: Snapshot, client, *, effort: str = "medium") -> ParsedRequest:
    system = SYSTEM.format(tags=", ".join(TAGS), catalog=kind_catalog())
    resp = client.call(system=system, messages=[{"role": "user", "content": user_message(snap)}],
                       max_tokens=12000, schema=OUTPUT_SCHEMA, effort=effort, case_id=snap.case_id,
                       purpose="extract", validator=ExtractionOut.model_validate)
    out = client.json_of(resp) or {}
    pr = interpret(snap, out)
    pr.served_by = resp.get("model", client.model)
    pr.routing = resp.get("routing")
    return pr
