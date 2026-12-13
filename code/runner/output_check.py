"""Check a generated output.csv against the output contract (read-only; never edits the file).

  .venv/bin/python code/runner/output_check.py [output.csv]

Checks: exact header (dataset/output.csv), one parsed record per scored request, case IDs equal to
marketing_requests.csv (same set, no duplicates), UTF-8, LF line endings (no CR), every `_json`
cell a compact single-line JSON array of objects, unallocated_budget_usd numeric.
"""
from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.settings import REPO_ROOT, dataset_dir  # noqa: E402


def check(path: Path) -> list[str]:
    problems: list[str] = []
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        return [f"not UTF-8: {e}"]
    if b"\r" in raw:
        problems.append("CR characters found (line endings must be LF)")
    header = (dataset_dir() / "output.csv").read_text(encoding="utf-8").splitlines()[0]
    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows or ",".join(rows[0]) != header:
        problems.append(f"header differs from dataset/output.csv: {rows[0] if rows else None}")
    cols = rows[0] if rows else []
    recs = [dict(zip(cols, r)) for r in rows[1:]]
    with open(dataset_dir() / "marketing_requests.csv", encoding="utf-8", newline="") as fh:
        scored = [r["case_id"] for r in csv.DictReader(fh)]
    ids = [r.get("case_id") for r in recs]
    if len(recs) != len(scored):
        problems.append(f"{len(recs)} records, {len(scored)} scored requests")
    if len(set(ids)) != len(ids):
        problems.append("duplicate case_id")
    if set(ids) != set(scored):
        problems.append(f"case_id mismatch: missing {sorted(set(scored) - set(ids))[:5]}, extra {sorted(set(ids) - set(scored))[:5]}")
    for n, r in enumerate(rows[1:], 2):
        if len(r) != len(cols):
            problems.append(f"record {n}: {len(r)} fields")
            continue
        rec = dict(zip(cols, r))
        for c in cols:
            if not c.endswith("_json"):
                continue
            v = rec[c]
            try:
                obj = json.loads(v)
            except json.JSONDecodeError:
                problems.append(f"{rec['case_id']}.{c}: not JSON")
                continue
            if not isinstance(obj, list) or not all(isinstance(x, dict) for x in obj):
                problems.append(f"{rec['case_id']}.{c}: not an array of objects")
            if "\n" in v or v != json.dumps(obj, ensure_ascii=False, separators=(",", ":")):
                problems.append(f"{rec['case_id']}.{c}: not compact single-line JSON")
        try:
            float(rec["unallocated_budget_usd"])
        except ValueError:
            problems.append(f"{rec['case_id']}.unallocated_budget_usd: not a number")
    return problems


def main(argv: list[str]) -> int:
    path = Path(argv[0]) if argv else REPO_ROOT / "output.csv"
    probs = check(path)
    for p in probs[:50]:
        print(p)
    n = sum(1 for _ in csv.reader(io.StringIO(path.read_text(encoding="utf-8"), newline=""))) - 1
    print(f"{path}: {'FAIL' if probs else 'ok'} ({n} records, {len(probs)} problems)")
    return 1 if probs else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
