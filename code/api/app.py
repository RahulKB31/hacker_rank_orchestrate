"""CampaignIQ HTTP API (FastAPI). `uvicorn api.app:app` from code/.

  GET  /health
  GET  /cases?samples=false            -> case IDs
  POST /cases/{case_id}/plan?mode=...  -> {row, gates, used_fallback, trace}
  GET  /runs/{run_id}/traces/{case_id} -> the case's JSONL trace
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from models.ratelimit import QuotaExhausted
from fastapi import FastAPI, HTTPException, Query  # noqa: E402

from api import service  # noqa: E402
from config.settings import RUNS_DIR  # noqa: E402

app = FastAPI(title="CampaignIQ", version="0.4")


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/cases")
def cases(samples: bool = False) -> list[str]:
    return service.case_ids(samples)


@app.post("/cases/{case_id}/plan")
def plan(case_id: str, mode: str = Query("deterministic", pattern="^(deterministic|agent|extract-constrained)$"),
         run_id: str | None = None) -> dict:
    try:
        res = service.plan_case(case_id, mode, run_id)
    except KeyError:
        raise HTTPException(404, f"unknown case {case_id}")
    except QuotaExhausted as e:  # every model of a route is out of quota: paused, retry later
        raise HTTPException(429, f"quota exhausted: {str(e)[:500]}")
    return {"case_id": res.case_id, "row": res.row, "gates_ok": res.gates.ok,
            "gate_failures": res.gates.failures, "used_fallback": res.used_fallback,
            "seconds": res.seconds, "error": res.error, "trace": res.trace}


@app.get("/runs/{run_id}/traces/{case_id}")
def trace(run_id: str, case_id: str) -> list[dict]:
    p = (RUNS_DIR / run_id / "traces" / f"{case_id}.jsonl").resolve()
    if RUNS_DIR.resolve() not in p.parents or not p.is_file():
        raise HTTPException(404, "no such trace")
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
