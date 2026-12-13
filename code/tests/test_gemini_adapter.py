"""Gemini adapter: schema adaptation, request/response translation with real SDK types."""
import json

import pytest
from google.genai import types

from models import gemini as G
from models.client import cost_usd, price_meta

pytestmark = pytest.mark.fast


def test_adapt_schema_nullable_enum_to_anyof():
    s = {"type": "object", "additionalProperties": False, "required": ["a"],
         "properties": {"a": {"type": ["string", "null"], "enum": ["x", "y", None]},
                        "b": {"type": ["string", "null"]}, "c": {"type": "string", "enum": ["p"]}}}
    out = G.adapt_schema(s, "anyOf")
    assert out["properties"]["a"] == {"anyOf": [{"type": "string", "enum": ["x", "y"]}, {"type": "null"}]}
    assert out["properties"]["b"] == {"anyOf": [{"type": "string"}, {"type": "null"}]}
    assert out["properties"]["c"] == {"type": "string", "enum": ["p"]}
    assert G.adapt_schema(s, "native") == s  # passthrough style keeps the JSON-Schema form


def test_strict_flag_removed_and_tools_become_validated_function_declarations():
    req = {"model": "gemini-4-carbon", "max_tokens": 100, "system": [{"type": "text", "text": "sys"}],
           "messages": [{"role": "user", "content": "hi"}],
           "tools": [{"name": "t", "description": "d", "strict": True,
                      "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}}],
           "output_config": {"effort": "medium"}}
    model, contents, cfg = G.to_gemini(req, types)
    assert model == "gemini-4-carbon" and cfg.system_instruction == "sys"
    assert cfg.tool_config.function_calling_config.mode == "VALIDATED"
    assert cfg.thinking_config.thinking_level == "MEDIUM"
    assert cfg.automatic_function_calling.disable is True
    assert "strict" not in json.dumps(cfg.tools[0].function_declarations[0].parameters_json_schema)


def _resp(parts, finish="STOP", version="gemini-4-carbon-001"):
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=parts), finish_reason=finish)],
        model_version=version,
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=1000, cached_content_token_count=400, candidates_token_count=50, thoughts_token_count=150))


def test_function_call_round_trip_keeps_thought_signature_and_ids():
    sig = b"\x01\x02signature"
    r = _resp([types.Part(function_call=types.FunctionCall(name="get_brief", args={}), thought_signature=sig),
               types.Part(text="ok")])
    out = G.from_gemini(r, "gemini-4-carbon")
    assert out["stop_reason"] == "tool_use" and out["model"] == "gemini-4-carbon-001"
    assert out["usage"] == {"input_tokens": 600, "output_tokens": 200, "thinking_tokens": 150,
                            "cache_read_input_tokens": 400, "cache_creation_input_tokens": 0}
    use = out["content"][0]
    json.dumps(out)  # cacheable / traceable
    msgs = [{"role": "user", "content": "go"}, {"role": "assistant", "content": out["content"]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": use["id"], "content": '{"x":1}'}]}]
    _, contents, _ = G.to_gemini({"model": "m", "max_tokens": 5, "messages": msgs}, types)
    fc_part = contents[1].parts[0]
    assert fc_part.thought_signature == sig and fc_part.function_call.id == use["id"]
    fr = contents[2].parts[0].function_response
    assert fr.name == "get_brief" and fr.id == use["id"] and fr.response == {"result": '{"x":1}'}


def test_refusal_and_max_tokens_map_to_stop_reasons():
    assert G.from_gemini(_resp([types.Part(text="")], "SAFETY"), "m")["stop_reason"] == "refusal"
    assert G.from_gemini(_resp([types.Part(text="x")], "MAX_TOKENS"), "m")["stop_reason"] == "max_tokens"


def test_gemini_prices_have_source_and_date_and_match_versions():
    assert price_meta("gemini-3.8-flash")["price_date"] == "2026-12-13"
    assert "pricing" in price_meta("gemini-4-carbon")["price_source"]
    u = {"input_tokens": 1_000_000, "output_tokens": 1_000_000, "cache_read_input_tokens": 1_000_000}
    assert cost_usd("gemini-4-carbon-001", u) == pytest.approx(4 + 20 + 0.2)
    assert cost_usd("models/gemini-3.8-flash", u) == pytest.approx(0.75 + 3.75 + 0.075)
