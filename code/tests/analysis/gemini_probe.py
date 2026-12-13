"""Live probe: structured output and function calling with nullable enums on the routed
Gemini models, through the production adapter. Tiny prompts; usage logged to runs/probe-*/.

  .venv/bin/python -I code/tests/analysis/gemini_probe.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from config.settings import model_for  # noqa: E402
from models.client import LLMClient  # noqa: E402

NULLABLE = {"type": "object", "additionalProperties": False, "required": ["color", "size", "note"],
            "properties": {"color": {"type": ["string", "null"], "enum": ["red", "blue", None]},
                           "size": {"type": "string", "enum": ["S", "M"]},
                           "note": {"type": ["string", "null"]}}}
TOOL = {"name": "pick", "description": "Record the pick.", "strict": True, "input_schema": NULLABLE}


def check(obj) -> bool:
    return (isinstance(obj, dict) and set(obj) == {"color", "size", "note"} and obj["color"] in ("red", "blue", None)
            and obj["size"] in ("S", "M") and (obj["note"] is None or isinstance(obj["note"], str)))


def run(role: str, style: str) -> dict:
    os.environ["GEMINI_NULLABLE_STYLE"] = style
    import importlib

    import models.gemini as g
    importlib.reload(g)
    _, model = model_for(role)
    c = LLMClient(role, run_id=f"probe-{style}", cache=False, max_attempts=1)
    out = {"model": model, "style": style}
    try:
        r = c.call(system="Answer with the schema.", max_tokens=2000, effort="low", schema=NULLABLE,
                   messages=[{"role": "user", "content": "Size small; colour unknown, so null; no note."}],
                   purpose="probe_structured")
        obj = c.json_of(r)
        out["structured"] = {"ok": check(obj), "value": obj, "served_by": r.get("model")}
    except Exception as e:  # noqa: BLE001
        out["structured"] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}
    try:
        r = c.call(system="Use the tool.", max_tokens=2000, effort="low", tools=[TOOL],
                   messages=[{"role": "user", "content": "Call pick: size M, colour blue, note null."}],
                   purpose="probe_tools")
        calls = [b for b in r["content"] if b["type"] == "tool_use"]
        out["tools"] = {"ok": bool(calls) and all(check(b["input"]) for b in calls),
                        "calls": [(b["name"], b["input"]) for b in calls], "served_by": r.get("model"),
                        "stop_reason": r.get("stop_reason")}
    except Exception as e:  # noqa: BLE001
        out["tools"] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}
    return out


if __name__ == "__main__":
    for style in ("native", "anyOf"):
        for role in ("extraction", "agent"):
            print(json.dumps(run(role, style)))
