"""The orchestrator: one LLM loop of at most 5 turns per case (3 in compact mode).

Compact mode (free tier, the default on Gemini; config.settings.compact_agent): turn 1 calls
every retrieval-checklist tool as parallel function calls, turn 2 submits the plan, and one
repair is allowed: at most 3 agent calls per case.

Order per case:
  1. request_parser (extraction model) -> verified constraints + test prices
  2. decision engine (solver) with the applied constraints -> plan + ledger
  3. analyst loop (agent model): manifest -> tool calls (checklist enforced) -> submit_plan
     The draft is checked for typed numbers, rendered, and run through the hard gates;
     failures go back as the submit_plan tool_result (at most 2 repairs).
  4. On any failure: the deterministic template narrative (agent/fallback.py) on the same
     plan, so the row is always valid.
The LLM never sets an allocation: the plan comes from step 2 only.
"""
from __future__ import annotations

import json
import time
from typing import Optional

from agent.assemble import CaseContext, Draft, assemble_row, build_context, draft_text_problems
from agent.fallback import template_draft
from agent.manifest import checklist, manifest
from agent.renderer import RenderError
from agent.request_parser import ParsedRequest, parse_request
from agent.tools import Tools, tool_specs
from core.snapshot import Snapshot
from core.validator import validate
from models.client import CaseRestart, LLMClient, LLMError, QuotaExhausted
from optimisation.solver import solve
from runner.pipeline import CaseResult

from config.settings import compact_agent, env_int


def limits() -> tuple[int, int]:
    """(max turns, max repairs). The architecture caps the loop at 5; compact mode at 3 and 1."""
    if compact_agent():
        return 3, 1
    return env_int("MAX_AGENT_TURNS", 5, lo=2, hi=5), 2


COMPACT_PLAN = """
Turn plan (strict call budget): in your FIRST turn, call every tool on the retrieval checklist
at once, as parallel function calls, one per checklist item; do not call submit_plan yet. In
your SECOND turn, call submit_plan. If anything was still missing, call those tools in the
same turn, before submit_plan. A refused plan gets one repair turn.
"""

SYSTEM = """You are the analyst on a marketing agency's budget review. For one client request you
explain a budget plan, report completed A/B comparisons, and recommend creative edits or a
next test. You work only from the tools; the case manifest lists what exists.

Hard rules (code checks every one; a violation sends your plan back):
- The decision engine has already set the allocation. You never change amounts. If you think
  the evidence argues for a different plan, say what would change it in the rationale.
- Never type a number, amount, percentage, date or timestamp. Write a placeholder [[key]]
  instead, using the keys tools return (for example [[budget]], [[ad@scope.primary]],
  [[ad@scope.rate]], [[comparison/arm.outcomes]], [[segment.window]], [[test.cost]]).
  A placeholder for a pending or unavailable value is refused: say "pending" in words.
  Record IDs (ad_..., scope_..., delivery_...) may be written as they are.
- Cite only source_ids from the enum. Every claim in an evidence detail must be supported by
  that record.
- Give an element credit for a result only when get_comparison says isolates_one_element is
  true; set basis_comparison only then. When arms differ in several ways, compare the full ads
  and propose a test that changes one element.
- Retrieve before you write: the submit_plan call is refused until the retrieval checklist is
  complete. Call several tools in one turn when you can. You have at most {turns} turns.
{plan}
What a good plan contains:
- rationale: two to four sentences on how the funded placements serve the client's objective,
  respect the budget and the secondary limit, why money stays unallocated, and what pending
  result would change the plan.
- findings: one per completed comparison: what changed, how both metrics moved per arm, which
  arms met the limit or are pending, and whether it changes the recommendation.
- creative: keep/edit/make recommendations only when a creative detail (copy line, CTA, video
  segment window) supports them; cite the ad or segment.
- proposed_tests: when more evidence would change the decision: two arms, one varied element,
  what is held fixed, and a decision_rule naming the primary metric and the secondary limit.
  If the request gives test prices, the engine adds cost fields; describe feasibility in words.
- evidence: notes for records you relied on beyond the standard set (briefs, ads, segments,
  peer deliveries, comparisons). The engine already cites the request, eligible scopes, and
  the pair reports.
"""


