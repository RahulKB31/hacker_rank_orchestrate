"""Priority order for a quota-limited full run.

Cases whose request text carries a money-moving rule go first (the deterministic safety path
cannot apply those rules), then the rest, each group in request order. The rule kinds come
from an extraction run's `extracted.jsonl` (written by tests/analysis/phase4_reports.py
extract): the LLM extractor's verified, applied constraints. No case IDs are hardcoded.
"""
from __future__ import annotations

import json
from pathlib import Path

from config.settings import RUNS_DIR

PRIORITY_KINDS = ("creative_requirement", "value_terms", "whole_block", "shared_cap", "source_precedence",
                  "worst_case_rate", "projected_options", "quality_floor")


def extracted_kinds(run_id: str) -> dict[str, set]:
    p = RUNS_DIR / run_id / "extracted.jsonl"
    out: dict[str, set] = {}
    if p.is_file():
        for line in p.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            out[r["case_id"]] = set(r.get("applied_kinds") or [])
    return out


def order(ids: list[str], kinds: dict[str, set]) -> list[str]:
    first = [c for c in ids if kinds.get(c, set()) & set(PRIORITY_KINDS)]
    return first + [c for c in ids if c not in set(first)]
