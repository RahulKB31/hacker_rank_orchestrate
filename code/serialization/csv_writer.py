"""The one writer of output CSVs (CLAUDE.md rule 7).

Header is read from the published `dataset/output.csv`. `_json` cells are compact JSON
arrays; LF line endings; UTF-8; rows in request order. Writes are atomic (temp + rename).
"""
from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
from typing import Iterable

from config.settings import dataset_dir

JSON_COLUMNS = ("allocations_json", "decision_metrics_json", "creative_recommendations_json",
                "comparisons_json", "evidence_refs_json")


def header() -> list[str]:
    with open(dataset_dir() / "output.csv", encoding="utf-8", newline="") as f:
        return next(csv.reader(f))


def to_cells(row: dict) -> dict[str, str]:
    """Serialize one plan row: JSON columns compact, numbers as plain decimals."""
    out = {}
    for col in header():
        v = row[col]
        if col in JSON_COLUMNS:
            if not isinstance(v, list):
                raise TypeError(f"{col} must be a list")
            out[col] = json.dumps(v, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        elif col == "unallocated_budget_usd":
            out[col] = _num(v)
        else:
            out[col] = "" if v is None else str(v)
    return out


def _num(v) -> str:
    f = float(v)
    return str(int(f)) if f == int(f) else repr(round(f, 2))


def render(rows: Iterable[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=header(), lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    w.writeheader()
    for r in rows:
        w.writerow(to_cells(r))
    return buf.getvalue()


def write(rows: Iterable[dict], out: Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(render(rows), encoding="utf-8", newline="")
    os.replace(tmp, out)
    return out