def submit_spec(ctx: CaseContext) -> dict:
    ids = sorted(ctx.snap.source_ids())
    ads = sorted(a for a, ad in ctx.snap.ads.items())
    cmps = sorted(ctx.comparisons)
    nullable = lambda vals: {"type": ["string", "null"], "enum": vals + [None]}  # noqa: E731
    s = {"type": "string"}
    obj = lambda props: {"type": "object", "properties": props, "required": list(props),  # noqa: E731
                         "additionalProperties": False}
    schema = obj({
        "rationale": s,
        "evidence": {"type": "array", "items": obj({"source_id": {"type": "string", "enum": ids}, "detail": s})},
        "findings": {"type": "array", "items": obj({"comparison_id": {"type": "string", "enum": cmps or ["none"]},
                                                     "finding": s})},
        "creative": {"type": "array", "items": obj({
            "ad_variant_id": nullable(ads), "element": s, "proposed_change": s, "reference": {"type": ["string", "null"]},
            "source_id": nullable(ids), "basis_comparison": nullable(cmps)})},
        "proposed_tests": {"type": "array", "items": obj({
            "arms": {"type": "array", "items": s}, "varied": {"type": "array", "items": s},
            "held_fixed": {"type": "array", "items": s}, "decision_rule": s})},
    })
    return {"name": "submit_plan", "description": "Submit the narrative for the engine's plan. Refused with "
            "reasons if the checklist is incomplete or a hard gate fails; fix and resubmit.",
            "input_schema": schema, "strict": True}


def _draft_from(args: dict) -> Draft:
    d = Draft.model_validate({**args, "source": "llm"})
    d.findings = [f for f in d.findings if f.comparison_id != "none"]
    return d


def analyse(snap: Snapshot, parsed: ParsedRequest, plan, client: LLMClient, trace: list) -> tuple[Optional[dict], Optional[Draft], CaseContext, list]:
    ctx = build_context(snap, plan, parsed.pricing)
    tools = Tools(ctx)
    check = checklist(snap, plan, parsed)
    specs = tool_specs(ctx) + [submit_spec(ctx)]
    man = manifest(snap, plan, parsed)
    messages: list[dict] = [{"role": "user", "content":
                             "## Case manifest\n" + json.dumps(man, ensure_ascii=False, default=str)
                             + "\n\n## Request\n" + snap.request.question
                             + "\n\n## Retrieval checklist\n" + "\n".join(f"- {m}" for m in check.missing())}]
    repairs = 0
    last_failures: list = []
    max_turns, max_repairs = limits()
    system = SYSTEM.format(turns=max_turns, plan=COMPACT_PLAN if compact_agent() else "")
    for turn in range(1, max_turns + 1):
        resp = client.call(system=system, messages=messages, tools=specs,
                           max_tokens=16000, effort="medium", case_id=snap.case_id, purpose=f"analyst_turn_{turn}")
        routing = resp.get("routing") or {}
        trace.append({"step": "llm", "turn": turn, "requested_model": routing.get("requested_model", client.model),
                      "route_primary": routing.get("route_primary", client.model),
                      "overflow_reason": routing.get("overflow_reason"),
                      "served_by": resp.get("model", client.model),
                      "fallback": any(i.get("type") == "fallback_message"
                                      for i in (resp.get("usage") or {}).get("iterations") or []),
                      "stop_reason": resp.get("stop_reason"),
                      "usage": resp.get("usage"), "text": client.text_of(resp)[:2000]})
        messages.append({"role": "assistant", "content": resp.get("content", [])})
        uses = [b for b in resp.get("content", []) if b.get("type") == "tool_use"]
        if resp.get("stop_reason") != "tool_use" or not uses:
            messages.append({"role": "user", "content": "Call submit_plan with your plan."})
            continue
        results = []
        for u in uses:
            name, args = u["name"], u.get("input") or {}
            if name != "submit_plan":
                out, err = tools.run(name, args)
                key = name if name in ("get_brief", "cost_test") else f"{name}:{next(iter(args.values()), '')}"
                if not err:
                    check.mark(key)
                trace.append({"step": "tool", "turn": turn, "tool": name, "args": args, "is_error": err,
                              "result": json.loads(out)})
                results.append({"type": "tool_result", "tool_use_id": u["id"], "content": out, "is_error": err})
                continue
            missing = check.missing()
            if missing:
                msg = "Refused: retrieval checklist incomplete:\n" + "\n".join(missing)
                trace.append({"step": "submit_refused", "turn": turn, "reason": "checklist", "missing": missing})
                results.append({"type": "tool_result", "tool_use_id": u["id"], "content": msg, "is_error": True})
                continue
            try:
                draft = _draft_from(args)
                problems = draft_text_problems(draft)
                if problems:
                    raise RenderError("; ".join(problems[:5]))
                row = assemble_row(ctx, draft)
                gates = validate(row, snap, plan, ctx, draft)
            except (RenderError, ValueError) as e:
                gates, row, draft = None, None, None
                fb = f"Refused: {e}"
            if gates is not None and gates.ok:
                trace.append({"step": "submit_accepted", "turn": turn})
                results.append({"type": "tool_result", "tool_use_id": u["id"], "content": "Accepted."})
                return row, draft, ctx, []
            if gates is not None:
                fb = "Refused by hard gates:\n" + gates.as_feedback()
                last_failures = gates.failures
            repairs += 1
            trace.append({"step": "submit_refused", "turn": turn, "reason": fb[:2000], "repair": repairs})
            results.append({"type": "tool_result", "tool_use_id": u["id"], "content": fb, "is_error": True})
        messages.append({"role": "user", "content": results})
        if repairs > max_repairs:
            break
    return None, None, ctx, last_failures


