"""37/37 sample allocation regression (CLAUDE.md rule 9).

Two checks:
1. The original throwaway probe still prints 37/37 (guards the investigation script).
2. A port of the same greedy rule that reads evidence ONLY through core/snapshot.py
   reproduces every gold allocation and unallocated amount. This is what proves the
   snapshot's cutoff and restatement logic. The real solver arrives in Phase 3 and
   will take over this test; the rule here is the probe's rule, not a new design.
"""
import csv
import json
import subprocess
import sys

import pytest

from config.settings import CODE_DIR, dataset_dir
from core.snapshot import build_snapshot
from data_pipeline.probe import probe_on_snapshot as _probe_on_snapshot

pytestmark = pytest.mark.fast


def test_original_probe_prints_37_of_37():
    out = subprocess.run(
        [sys.executable, "-I", str(CODE_DIR / "docs/investigation/probe_alloc.py"), str(dataset_dir())],
        capture_output=True, text=True, check=True).stdout
    assert out.strip().splitlines()[-1] == "exact allocation match 37/37", out


def test_snapshot_reproduces_all_sample_allocations(tables):
    with open(dataset_dir() / "sample_output.csv", encoding="utf-8", newline="") as f:
        gold = {g["case_id"]: g for g in csv.DictReader(f)}
    mismatches = []
    for req in tables.sample_requests:
        g = gold[req.case_id]
        want = sorted((a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"]))
                      for a in json.loads(g["allocations_json"]))
        got, left = _probe_on_snapshot(build_snapshot(tables, req.case_id))
        if got != want or abs(left - float(g["unallocated_budget_usd"])) > 1e-9:
            mismatches.append((req.case_id, want, got, g["unallocated_budget_usd"], left))
    assert mismatches == [], mismatches
    assert len(tables.sample_requests) == 37
