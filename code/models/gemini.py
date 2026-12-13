"""Gemini transport for models/client.py (official google-genai SDK).

The rest of the code speaks one canonical message format (system text; user/assistant turns
with text, tool_use and tool_result blocks; JSON-schema tools; JSON-schema structured output).
This module translates it to Gemini and back, so the agent never sees provider details:

* system -> system_instruction; assistant -> role "model"; tool_use -> function_call (id kept);
  tool_result -> function_response (name looked up from the matching tool_use).
* Each returned block carries the original Gemini part (`gemini_part`, JSON-safe) so thought
  signatures go back unchanged on the next turn, as Gemini requires for multi-turn tool use.
* `strict` tools -> function calling mode VALIDATED (schema-constrained calls, model may still
  answer in text); structured output -> response_mime_type json + response_json_schema.
* Schema adaptation (here, not in the agent): JSON-Schema forms Gemini rejects are rewritten,
  e.g. a nullable enum {"type": ["string","null"], "enum": [..., null]} becomes
  anyOf[{"type":"string","enum":[...]}, {"type":"null"}] when `nullable_style="anyOf"`.
* effort -> thinking_level; finish reasons -> stop_reason; model_version -> top-level model
  (the model that answered); usage -> input/output/cache-read token counts.
"""
from __future__ import annotations

import copy
import json
import os
import uuid
from typing import Optional

EFFORT_TO_LEVEL = {"low": "LOW", "medium": "MEDIUM", "high": "HIGH", "xhigh": "XHIGH", "max": "XHIGH"}
REFUSAL_REASONS = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "IMAGE_SAFETY", "RECITATION"}

# Plain-JSON models (probed 2026-12-13): Gemma on this API rejects thinking_level (400) and
# does not enforce response_json_schema (31B returned the JSON followed by a stray code fence).
# For these: no thinking config, the system text goes into the first user turn, the schema
# is also written into the prompt, and models/client.py parses leniently, validates and
# re-asks once. Function calling works on Gemma but is not used on it.
PLAIN_JSON_PREFIXES = ("gemma-",)


def plain_json(model: str) -> bool:
    return (model or "").split("/")[-1].startswith(PLAIN_JSON_PREFIXES)


# Set by the smoke probe (tests/analysis/gemini_probe.py) if the API rejects type-array nullables.
NULLABLE_STYLE = os.environ.get("GEMINI_NULLABLE_STYLE", "anyOf")


def adapt_schema(schema, style: str = NULLABLE_STYLE):
    """Rewrite JSON Schema into the subset Gemini accepts. Pure function, unit-tested."""
    if isinstance(schema, list):
        return [adapt_schema(s, style) for s in schema]
    if not isinstance(schema, dict):
        return schema
    s = {k: adapt_schema(v, style) for k, v in schema.items() if k not in ("strict",)}
    t = s.get("type")
    if isinstance(t, list) and "null" in t and style == "anyOf":
        base = [x for x in t if x != "null"]
        inner = {k: v for k, v in s.items() if k not in ("type", "enum", "description")}
        branch = dict(inner, type=base[0] if len(base) == 1 else base)
        if "enum" in s:
            vals = [v for v in s["enum"] if v is not None]
            if vals:
                branch["enum"] = vals
        out = {"anyOf": [branch, {"type": "null"}]}
        if "description" in s:
            out["description"] = s["description"]
        return out
    return s


def _part(types, block: dict):
    if "gemini_part" in block:
        return types.Part.model_validate(block["gemini_part"])
    if block.get("type") == "text":
        return types.Part(text=block["text"])
    if block.get("type") == "tool_use":
        return types.Part(function_call=types.FunctionCall(id=block["id"], name=block["name"], args=block.get("input") or {}))
    raise ValueError(f"cannot send block type {block.get('type')!r} to Gemini")


