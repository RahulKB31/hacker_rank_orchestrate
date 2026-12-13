"""OpenAI adapter (Responses API) and the spending guard: no network."""
import json

import pytest

import config.settings as settings
import models.client as mc
from models import openai_api as oa
from models.budget import Budget, BudgetExceeded
from models.client import LLMClient

pytestmark = pytest.mark.fast


@pytest.fixture(autouse=True)
def tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(mc, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    return tmp_path


NULLABLE = {"type": "object", "properties": {
    "color": {"type": ["string", "null"], "enum": ["red", "blue", None]},
    "size": {"type": "string", "enum": ["S", "M"]},
    "note": {"type": "string"}}, "required": ["color", "size"], "additionalProperties": False}


def test_strict_schema_adaptation():
    s = oa.adapt_schema(NULLABLE)
    assert s["required"] == ["color", "size", "note"] and s["additionalProperties"] is False
    assert s["properties"]["color"] == {"type": ["string", "null"], "enum": ["red", "blue", None]}
    assert s["properties"]["note"]["type"] == ["string", "null"]  # optional -> required + nullable
    nested = oa.adapt_schema({"type": "object", "properties": {"xs": {"type": "array", "items": {
        "type": "object", "properties": {"a": {"type": "integer"}}}}}})
    assert nested["properties"]["xs"]["items"]["additionalProperties"] is False


def test_request_mapping_tools_results_and_replay():
    reasoning = {"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "ENC"}
    call = {"type": "function_call", "id": "fc_1", "call_id": "call_1", "name": "pick", "arguments": "{}"}
    req = {"model": "gpt-6.3-astra", "max_tokens": 500, "system": [{"type": "text", "text": "SYS"}],
           "output_config": {"effort": "medium"},
           "tools": [{"name": "pick", "description": "d", "input_schema": NULLABLE, "strict": True}],
           "messages": [{"role": "user", "content": "go"},
                        {"role": "assistant", "content": [
                            {"type": "thinking", "thinking": "", "openai_item": reasoning},
                            {"type": "tool_use", "id": "call_1", "name": "pick", "input": {}, "openai_item": call}]},
                        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "call_1",
                                                      "content": "bad", "is_error": True}]}]}
    kw = oa.to_openai(req)
    assert kw["instructions"] == "SYS" and kw["store"] is False and kw["reasoning"] == {"effort": "medium"}
    assert "reasoning.encrypted_content" in kw["include"]
    assert kw["input"][1] is reasoning or kw["input"][1] == reasoning  # replayed unchanged
    assert kw["input"][3] == {"type": "function_call_output", "call_id": "call_1", "output": "ERROR: bad"}
    t = kw["tools"][0]
    assert t["strict"] is True and t["parameters"]["required"] == ["color", "size", "note"]


def test_structured_output_mapping():
    kw = oa.to_openai({"model": "gpt-6-luna", "max_tokens": 10, "system": "s",
                       "messages": [{"role": "user", "content": "x"}],
                       "output_config": {"format": {"type": "json_schema", "schema": NULLABLE}}})
    f = kw["text"]["format"]
    assert f["type"] == "json_schema" and f["strict"] is True and f["schema"]["additionalProperties"] is False


def _response(output, status="completed", inc=None, usage=None):
    return {"model": "gpt-6.3-astra-2026-11-01", "status": status,
            "incomplete_details": {"reason": inc} if inc else None, "output": output,
            "usage": usage or {"input_tokens": 1200, "output_tokens": 300,
                               "input_tokens_details": {"cached_tokens": 1000, "cache_write_tokens": 0},
                               "output_tokens_details": {"reasoning_tokens": 120}}}


def test_response_mapping_usage_model_and_headers():
    r = oa.from_openai(_response([
        {"type": "reasoning", "id": "rs", "summary": [{"type": "summary_text", "text": "plan"}], "encrypted_content": "E"},
        {"type": "function_call", "id": "fc", "call_id": "c9", "name": "pick", "arguments": '{"size":"M"}'}]),
        "gpt-6.3-astra", {"x-ratelimit-limit-requests": "5000", "x-ratelimit-remaining-tokens": "999000",
                          "authorization": "never"})
    assert r["stop_reason"] == "tool_use" and r["model"].startswith("gpt-6.3-astra")
    assert r["content"][1]["id"] == "c9" and r["content"][1]["input"] == {"size": "M"}
    assert r["usage"] == {"input_tokens": 200, "output_tokens": 300, "thinking_tokens": 120,
                          "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 0}
    assert r["ratelimit"] == {"limit-requests": "5000", "remaining-tokens": "999000"}
    # cost: 200*8 + 300*40 + 1000*0.40 per 1M (versioned name maps to the price row)
    assert mc.cost_usd(r["model"], r["usage"]) == pytest.approx((200 * 8 + 300 * 40 + 1000 * 0.40) / 1e6)
    assert mc.price_meta(r["model"])["price_date"] == "2026-12-13"


def test_refusal_and_truncation():
    ref = oa.from_openai(_response([{"type": "message", "content": [{"type": "refusal", "refusal": "no"}]}]), "m")
    assert ref["stop_reason"] == "refusal"
    cut = oa.from_openai(_response([], status="incomplete", inc="max_output_tokens"), "m")
    assert cut["stop_reason"] == "max_tokens"


def test_routing_judge_is_another_family(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "x" * 10)
    prov, route = settings.route_for("judge")
    assert prov == "gemini" and settings.judge_same_family() is False
    assert settings.route_for("agent") == ("openai", ["gpt-6.2-sol"])


def test_budget_guard_stops_before_the_cap(tmp_path):
    b = Budget(0.01, tmp_path / "ledger.json")
    calls = []

    def transport(req):
        calls.append(1)
        return {"model": "gpt-6.3-astra", "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn",
                "usage": {"input_tokens": 500, "output_tokens": 100}}
    c = LLMClient("agent", run_id="b1", transport=transport, cache=False, budget=b)
    c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=100)
    assert b.spent() == pytest.approx((500 * 8 + 100 * 40) / 1e6)
    b.cap = b.spent() + 1e-6  # the next call cannot fit
    with pytest.raises(BudgetExceeded):
        c.call(system="s", messages=[{"role": "user", "content": "y"}], max_tokens=100)
    assert len(calls) == 1
    led = json.loads((tmp_path / "ledger.json").read_text())
    assert led["runs"]["b1"] == pytest.approx(b.spent())


