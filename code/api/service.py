"""Service layer behind the HTTP API: loads the dataset once and plans single cases."""
from __future__ import annotations

import threading
from functools import lru_cache
from typing import Optional

from core.snapshot import build_snapshot
from data_pipeline.warehouse import Tables, load_tables

_lock = threading.Lock()


@lru_cache(maxsize=1)
def tables() -> Tables:
    with _lock:
        return load_tables()


def case_ids(samples: bool = False) -> list[str]:
    t = tables()
    reqs = t.sample_requests if samples else [r for r in t.requests.values() if not r.is_sample]
    return [r.case_id for r in reqs]


def plan_case(case_id: str, mode: str = "deterministic", run_id: Optional[str] = None):
    """Returns runner.pipeline.CaseResult. In agent mode any exception falls back."""
    from runner import pipeline
    t = tables()
    if case_id not in t.requests:
        raise KeyError(case_id)
    snap = build_snapshot(t, case_id)
    if mode == "deterministic":
        return pipeline.deterministic(snap)
    if mode == "extract-constrained":
        return pipeline.extract_constrained(snap, run_id)
    from agent.analyst import run_case
    return run_case(snap, run_id=run_id)