def to_gemini(req: dict, types) -> tuple[str, list, object]:
    """(model, contents, config) for client.models.generate_content."""
    names: dict[str, str] = {}
    contents = []
    for m in req["messages"]:
        role = "model" if m["role"] == "assistant" else "user"
        c = m["content"]
        if isinstance(c, str):
            parts = [types.Part(text=c)]
        else:
            parts = []
            for b in c:
                if b.get("type") == "tool_use":
                    names[b["id"]] = b["name"]
                if b.get("type") == "tool_result":
                    content = b.get("content")
                    if isinstance(content, list):
                        content = "".join(x.get("text", "") for x in content if isinstance(x, dict))
                    key = "error" if b.get("is_error") else "result"
                    parts.append(types.Part(function_response=types.FunctionResponse(
                        id=b["tool_use_id"], name=names.get(b["tool_use_id"], "unknown_tool"),
                        response={key: content})))
                elif b.get("type") in ("thinking", "redacted_thinking"):
                    continue
                else:
                    parts.append(_part(types, b))
        if parts:
            contents.append(types.Content(role=role, parts=parts))
    system = req.get("system")
    if isinstance(system, list):
        system = "\n\n".join(x.get("text", "") for x in system)
    oc = req.get("output_config") or {}
    plain = plain_json(req["model"])
    if plain:
        lead = "## Instructions\n" + (system or "")
        if oc.get("format"):
            lead += ("\n\n## Output\nReply with one JSON object only (no prose, no code fences) that "
                     "matches this JSON Schema:\n" + json.dumps(adapt_schema(oc["format"]["schema"]),
                                                                separators=(",", ":")))
        if contents and contents[0].role == "user":
            contents[0] = types.Content(role="user", parts=[types.Part(text=lead + "\n\n")] + list(contents[0].parts))
        else:
            contents.insert(0, types.Content(role="user", parts=[types.Part(text=lead)]))
        system = None
    cfg: dict = {"system_instruction": system or None, "max_output_tokens": req.get("max_tokens")}
    if oc.get("effort") and not plain:
        cfg["thinking_config"] = types.ThinkingConfig(thinking_level=EFFORT_TO_LEVEL[oc["effort"]])
    if oc.get("format"):
        cfg["response_mime_type"] = "application/json"
        cfg["response_json_schema"] = adapt_schema(oc["format"]["schema"])
    if req.get("tools"):
        decls = [types.FunctionDeclaration(name=t["name"], description=t.get("description", ""),
                                           parameters_json_schema=adapt_schema(t["input_schema"]))
                 for t in req["tools"]]
        cfg["tools"] = [types.Tool(function_declarations=decls)]
        strict = all(t.get("strict") for t in req["tools"])
        mode = os.environ.get("GEMINI_FUNCTION_MODE") or ("VALIDATED" if strict else "AUTO")
        cfg["tool_config"] = types.ToolConfig(function_calling_config=types.FunctionCallingConfig(mode=mode))
        cfg["automatic_function_calling"] = types.AutomaticFunctionCallingConfig(disable=True)
    return req["model"], contents, types.GenerateContentConfig(**{k: v for k, v in cfg.items() if v is not None})


def from_gemini(resp, requested_model: str) -> dict:
    """Canonical response dict from a GenerateContentResponse."""
    cand = (resp.candidates or [None])[0]
    blocks: list[dict] = []
    finish = None
    if cand is not None:
        finish = str(getattr(cand.finish_reason, "name", cand.finish_reason) or "")
        for p in (cand.content.parts if cand.content and cand.content.parts else []):
            raw = p.model_dump(mode="json", exclude_none=True)
            if p.function_call is not None:
                fc = p.function_call
                blocks.append({"type": "tool_use", "id": fc.id or f"call_{uuid.uuid4().hex[:12]}",
                               "name": fc.name, "input": dict(fc.args or {}), "gemini_part": raw})
            elif p.thought:
                blocks.append({"type": "thinking", "thinking": "", "gemini_part": raw})
            elif p.text is not None:
                blocks.append({"type": "text", "text": p.text, "gemini_part": raw})
    for b in blocks:  # an id the model left empty must match on replay
        if b["type"] == "tool_use" and "function_call" in b["gemini_part"]:
            b["gemini_part"]["function_call"]["id"] = b["id"]
    if any(b["type"] == "tool_use" for b in blocks):
        stop = "tool_use"
    elif finish in REFUSAL_REASONS or (cand is None and getattr(resp, "prompt_feedback", None)):
        stop = "refusal"
    elif finish == "MAX_TOKENS":
        stop = "max_tokens"
    else:
        stop = "end_turn"
    u = resp.usage_metadata
    cached = (u.cached_content_token_count or 0) if u else 0
    usage = {"input_tokens": ((u.prompt_token_count or 0) - cached) if u else 0,
             "output_tokens": ((u.candidates_token_count or 0) + (u.thoughts_token_count or 0)) if u else 0,
             "thinking_tokens": (u.thoughts_token_count or 0) if u else 0,
             "cache_read_input_tokens": cached, "cache_creation_input_tokens": 0}
    # model_version names the model that answered (e.g. after a deprecation reroute)
    return {"model": getattr(resp, "model_version", None) or requested_model, "content": blocks,
            "stop_reason": stop, "finish_reason": finish, "usage": usage}


def gemini_transport():
    from google import genai
    from google.genai import types

    from config.settings import load_env
    load_env()
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    # The SDK retries transient 5xx/408 itself; 429 is left to models/ratelimit.py, which reads
    # the quota type (per minute vs per day) and the server's retryDelay.
    client = genai.Client(api_key=key, http_options=types.HttpOptions(
        timeout=300_000, retry_options=types.HttpRetryOptions(
            attempts=4, initial_delay=2.0, max_delay=30.0, http_status_codes=[408, 500, 502, 503, 504])))

    def send(req: dict) -> dict:
        model, contents, config = to_gemini(copy.deepcopy(req), types)
        resp = client.models.generate_content(model=model, contents=contents, config=config)
        return from_gemini(resp, model)
    return send


def strip_provider_fields(block: dict) -> dict:
    return {k: v for k, v in block.items() if k != "gemini_part"}


def model_version_family(model: Optional[str]) -> str:
    return (model or "").split("-")[0]