def test_no_credit_429_pauses_immediately(tmp_path):
    from models.ratelimit import QuotaExhausted

    class NoCredit(Exception):
        status_code = 429
        code = "credit_balance_exhausted"
        type = "insufficient_quota"
    calls = []

    def transport(req):
        calls.append(1)
        raise NoCredit("You have no credits remaining.")
    c = LLMClient("extraction", run_id="nc", transport=transport, cache=False)
    with pytest.raises(QuotaExhausted):
        c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10)
    assert len(calls) == 1  # no minute-window retries for a billing stop


# -- NVIDIA (Chat Completions mode) ------------------------------------------------------

def test_chat_mapping_system_tools_results_and_schema():
    req = {"model": "nvidia/nemotron-3-ultra-550b-a55b", "max_tokens": 300, "system": [{"type": "text", "text": "SYS"}],
           "tools": [{"name": "pick", "description": "d", "input_schema": NULLABLE, "strict": True}],
           "output_config": {"effort": "medium"},
           "messages": [{"role": "user", "content": "go"},
                        {"role": "assistant", "content": [{"type": "thinking", "thinking": ""},
                                                          {"type": "tool_use", "id": "c1", "name": "pick", "input": {"size": "M"}},
                                                          {"type": "tool_use", "id": "c2", "name": "pick", "input": {"size": "S"}}]},
                        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c1", "content": "ok"},
                                                     {"type": "tool_result", "tool_use_id": "c2", "content": "no", "is_error": True}]}]}
    kw = oa.to_chat(req)
    m = kw["messages"]
    assert m[0] == {"role": "system", "content": "SYS"} and m[1]["role"] == "user"
    assert [c["id"] for c in m[2]["tool_calls"]] == ["c1", "c2"] and m[2]["content"] is None
    assert m[3] == {"role": "tool", "tool_call_id": "c1", "content": "ok"}
    assert m[4]["content"] == "ERROR: no"
    f = kw["tools"][0]["function"]
    assert f["strict"] is True and f["parameters"]["required"] == ["color", "size", "note"]
    assert kw["parallel_tool_calls"] is True
    kw2 = oa.to_chat({"model": "x", "max_tokens": 5, "system": "s", "messages": [{"role": "user", "content": "x"}],
                      "output_config": {"format": {"type": "json_schema", "schema": NULLABLE}}})
    assert kw2["response_format"]["json_schema"]["strict"] is True


def test_chat_response_null_strings_and_served_model():
    tools = [{"name": "pick", "input_schema": oa.adapt_schema(NULLABLE)}]
    resp = {"model": "private/nvidia/nemotron-3.5-super-120b-a12b", "choices": [{"finish_reason": "tool_calls", "message": {
        "content": None, "reasoning_content": "think",
        "tool_calls": [{"id": "t1", "type": "function", "function": {"name": "pick",
                                                                      "arguments": '{"color": null, "size": "M", "note": "None"}'}}]}}],
        "usage": {"prompt_tokens": 900, "completion_tokens": 120, "prompt_tokens_details": {"cached_tokens": 100},
                  "completion_tokens_details": {"reasoning_tokens": 80}}}
    r = oa.from_chat(resp, "nvidia/nemotron-3.5-super-vl-120b-a12b", {}, tools)
    assert r["model"] == "private/nvidia/nemotron-3.5-super-120b-a12b"  # the model that answered is kept
    assert r["stop_reason"] == "tool_use" and r["content"][-1]["input"]["note"] is None
    assert r["null_strings_fixed"] == 1
    assert r["usage"] == {"input_tokens": 800, "output_tokens": 120, "thinking_tokens": 80,
                          "cache_read_input_tokens": 100, "cache_creation_input_tokens": 0}
    # an enum that really contains "None" is left alone; a non-nullable string is left alone
    assert oa.null_strings({"a": "None"}, {"properties": {"a": {"type": "string"}}}) == ({"a": "None"}, 0)


def test_nvidia_402_pauses_and_routing(monkeypatch):
    from models.ratelimit import QuotaExhausted

    class NoCredit(Exception):
        status_code = 402
    c = LLMClient("extraction", run_id="nv", transport=lambda req: (_ for _ in ()).throw(NoCredit("credits")), cache=False)
    with pytest.raises(QuotaExhausted):
        c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10)
    monkeypatch.setenv("LLM_PROVIDER", "nvidia")
    monkeypatch.setenv("GEMINI_API_KEY", "x" * 10)
    assert settings.route_for("extraction") == ("nvidia", ["nvidia/nemotron-3.5-super-vl-120b-a12b"])
    assert settings.route_for("judge")[0] == "gemini"
