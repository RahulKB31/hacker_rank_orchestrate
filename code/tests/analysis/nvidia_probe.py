"""Live capability probe for OpenAI-compatible Chat Completions providers: NVIDIA (default),
Groq and OpenRouter (--provider). Tiny prompts; prints one JSON line per model; never the key.

Checks: system prompt, strict JSON-schema structured output with a nullable enum
(response_format json_schema), parallel function calling (two tools, one turn) with a strict
nullable-enum tool, image input (a generated 8x8 PNG), Responses API availability, and any
rate-limit headers.

  .venv/bin/python -I code/tests/analysis/nvidia_probe.py [--provider nvidia|groq|openrouter] MODEL ...

Groq takes max_completion_tokens (not max_tokens), temperature 0.2, top_p 1 and, on reasoning
models, reasoning_effort; the probe sends what the provider expects (PROVIDERS below).
"""
from __future__ import annotations

import base64
import json
import os
import struct
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from config.settings import load_env  # noqa: E402

PROVIDERS = {
    "nvidia": {"base": "https://integrate.api.nvidia.com/v1", "key": "NVIDIA_API_KEY", "max": "max_tokens", "extra": {}},
    "groq": {"base": "https://api.groq.com/openai/v1", "key": "GROQ_API_KEY", "max": "max_completion_tokens",
             "extra": {"temperature": 0.2, "top_p": 1}},
    "openrouter": {"base": "https://openrouter.ai/api/v1", "key": "OPENROUTER_API_KEY", "max": "max_tokens", "extra": {}},
}
BASE = PROVIDERS["nvidia"]["base"]
PROV = PROVIDERS["nvidia"]
NULLABLE = {"type": "object", "additionalProperties": False, "required": ["color", "size", "note"],
            "properties": {"color": {"type": ["string", "null"], "enum": ["red", "blue", None]},
                           "size": {"type": "string", "enum": ["S", "M"]},
                           "note": {"type": ["string", "null"]}}}


def png(rgb=(220, 20, 20), n=8) -> str:
    raw = b"".join(b"\x00" + bytes(rgb) * n for _ in range(n))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(data).decode()


def ok_obj(o) -> bool:
    return (isinstance(o, dict) and set(o) == {"color", "size", "note"} and o["color"] in ("red", "blue", None)
            and o["size"] in ("S", "M") and (o["note"] is None or isinstance(o["note"], str)))


def parse(text):
    try:
        return json.loads(text)
    except (TypeError, json.JSONDecodeError):
        i, j = (text or "").find("{"), (text or "").rfind("}")
        try:
            return json.loads(text[i:j + 1]) if i >= 0 else None
        except json.JSONDecodeError:
            return None


def probe(c, model: str) -> dict:
    out: dict = {"model": model}

    def run(name, **kw):
        t0 = time.monotonic()
        try:
            kw = {**PROV["extra"], **kw}
            kw[PROV["max"]] = kw.pop("max_tokens", 1500)
            raw = c.chat.completions.with_raw_response.create(model=model, **kw)
            r = raw.parse()
            out.setdefault("rate_headers", {k: v for k, v in raw.headers.items()
                                            if any(s in k.lower() for s in ("ratelimit", "rate-limit", "retry"))})
            prov = getattr(r, "provider", None) or (r.model_extra or {}).get("provider")
            if prov:
                out.setdefault("upstream_provider", prov)
            out.setdefault("served_by", r.model)
            return r, round(time.monotonic() - t0, 1)
        except Exception as e:  # noqa: BLE001
            out[name] = {"ok": False, "error": f"{type(e).__name__}: {getattr(e, 'status_code', '')} {str(e)[:160]}"}
            return None, None

    r, dt = run("system", messages=[{"role": "system", "content": "Your name is Zed. Answer with your name only."},
                                    {"role": "user", "content": "What is your name?"}])
    if r:
        t = (r.choices[0].message.content or "")
        out["system"] = {"ok": "zed" in t.lower(), "text": t[-60:], "s": dt}
    r, dt = run("structured", messages=[{"role": "user", "content": "Size small; colour unknown, so null; no note."}],
                response_format={"type": "json_schema", "json_schema": {"name": "out", "schema": NULLABLE, "strict": True}})
    if r:
        t = r.choices[0].message.content or ""
        o = parse(t)
        out["structured"] = {"ok": ok_obj(o), "clean_json": parse(t) is not None and t.strip().startswith("{"),
                             "value": o, "s": dt}
    tools = [{"type": "function", "function": {"name": "pick", "description": "Record a pick for a city.", "strict": True,
                                               "parameters": {**NULLABLE, "required": ["city", "color", "size", "note"],
                                                              "properties": {"city": {"type": "string"}, **NULLABLE["properties"]}}}},
             {"type": "function", "function": {"name": "get_time", "description": "Local time in a city.",
                                               "parameters": {"type": "object", "properties": {"city": {"type": "string"}},
                                                              "required": ["city"], "additionalProperties": False}}}]
    r, dt = run("tools", messages=[{"role": "user", "content": "In ONE turn, call get_time for Paris and for Tokyo, and "
                                    "call pick for Paris with size M, colour blue, note null. Make all three calls now."}],
                tools=tools, tool_choice="auto", parallel_tool_calls=True)
    if r:
        calls = r.choices[0].message.tool_calls or []
        parsed = [(x.function.name, parse(x.function.arguments)) for x in calls]
        picks = [a for n, a in parsed if n == "pick"]
        out["tools"] = {"ok": len(calls) >= 3 and all(a is not None for _, a in parsed)
                        and all(ok_obj({k: v for k, v in (p or {}).items() if k != "city"}) for p in picks) and bool(picks),
                        "n_calls": len(calls), "names": [n for n, _ in parsed], "pick_args": picks[:1],
                        "finish": r.choices[0].finish_reason, "s": dt}
    r, dt = run("image", messages=[{"role": "user", "content": [
        {"type": "text", "text": "What single colour fills this image? One word."},
        {"type": "image_url", "image_url": {"url": png()}}]}], max_tokens=600)
    if r:
        t = r.choices[0].message.content or ""
        out["image"] = {"ok": "red" in t.lower(), "text": t[-40:], "s": dt}
    if r is not None or "system" in out:
        u = getattr(r, "usage", None)
        out["usage_sample"] = u.model_dump() if u else None
    return out


def main() -> None:
    global PROV
    load_env()
    import openai
    args = sys.argv[1:]
    if args[:1] == ["--provider"]:
        PROV = PROVIDERS[args[1]]
        args = args[2:]
    c = openai.OpenAI(base_url=PROV["base"], api_key=os.environ[PROV["key"]], max_retries=1, timeout=180)
    sys.argv = [sys.argv[0]] + args
    if sys.argv[1:2] == ["--responses"]:
        try:
            c.responses.create(model=sys.argv[2], input="Say ok.", max_output_tokens=16)
            print(json.dumps({"responses_api": True}))
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"responses_api": False, "error": f"{type(e).__name__}: {getattr(e, 'status_code', '')}"}))
        return
    for m in sys.argv[1:]:
        print(json.dumps(probe(c, m), default=str), flush=True)


if __name__ == "__main__":
    main()
