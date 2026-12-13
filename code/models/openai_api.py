"""OpenAI transport for models/client.py (official openai SDK, Responses API).

Same canonical format as models/gemini.py (system text; user/assistant turns with text,
tool_use and tool_result blocks; JSON-schema tools; JSON-schema structured output):

* system -> instructions; tool_use -> function_call item (call_id kept); tool_result ->
  function_call_output item. Stateless (store=False): reasoning items come back with
  encrypted_content and are replayed unchanged, as OpenAI requires for multi-turn tool use.
  Each returned block carries its original output item (`openai_item`) for that replay.
* Strict mode: tools with strict=True and structured output use OpenAI strict schemas.
  Schema adaptation is done here, not in the agent: every object gets
  additionalProperties=false and lists all its properties as required (a property that was
  optional becomes nullable); nullable enums keep "null" in both type and enum.
* effort -> reasoning.effort; status/incomplete_details/refusal -> stop_reason; response.model
  (the snapshot that answered) -> top-level model; usage -> input (uncached), cache-read,
  cache-write, output (reasoning included) and reasoning token counts.
* Rate-limit headers (x-ratelimit-*) are attached as `ratelimit` (no secrets in them).
"""
from __future__ import annotations

import copy
import json
from typing import Optional


def adapt_schema(schema):
    """OpenAI strict-mode schema. Pure function, unit-tested."""
    if isinstance(schema, list):
        return [adapt_schema(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    s = {k: adapt_schema(v) for k, v in schema.items() if k != "strict"}
    if s.get("type") == "object" or "properties" in s:
        props = s.get("properties", {})
        req = set(s.get("required", []))
        for k, v in list(props.items()):
            if k not in req:  # strict mode needs every key required: optional -> nullable
                props[k] = _nullable(v)
        s["properties"] = props
        s["required"] = list(props)
        s["additionalProperties"] = False
    t = s.get("type")
    if isinstance(t, list) and "null" in t and "enum" in s and None not in s["enum"]:
        s["enum"] = list(s["enum"]) + [None]
    return s


def _nullable(v: dict) -> dict:
    t = v.get("type")
    if t is None:
        return {"anyOf": [v, {"type": "null"}]}
    if isinstance(t, list):
        types = t if "null" in t else t + ["null"]
    else:
        types = [t, "null"]
    out = dict(v, type=types)
    if "enum" in out and None not in out["enum"]:
        out["enum"] = list(out["enum"]) + [None]
    return out


def _tool_output(content) -> str:
    if isinstance(content, list):
        return "".join(x.get("text", "") for x in content if isinstance(x, dict))
    return "" if content is None else str(content)


def to_openai(req: dict) -> dict:
    """Keyword arguments for client.responses.create."""
    items: list = []
    for m in req["messages"]:
        c = m["content"]
        if isinstance(c, str):
            items.append({"role": m["role"], "content": c})
            continue
        if m["role"] == "assistant":
            for b in c:
                if "openai_item" in b:
                    items.append(b["openai_item"])
                elif b.get("type") == "text":
                    items.append({"role": "assistant", "content": b["text"]})
                elif b.get("type") == "tool_use":
                    items.append({"type": "function_call", "call_id": b["id"], "name": b["name"],
                                  "arguments": json.dumps(b.get("input") or {})})
            continue
        texts = []
        for b in c:
            if b.get("type") == "tool_result":
                out = _tool_output(b.get("content"))
                items.append({"type": "function_call_output", "call_id": b["tool_use_id"],
                              "output": ("ERROR: " + out) if b.get("is_error") else out})
            elif b.get("type") == "text":
                texts.append({"type": "input_text", "text": b["text"]})
        if texts:
            items.append({"role": "user", "content": texts})
    system = req.get("system")
    if isinstance(system, list):
        system = "\n\n".join(x.get("text", "") for x in system)
    kw: dict = {"model": req["model"], "input": items, "instructions": system or None,
                "max_output_tokens": req.get("max_tokens"), "store": False,
                "include": ["reasoning.encrypted_content"]}
    oc = req.get("output_config") or {}
    if oc.get("effort"):
        kw["reasoning"] = {"effort": oc["effort"]}
    if oc.get("format"):
        kw["text"] = {"format": {"type": "json_schema", "name": "output", "strict": True,
                                 "schema": adapt_schema(oc["format"]["schema"])}}
    if req.get("tools"):
        kw["tools"] = [{"type": "function", "name": t["name"], "description": t.get("description", ""),
                        "parameters": adapt_schema(t["input_schema"]) if t.get("strict") else t["input_schema"],
                        "strict": bool(t.get("strict"))} for t in req["tools"]]
        kw["parallel_tool_calls"] = True
    return {k: v for k, v in kw.items() if v is not None}


def from_openai(resp, requested_model: str, headers: Optional[dict] = None) -> dict:
    """Canonical response dict from a Responses API object (or its dict)."""
    r = resp if isinstance(resp, dict) else resp.model_dump(mode="json", exclude_none=True)
    blocks: list[dict] = []
    refused = False
    for item in r.get("output") or []:
        t = item.get("type")
        if t == "reasoning":
            summary = " ".join(s.get("text", "") for s in item.get("summary") or [])
            blocks.append({"type": "thinking", "thinking": summary, "openai_item": item})
        elif t == "function_call":
            try:
                args = json.loads(item.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            blocks.append({"type": "tool_use", "id": item["call_id"], "name": item["name"], "input": args,
                           "openai_item": item})
        elif t == "message":
            parts = item.get("content") or []
            refused = refused or any(p.get("type") == "refusal" for p in parts)
            text = "".join(p.get("text", "") for p in parts if p.get("type") == "output_text")
            blocks.append({"type": "text", "text": text, "openai_item": item})
    inc = (r.get("incomplete_details") or {}).get("reason")
    if any(b["type"] == "tool_use" for b in blocks):
        stop = "tool_use"
    elif refused or inc == "content_filter":
        stop = "refusal"
    elif inc == "max_output_tokens":
        stop = "max_tokens"
    else:
        stop = "end_turn"
    u = r.get("usage") or {}
    idet = u.get("input_tokens_details") or {}
    odet = u.get("output_tokens_details") or {}
    cached = idet.get("cached_tokens") or 0
    written = idet.get("cache_write_tokens") or 0
    usage = {"input_tokens": max(0, (u.get("input_tokens") or 0) - cached - written),
             "output_tokens": u.get("output_tokens") or 0,
             "thinking_tokens": odet.get("reasoning_tokens") or 0,
             "cache_read_input_tokens": cached, "cache_creation_input_tokens": written}
    out = {"model": r.get("model") or requested_model, "content": blocks, "stop_reason": stop,
           "finish_reason": r.get("status") + (f":{inc}" if inc else "") if r.get("status") else None,
           "usage": usage}
    if headers:
        rl = {k[len("x-ratelimit-"):]: v for k, v in headers.items() if k.lower().startswith("x-ratelimit-")}
        if rl:
            out["ratelimit"] = rl
    return out


def openai_transport():
    import openai

    from config.settings import load_env
    load_env()
    # The SDK retries 408/409/429/5xx with backoff (it honours retry-after on 429). Kept low:
    # models/client.py reads the 429 type (billing vs rate) and waits or pauses itself.
    client = openai.OpenAI(max_retries=2, timeout=600)

    def send(req: dict) -> dict:
        kw = to_openai(copy.deepcopy(req))
        raw = client.responses.with_raw_response.create(**kw)
        return from_openai(raw.parse(), req["model"], dict(raw.headers))
    return send


# -- Chat Completions mode (OpenAI-compatible providers, e.g. NVIDIA's integrate.api.nvidia.com) --
# NVIDIA documents only POST /v1/chat/completions, so provider "nvidia" uses this mode with the
# same canonical format, the same strict-schema adaptation and the same usage mapping.

NULL_STRINGS = ("None", "null", "NULL", "Null")

# Per-model reasoning switch for NVIDIA-hosted models (probe 2026-12-13): Nemotron 3.5 Lightning
# ignores reasoning_effort and can spend the whole output budget thinking (8000/8000 tokens, no
# answer); with chat_template_kwargs enable_thinking=False it returned valid extraction JSON in
# 4 s. Models not listed keep the provider default.
# Per-model chat-template switches (NVIDIA NIM). Super-120B keeps thinking on (off cut money-kind
# agreement 75% -> 20% on a 40-case A/B, 2026-12-13) but capped: uncapped, ~30% of extraction calls
# spent the whole max_tokens on reasoning. reasoning_budget is honoured by the endpoint (probe 2026-12-13).
CHAT_TEMPLATE_KWARGS = {"nvidia/nemotron-3.5-lightning-30b-a3b": {"enable_thinking": False},
                        "nvidia/nemotron-3.5-super-vl-120b-a12b": {"reasoning_budget": 6000}}


def to_chat(req: dict) -> dict:
    """Keyword arguments for client.chat.completions.create."""
    msgs: list = []
    system = req.get("system")
    if isinstance(system, list):
        system = "\n\n".join(x.get("text", "") for x in system)
    if system:
        msgs.append({"role": "system", "content": system})
    for m in req["messages"]:
        c = m["content"]
        if isinstance(c, str):
            msgs.append({"role": m["role"], "content": c})
            continue
        if m["role"] == "assistant":
            text = "".join(b.get("text", "") for b in c if b.get("type") == "text")
            calls = [{"id": b["id"], "type": "function",
                      "function": {"name": b["name"], "arguments": json.dumps(b.get("input") or {})}}
                     for b in c if b.get("type") == "tool_use"]
            msg: dict = {"role": "assistant", "content": text or None}
            if calls:
                msg["tool_calls"] = calls
            msgs.append(msg)
            continue
        texts = []
        for b in c:
            if b.get("type") == "tool_result":
                out = _tool_output(b.get("content"))
                msgs.append({"role": "tool", "tool_call_id": b["tool_use_id"],
                             "content": ("ERROR: " + out) if b.get("is_error") else out})
            elif b.get("type") == "text":
                texts.append(b["text"])
        if texts:
            msgs.append({"role": "user", "content": "\n\n".join(texts)})
    kw: dict = {"model": req["model"], "messages": msgs, "max_tokens": req.get("max_tokens")}
    if req["model"] in CHAT_TEMPLATE_KWARGS:
        kw["extra_body"] = {"chat_template_kwargs": dict(CHAT_TEMPLATE_KWARGS[req["model"]])}
    oc = req.get("output_config") or {}
    if oc.get("format"):
        kw["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "output", "strict": True, "schema": adapt_schema(oc["format"]["schema"])}}
    if req.get("tools"):
        kw["tools"] = [{"type": "function", "function": {
            "name": t["name"], "description": t.get("description", ""),
            "parameters": adapt_schema(t["input_schema"]) if t.get("strict") else t["input_schema"],
            "strict": bool(t.get("strict"))}} for t in req["tools"]]
        kw["tool_choice"] = "auto"
        kw["parallel_tool_calls"] = True
    return {k: v for k, v in kw.items() if v is not None}


def null_strings(value, schema: Optional[dict]):
    """Probe finding (2026-12-13): some NVIDIA-hosted models write the string "None" for a
    nullable non-enum string field in tool arguments. Turn such strings into null where the
    schema allows null. Returns (value, number of fields changed)."""
    if not isinstance(schema, dict):
        return value, 0
    if isinstance(value, dict):
        props = schema.get("properties", {})
        n = 0
        out = {}
        for k, v in value.items():
            out[k], d = null_strings(v, props.get(k))
            n += d
        return out, n
    if isinstance(value, list):
        n, out = 0, []
        for v in value:
            v2, d = null_strings(v, schema.get("items"))
            out.append(v2)
            n += d
        return out, n
    t = schema.get("type")
    nullable = (isinstance(t, list) and "null" in t) or any(s.get("type") == "null" for s in schema.get("anyOf", []))
    if nullable and isinstance(value, str) and value in NULL_STRINGS and value not in (schema.get("enum") or []):
        return None, 1
    return value, 0


def from_chat(resp, requested_model: str, headers: Optional[dict] = None, tools: Optional[list] = None) -> dict:
    r = resp if isinstance(resp, dict) else resp.model_dump(mode="json", exclude_none=True)
    ch = (r.get("choices") or [{}])[0]
    msg = ch.get("message") or {}
    blocks: list[dict] = []
    reasoning = msg.get("reasoning_content") or msg.get("reasoning")
    if reasoning:
        blocks.append({"type": "thinking", "thinking": ""})  # not replayed; length only in usage
    if msg.get("content"):
        blocks.append({"type": "text", "text": msg["content"]})
    schemas = {t["name"]: t.get("input_schema") for t in (tools or [])}
    fixed = 0
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") or {}
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {}
        args, n = null_strings(args, schemas.get(fn.get("name")))
        fixed += n
        blocks.append({"type": "tool_use", "id": tc.get("id") or f"call_{len(blocks)}", "name": fn.get("name"),
                       "input": args if isinstance(args, dict) else {}})
    fin = ch.get("finish_reason")
    if any(b["type"] == "tool_use" for b in blocks):
        stop = "tool_use"
    elif fin == "content_filter" or msg.get("refusal"):
        stop = "refusal"
    elif fin == "length":
        stop = "max_tokens"
    else:
        stop = "end_turn"
    u = r.get("usage") or {}
    pdet = u.get("prompt_tokens_details") or {}
    cdet = u.get("completion_tokens_details") or {}
    cached = pdet.get("cached_tokens") or 0
    usage = {"input_tokens": max(0, (u.get("prompt_tokens") or 0) - cached),
             "output_tokens": u.get("completion_tokens") or 0,
             "thinking_tokens": cdet.get("reasoning_tokens") or 0,
             "cache_read_input_tokens": cached, "cache_creation_input_tokens": 0}
    out = {"model": r.get("model") or requested_model, "content": blocks, "stop_reason": stop,
           "finish_reason": fin, "usage": usage}
    if fixed:
        out["null_strings_fixed"] = fixed
    if headers:
        rl = {k: v for k, v in headers.items() if "ratelimit" in k.lower() or "rate-limit" in k.lower()}
        if rl:
            out["ratelimit"] = rl
    return out


NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"


def nvidia_transport():
    import os

    import openai

    from config.settings import load_env
    load_env()
    client = openai.OpenAI(base_url=NVIDIA_BASE_URL, api_key=os.environ.get("NVIDIA_API_KEY"),
                           max_retries=2, timeout=600)

    def send(req: dict) -> dict:
        kw = to_chat(copy.deepcopy(req))
        raw = client.chat.completions.with_raw_response.create(**kw)
        return from_chat(raw.parse(), req["model"], dict(raw.headers), req.get("tools"))
    return send


# -- Groq and OpenRouter (Chat Completions mode; decision 2026-12-13) --------------------------
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def to_groq(req: dict) -> dict:
    """Groq: max_completion_tokens (not max_tokens), temperature 0.2, top_p 1, non-streaming;
    reasoning_effort (from output_config.effort, set per role by models/client.py) only on
    reasoning models, which are the only ones that accept it."""
    from config.settings import GROQ_REASONING_PREFIXES
    kw = to_chat(req)
    kw.pop("extra_body", None)  # NVIDIA chat-template switches do not apply
    kw["max_completion_tokens"] = kw.pop("max_tokens", None)
    kw["temperature"], kw["top_p"], kw["stream"] = 0.2, 1, False
    effort = (req.get("output_config") or {}).get("effort")
    if effort and req["model"].startswith(GROQ_REASONING_PREFIXES):
        kw["reasoning_effort"] = effort
    return {k: v for k, v in kw.items() if v is not None}


def to_openrouter(req: dict) -> dict:
    kw = to_chat(req)
    kw.pop("extra_body", None)
    return kw


def _chat_transport(base_url: str, key_env: str, build):
    import os

    import openai

    from config.settings import load_env
    load_env()
    client = openai.OpenAI(base_url=base_url, api_key=os.environ.get(key_env), max_retries=1, timeout=300)

    def send(req: dict) -> dict:
        kw = build(copy.deepcopy(req))
        raw = client.chat.completions.with_raw_response.create(**kw)
        parsed = raw.parse()
        out = from_chat(parsed, req["model"], dict(raw.headers), req.get("tools"))
        upstream = getattr(parsed, "provider", None) or (getattr(parsed, "model_extra", None) or {}).get("provider")
        if upstream:
            out["upstream_provider"] = upstream  # OpenRouter: which host served the request
        return out
    return send


def groq_transport():
    return _chat_transport(GROQ_BASE_URL, "GROQ_API_KEY", to_groq)


def openrouter_transport():
    return _chat_transport(OPENROUTER_BASE_URL, "OPENROUTER_API_KEY", to_openrouter)
