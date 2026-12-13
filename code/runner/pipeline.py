"""One case end to end: snapshot -> constraints -> solver -> draft -> row -> hard gates.

`mode="deterministic"`: no LLM. No constraints (the regex fixtures are test-only), the
base decision engine, template narrative. This is the safety CSV path.
`mode="agent"`: request_parser + analyst (agent/analyst.py) with the fallback on failure.
`mode="extract-constrained"` (the submitted output.csv): the two-pass LLM extraction is REPLAYED
from the cached answers of the scored extraction run (code/data/extraction_replay/, one JSON
answer per request hash; no network, no key). The replayed constraints go through
constraint_verifier like live ones, the engine solves with the verified constraints, the narrative
is the template, and every hard gate runs. A case whose answers are not in the cache keeps the
plan without constraints and is listed (trace step "extract_missing").
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from agent.assemble import CaseContext, Draft, assemble_row, build_context
from agent.fallback import template_draft
from core.snapshot import Snapshot
from core.validator import GateReport, validate
from optimisation.solver import solve


@dataclass
class CaseResult:
    case_id: str
    row: dict
    gates: GateReport
    used_fallback: bool
    trace: list[dict] = field(default_factory=list)
    seconds: float = 0.0
    error: Optional[str] = None


def deterministic(snap: Snapshot) -> CaseResult:
    t0 = time.monotonic()
    plan = solve(snap)
    ctx = build_context(snap, plan)
    draft = template_draft(ctx)
    row = assemble_row(ctx, draft)
    gates = validate(row, snap, plan, ctx, draft)
    trace = [{"step": "solve", "constraints": [], "allocations": plan.allocations,
              "unallocated_usd": plan.unallocated_usd,
              "ledger": [e.__dict__ for e in plan.ledger]},
             {"step": "narrative", "source": "template"},
             {"step": "validate", "ok": gates.ok, "failures": gates.failures}]
    return CaseResult(snap.case_id, row, gates, used_fallback=False, trace=trace,
                      seconds=time.monotonic() - t0)


def finish(snap: Snapshot, plan, ctx: CaseContext, draft: Draft) -> tuple[dict, GateReport]:
    row = assemble_row(ctx, draft)
    return row, validate(row, snap, plan, ctx, draft)


REPLAY_MODEL = ("nvidia", "nvidia/nemotron-3.5-super-vl-120b-a12b")  # the model that produced the cached answers


def replay_dir():
    import os

    from config.settings import CODE_DIR
    env = os.environ.get("EXTRACTION_REPLAY_DIR")
    return Path(env) if env else CODE_DIR / "data" / "extraction_replay"


def _no_network(req: dict) -> dict:
    raise RuntimeError("replay only: answer not in the extraction cache")


def extract_constrained(snap: Snapshot, run_id: Optional[str] = None, extractor=None) -> CaseResult:
    from agent.request_parser import parse_request
    from models.client import LLMClient
    t0 = time.monotonic()
    ex = extractor or LLMClient("extraction", run_id=run_id or "adhoc-replay", transport=_no_network, cache=False,
                                max_attempts=1, chain=[REPLAY_MODEL], journal_dir=replay_dir())
    trace: list[dict] = [{"step": "start", "case_id": snap.case_id, "as_of": snap.as_of, "mode": "extract-constrained"}]
    verified, error = None, None
    try:
        parsed = parse_request(snap, ex)
        verified = parsed.verified
        trace.append({"step": "extract", "source": "replayed from the extraction cache", "served_by": parsed.served_by,
                      "tags": parsed.tags, "untagged": parsed.untagged,
                      "applied": [c.model_dump(mode="json") for c in parsed.applied()],
                      "rejected": [x.__dict__ for x in parsed.rejected],
                      "pricing": parsed.pricing.__dict__ if parsed.pricing else None,
                      "cache_files": list(ex.journal_hits)})
        pricing = parsed.pricing
    except Exception as e:  # noqa: BLE001 - cache miss: plan without constraints, listed
        error = f"extract_missing: {type(e).__name__}: {str(e)[:200]}"
        trace.append({"step": "extract_missing", "error": error})
        pricing = None
    plan = solve(snap, verified=verified) if verified is not None else solve(snap)
    trace.append({"step": "solve", "allocations": plan.allocations, "unallocated_usd": plan.unallocated_usd,
                  "ledger": [e.__dict__ for e in plan.ledger], "options": plan.options})
    ctx = build_context(snap, plan, pricing)
    draft = template_draft(ctx)
    row = assemble_row(ctx, draft)
    gates = validate(row, snap, plan, ctx, draft)
    trace += [{"step": "narrative", "source": "template"},
              {"step": "validate", "ok": gates.ok, "failures": gates.failures}]
    return CaseResult(snap.case_id, row, gates, used_fallback=False, trace=trace,
                      seconds=time.monotonic() - t0, error=error)
