"""Fact placeholders: the only way a number, date or window reaches narrative text.

The LLM writes `[[key]]` where a value belongs. Code builds the registry from the
snapshot, facts, plan and comparisons, and renders each placeholder. LLM text may not
contain digits except inside a placeholder or a record ID (`ad_05`, `scope_40`, ...).

Key grammar (all values come from code):
  budget, allocated, unallocated, as_of, limit, secondary, objective
  <ad>@<scope>.{spend,outcomes,primary,rate,num,den,alloc,ad_cap,settles_on}
  <scope>.{cap,region}
  <comparison>/<arm>.{spend,outcomes,primary,rate,num,den}
  test.{cost,available,per_arm,affordable_per_arm,shortfall,result_on}
  <segment>.window
"""
from __future__ import annotations

import re
from datetime import date
from fractions import Fraction
from typing import Optional

from core import stats
from core.snapshot import Snapshot

PLACEHOLDER = re.compile(r"\[\[([A-Za-z0-9_@./:\-]+)\]\]")
RECORD_ID = re.compile(r"\b[a-z][a-z-]*_\d+(?=\b|_)")  # an ID, also inside a label such as ad_13_new_opening
DIGIT = re.compile(r"\d")
NUMBER_TOKEN = re.compile(r"[\w$%:.,\-–]*\d[\w$%:.,\-–]*")


class RenderError(ValueError):
    pass


def usd(x) -> Optional[str]:
    if x is None:
        return None
    f = float(x)
    return f"${f:,.0f}" if abs(f - round(f)) < 1e-9 else f"${f:,.2f}"


def pct(x) -> Optional[str]:
    if x is None:
        return None
    f = round(float(x), 2)
    return f"{f:g}%"


def count(x) -> Optional[str]:
    return None if x is None else f"{int(x):,}"


def day(iso: Optional[str]) -> Optional[str]:
    if not iso:
        return None
    d = date.fromisoformat(iso[:10])
    return f"{d.strftime('%b')} {d.day}"


def window(start_s, end_s) -> str:
    def mmss(s):
        s = int(float(s))
        return f"{s // 60:02d}:{s % 60:02d}"
    return f"{mmss(start_s)}–{mmss(end_s)}"


def primary_display(name: str, value) -> Optional[str]:
    if value is None:
        return None
    return count(value) if name == "max_confirmed_outcomes" else usd(value)


class Registry:
    """key -> display string (None = the value is not available, so it may not be cited)."""

    def __init__(self) -> None:
        self.values: dict[str, Optional[str]] = {}

    def put(self, key: str, value: Optional[str]) -> None:
        self.values[key] = value

    def keys(self) -> list[str]:
        return sorted(k for k, v in self.values.items() if v is not None)

    def numbers(self) -> set[str]:
        """Every number token any rendered value can contain (for the numbers gate)."""
        out: set[str] = set()
        for v in self.values.values():
            if v:
                out.update(numbers_in(v))
        return out

    def render(self, text: str) -> str:
        def sub(m):
            k = m.group(1)
            if k not in self.values:
                raise RenderError(f"unknown placeholder [[{k}]]")
            v = self.values[k]
            if v is None:
                raise RenderError(f"[[{k}]] has no value at the cutoff (pending or unavailable)")
            return v
        return PLACEHOLDER.sub(sub, text)


def numbers_in(text: str) -> set[str]:
    """Number tokens in rendered text, ignoring record IDs. '1,234.50' -> '1234.5'."""
    t = RECORD_ID.sub(" ", text)
    out = set()
    for tok in re.findall(r"\d[\d,]*(?:\.\d+)?", t):
        try:
            out.add(_canon(tok))
        except ValueError:
            continue
    return out


def _canon(tok: str) -> str:
    f = float(tok.replace(",", ""))
    return f"{f:g}"


def check_llm_text(text: str) -> list[str]:
    """Problems with LLM-written text before rendering: typed digits outside placeholders/IDs."""
    stripped = RECORD_ID.sub(" ", PLACEHOLDER.sub(" ", text))
    if not DIGIT.search(stripped):
        return []
    # name the offending tokens with a little context, so a repair can fix exactly those
    hits = []
    for m in NUMBER_TOKEN.finditer(stripped):
        a, b = max(0, m.start() - 25), min(len(stripped), m.end() + 15)
        hits.append(f"{m.group(0)!r} in …{stripped[a:b].strip()}…")
        if len(hits) == 3:
            break
    return [f"typed number(s) {'; '.join(hits)}: replace each with a [[placeholder]] from the tools, or say it "
            "in words without digits (e.g. 'the opening seconds', 'the first segment')"]


def build_registry(snap: Snapshot, plan, comparisons: dict, test: Optional[dict] = None) -> Registry:
    r = snap.request
    reg = Registry()
    alloc = plan.allocation_map()
    reg.put("budget", usd(r.budget_usd))
    reg.put("allocated", usd(sum(alloc.values())))
    reg.put("unallocated", usd(plan.unallocated_usd))
    reg.put("as_of", day(snap.as_of))
    reg.put("limit", pct(r.secondary_limit_pct))
    reg.put("secondary", r.secondary_metric.replace("_", " "))
    reg.put("objective", r.objective.replace("_", " "))
    for sid, sc in snap.scopes.items():
        reg.put(f"{sid}.cap", usd(sc.max_spend_usd))
        reg.put(f"{sid}.region", sc.region)
    for f in plan.facts:
        if f.side != "client":
            continue
        k = f"{f.ad_id}@{f.scope_id}"
        reg.put(f"{k}.spend", usd(f.spend))
        reg.put(f"{k}.outcomes", count(f.outcomes))
        reg.put(f"{k}.primary", primary_display(f.primary.name, f.primary.value))
        reg.put(f"{k}.rate", pct(f.secondary.value))
        reg.put(f"{k}.num", count(f.secondary.numerator))
        reg.put(f"{k}.den", count(f.secondary.denominator))
        reg.put(f"{k}.alloc", usd(alloc.get(f.key, 0)))
        reg.put(f"{k}.ad_cap", usd(f.ad_cap))
        reg.put(f"{k}.settles_on", day(f.m.settles_on or f.secondary.settles_on))
    for cid, res in comparisons.items():
        for a in res.arms:
            k = f"{cid}/{a.arm_id}"
            reg.put(f"{k}.spend", usd(a.m.spend))
            reg.put(f"{k}.outcomes", count(a.m.outcomes))
            reg.put(f"{k}.primary", primary_display(a.m.primary.name, a.m.primary.value))
            reg.put(f"{k}.rate", pct(a.m.secondary.value))
            reg.put(f"{k}.num", count(a.m.secondary.numerator))
            reg.put(f"{k}.den", count(a.m.secondary.denominator))
    for seg in snap.segments:
        reg.put(f"{seg.source_id}.window", window(seg.segment_start_ms / 1000, seg.segment_end_ms / 1000))
    if test:
        reg.put("test.cost", usd(test.get("estimated_cost_usd")))
        reg.put("test.available", usd(test.get("available_for_test_usd")))
        reg.put("test.per_arm", usd(test.get("price_per_arm_usd")))
        reg.put("test.affordable_per_arm", usd(test.get("affordable_per_arm_usd")))
        reg.put("test.shortfall", usd(test.get("shortfall_usd")))
        reg.put("test.result_on", day(test.get("expected_result_on")))
    return reg


def frac_display(x: Optional[Fraction]) -> Optional[float]:
    return stats.display(x)