def run_case(snap: Snapshot, run_id: Optional[str] = None, *, extractor: Optional[LLMClient] = None,
             agent: Optional[LLMClient] = None) -> CaseResult:
    t0 = time.monotonic()
    trace: list[dict] = [{"step": "start", "case_id": snap.case_id, "as_of": snap.as_of}]
    rid = run_id or "adhoc"
    error = None
    parsed: Optional[ParsedRequest] = None
    try:
        extractor = extractor or LLMClient("extraction", run_id=rid)
        parsed = parse_request(snap, extractor)
        trace.append({"step": "extract",
                      "requested_model": (parsed.routing or {}).get("requested_model", extractor.model),
                      "route_primary": (parsed.routing or {}).get("route_primary", extractor.model),
                      "overflow_reason": (parsed.routing or {}).get("overflow_reason"),
                      "served_by": parsed.served_by or extractor.model,
                      "sentences": len(parsed.sentences), "untagged": parsed.untagged,
                      "tags": parsed.tags,
                      "applied": [c.model_dump(mode="json") for c in parsed.applied()],
                      "rejected": [x.__dict__ for x in parsed.rejected],
                      "pricing": parsed.pricing.__dict__ if parsed.pricing else None})
    except QuotaExhausted:
        raise  # paused, not degraded: the batch runner leaves the case for resume
    except (LLMError, Exception) as e:  # noqa: BLE001 - extraction failure: base engine, no constraints
        error = f"extract: {type(e).__name__}: {e}"
        trace.append({"step": "extract_failed", "error": error})
    verified = parsed.verified if parsed else None
    plan = solve(snap, verified=verified) if verified is not None else solve(snap)
    trace.append({"step": "solve", "allocations": plan.allocations, "unallocated_usd": plan.unallocated_usd,
                  "ledger": [e.__dict__ for e in plan.ledger], "options": plan.options})
    row = draft = None
    ctx = None
    if parsed is not None:
        try:
            agent = agent or LLMClient("agent", run_id=rid)
            while True:  # one model per case: a mid-case provider failure restarts the case
                try:
                    row, draft, ctx, _ = analyse(snap, parsed, plan, agent, trace)
                    break
                except CaseRestart as r:
                    agent.restart_without(snap.case_id, r.model)
                    trace.append({"step": "agent_restart", "from_model": r.model, "reason": r.reason})
        except QuotaExhausted:
            raise
        except (LLMError, Exception) as e:  # noqa: BLE001
            error = f"analyst: {type(e).__name__}: {e}"
            trace.append({"step": "analyst_failed", "error": error})
    used_fallback = row is None
    if used_fallback:
        ctx = build_context(snap, plan, parsed.pricing if parsed else None)
        draft = template_draft(ctx)
        row = assemble_row(ctx, draft)
        trace.append({"step": "fallback", "reason": error or "no accepted plan within the turn limit"})
    gates = validate(row, snap, plan, ctx, draft)
    trace.append({"step": "validate", "ok": gates.ok, "failures": gates.failures})
    return CaseResult(snap.case_id, row, gates, used_fallback, trace, time.monotonic() - t0, error)
