"""Which model served each case, and which cases fell back (for usage_report.md now and
evaluation.md in Phase 7). Reads code/runs/<run_id>/usage.jsonl; no prompt text, no keys.

A case is a fallback case when any of its calls was answered by a link other than the first of
its chain (chain_position > 1 or an overflow_reason), or when its agent restarted on another
model (a mid-case failover)."""
from __future__ import annotations

import json
from collections import defaultdict

from config.settings import RUNS_DIR


def served(run_ids: list[str]) -> dict:
    """{"agent": {model: n_cases}, "extraction": {...}, "calls": {(provider, model): n},
    "fallback_cases": {case_id: [reasons]}}"""
    per_role: dict = defaultdict(lambda: defaultdict(set))
    calls: dict = defaultdict(int)
    fb: dict = defaultdict(list)
    for rid in run_ids:
        p = RUNS_DIR / rid / "usage.jsonl"
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("error"):
                continue
            cid, model = r.get("case_id") or "-", r.get("served_by") or r.get("model")
            per_role[r["role"]][model].add(cid)
            if not r.get("journal") and not r.get("cached"):
                calls[(r.get("provider"), model)] += 1
            if (r.get("chain_position") or 1) > 1 or r.get("overflow_reason"):
                why = f"{r['role']}/{r.get('purpose')}: {model} (link {r.get('chain_position')}): {r.get('overflow_reason')}"
                if why not in fb[cid]:
                    fb[cid].append(why)
    agent_models: dict = defaultdict(set)
    for model, cases in per_role.get("agent", {}).items():
        for c in cases:
            agent_models[c].add(model)
    for c, ms in agent_models.items():
        if len(ms) > 1:
            fb[c].append(f"agent restarted across models: {sorted(ms)}")
    return {role: {m: len(cs) for m, cs in sorted(d.items())} for role, d in per_role.items()} | {
        "calls": dict(sorted(calls.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1])))), "fallback_cases": dict(fb)}


def served_markdown(run_ids: list[str]) -> list[str]:
    s = served(run_ids)
    out = ["### Cases served per model", "", "| role | model | cases |", "| --- | --- | ---: |"]
    for role in ("extraction", "agent", "vlm", "judge"):
        for m, n in (s.get(role) or {}).items():
            out.append(f"| {role} | {m} | {n} |")
    out += ["", "### Calls per provider and model (live calls; journal/cache hits excluded)", "",
            "| provider | model | calls |", "| --- | --- | ---: |"]
    out += [f"| {p} | {m} | {n} |" for (p, m), n in s["calls"].items()]
    fbc = s["fallback_cases"]
    out += ["", f"### Fallback cases: {len(fbc)}", ""]
    out += [f"- {c}: " + "; ".join(r) for c, r in sorted(fbc.items())] or ["- none"]
    return out + [""]
