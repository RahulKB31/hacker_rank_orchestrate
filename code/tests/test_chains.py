"""Cross-provider chains (Groq -> OpenRouter -> Gemini -> NVIDIA) and the fallback rules:
fall back only on provider failures, repair validation failures on the same model, one model per
agent case (mid-case failover restarts the case), judge never uses the plan's model, per-call
logging of requested/answering model, chain position and reason. No network."""
import json
import zipfile

import pytest

import models.client as mc
from config import settings
from models import ratelimit as rl
from models.client import CaseRestart, LLMClient, LLMError, QuotaExhausted
from models.openai_api import to_groq, to_openrouter

pytestmark = pytest.mark.fast


class HTTPErr(Exception):
    def __init__(self, code, msg="", headers=None):
        super().__init__(msg or f"http {code}")
        self.status_code = code

        class R:
            pass
        self.response = R()
        self.response.headers = headers or {}


def ok(model, text="hi"):
    return {"model": model, "content": [{"type": "text", "text": text}], "stop_reason": "end_turn",
            "usage": {"input_tokens": 10, "output_tokens": 5}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Fake per-provider transports, every key configured, an isolated limiter and run dir."""
    monkeypatch.setattr(settings, "load_env", lambda *a, **k: None)
    monkeypatch.setenv("LLM_PROVIDER", "chain")
    for r in ("AGENT", "EXTRACTION", "JUDGE", "VLM"):
        monkeypatch.delenv(f"{r}_MODEL", raising=False)
    monkeypatch.setattr(mc, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(mc, "key_configured", lambda p: True)
    monkeypatch.setattr(mc, "_DOWN", set())
    behaviour: dict = {}
    seen: list = []

    def fake(prov):
        def send(req):
            seen.append((prov, req["model"]))
            b = behaviour.get(req["model"])
            if callable(b):
                return b(req)
            if isinstance(b, Exception):
                raise b
            return ok(req["model"])
        return send
    transports = {p: fake(p) for p in ("groq", "openrouter", "gemini", "nvidia")}
    monkeypatch.setattr(mc, "_TRANSPORTS", transports)
    q = tmp_path / "q.json"
    q.write_text(json.dumps({"models": {}}))
    lim = rl.Limiter(q, tmp_path / "state.json", sleep=lambda s: None)
    monkeypatch.setattr(mc.time, "sleep", lambda s: None)

    def client(role, chain, **kw):
        c = LLMClient(role, run_id="ch", cache=False, chain=chain, limiter=lim, **kw)
        c.budget = None
        return c
    return client, behaviour, seen


CH = [("groq", "g1"), ("openrouter", "o1"), ("gemini", "m1"), ("nvidia", "n1")]


def log(tmp_path):
    return [json.loads(x) for x in (tmp_path / "runs" / "ch" / "usage.jsonl").read_text().splitlines()]


def test_configured_chains_follow_provider_order_and_media_has_image_models_only():
    order = {p: i for i, p in enumerate(settings.PROVIDER_ORDER)}
    for role, links in settings.CHAINS.items():
        provs = [settings.parse_link(x)[0] for x in links]
        assert provs == sorted(provs, key=order.get), role
    assert "nvidia:nvidia/nemotron-3.5-super-vl-120b-a12b" in settings.CHAINS["vlm"]
    assert "nvidia:nvidia/nemotron-3-ultra-550b-a55b" in settings.CHAINS["agent"]
    assert not any(x.startswith("groq:") for x in settings.CHAINS["vlm"])  # no Groq model passed the image probe
    assert settings.parse_link("openrouter:meta/muse-ember-1.1:free") == ("openrouter", "meta/muse-ember-1.1:free")


def test_role_override_takes_provider_prefixed_links(monkeypatch):
    monkeypatch.setattr(settings, "load_env", lambda *a, **k: None)
    monkeypatch.setenv("LLM_PROVIDER", "chain")
    monkeypatch.setenv("AGENT_MODEL", "nvidia:nvidia/nemotron-3-ultra-550b-a55b,gemini:gemini-3.5-flash-lite")
    assert settings.chain_for("agent") == [("nvidia", "nvidia/nemotron-3-ultra-550b-a55b"),
                                           ("gemini", "gemini-3.5-flash-lite")]
    monkeypatch.setenv("AGENT_MODEL", "some-bare-model")
    with pytest.raises(ValueError):
        settings.chain_for("agent")


def test_rejected_key_skips_the_provider_and_is_logged(env, tmp_path):
    client, beh, seen = env
    beh["g1"] = HTTPErr(401, "Invalid API Key")
    c = client("extraction", CH)
    r = c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10, case_id="c1", purpose="p")
    assert r["model"] == "o1"
    rec = log(tmp_path)[-1]
    assert rec["requested_model"] == "o1" and rec["served_by"] == "o1" and rec["chain_position"] == 2
    assert rec["provider"] == "openrouter" and "groq:g1: provider unavailable" in rec["overflow_reason"]
    seen.clear()
    c.call(system="s", messages=[{"role": "user", "content": "y"}], max_tokens=10, case_id="c2", purpose="p")
    assert ("groq", "g1") not in seen  # the provider stays down for the process


def test_long_retry_429_falls_back_short_one_waits(env):
    client, beh, seen = env
    beh["g1"] = HTTPErr(429, "rate limit", {"retry-after": "120"})
    c = client("extraction", CH)
    assert c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10)["model"] == "o1"
    calls = {"n": 0}

    def flaky(req):
        calls["n"] += 1
        if calls["n"] == 1:
            raise HTTPErr(429, "rate limit", {"retry-after": "5"})
        return ok(req["model"])
    beh["g1"] = flaky
    seen.clear()
    assert c.call(system="s", messages=[{"role": "user", "content": "z"}], max_tokens=10)["model"] == "g1"
    assert seen == [("groq", "g1"), ("groq", "g1")]


def test_groq_daily_token_limit_text_is_a_daily_limit():
    e = HTTPErr(429, "Rate limit reached for model openai/gpt-oss-120b on tokens per day (TPD): Limit 200000")
    info = rl.error_info(e)
    assert info["per_day"] is True


@pytest.mark.parametrize("err", [HTTPErr(413, "Request too large: tokens per minute (TPM)"),
                                 HTTPErr(404, "model_not_found"), HTTPErr(402, "credits")])
def test_provider_failures_move_to_next_link(env, err):
    client, beh, _ = env
    beh["g1"] = err
    c = client("extraction", CH)
    assert c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10)["model"] == "o1"


def test_validation_failure_never_falls_back(env):
    client, beh, seen = env
    beh["g1"] = lambda req: ok(req["model"], "not json")
    c = client("extraction", CH, max_attempts=2)
    schema = {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"]}
    with pytest.raises(LLMError):
        c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10, schema=schema)
    assert {p for p, _ in seen} == {"groq"}  # repaired (retried) on the same model only


def test_agent_keeps_one_model_per_case_and_restarts_on_failover(env):
    client, beh, seen = env
    c = client("agent", CH)
    msg = [{"role": "user", "content": "x"}]
    assert c.call(system="s", messages=msg, max_tokens=10, case_id="c1", purpose="t1")["model"] == "g1"
    beh["g1"] = HTTPErr(402, "credits")
    with pytest.raises(CaseRestart) as r:
        c.call(system="s", messages=msg + [{"role": "user", "content": "turn 2"}], max_tokens=10, case_id="c1", purpose="t2")
    assert r.value.model == "g1"
    c.restart_without("c1", "g1")
    assert c.call(system="s", messages=msg, max_tokens=10, case_id="c1", purpose="t1")["model"] == "o1"
    assert c.pinned_model("c1") == "o1"


def test_run_case_restarts_the_whole_case_on_the_next_model(env, monkeypatch, all_snapshots):
    from agent import analyst
    from agent.request_parser import interpret
    client, beh, _ = env
    snap = next(iter(all_snapshots.values()))
    ag = client("agent", CH)
    attempts = []

    def fake_analyse(snap, parsed, plan, agent, trace):
        attempts.append(agent.call(system="s", messages=[{"role": "user", "content": str(len(attempts))}],
                                   max_tokens=10, case_id=snap.case_id, purpose="t1")["model"])
        if attempts[-1] == "g1":  # turn 2 hits a credit error on the pinned model
            beh["g1"] = HTTPErr(402, "credits")
            agent.call(system="s", messages=[{"role": "user", "content": "turn 2"}], max_tokens=10,
                       case_id=snap.case_id, purpose="t2")
        return None, None, None, []
    monkeypatch.setattr(analyst, "analyse", fake_analyse)
    monkeypatch.setattr(analyst, "parse_request",
                        lambda s, c: interpret(s, {"sentences": [], "constraints": [], "test_prices": []}))
    res = analyst.run_case(snap, extractor=client("extraction", CH), agent=ag)
    assert attempts == ["g1", "o1"]  # the case restarted from turn 1 on the next link
    assert [t for t in res.trace if t["step"] == "agent_restart"][0]["from_model"] == "g1"
    assert res.gates.ok


def test_judge_never_uses_the_plan_model(env):
    client, _, seen = env
    j = client("judge", CH, exclude={"g1"})
    assert j.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10)["model"] == "o1"
    assert ("groq", "g1") not in seen


def test_every_link_out_raises_quota_exhausted(env):
    client, beh, _ = env
    for _, m in CH:
        beh[m] = HTTPErr(402, "credits")
    with pytest.raises(QuotaExhausted):
        client("extraction", CH).call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10)


def test_missing_key_link_is_skipped(env, monkeypatch):
    client, _, seen = env
    monkeypatch.setattr(mc, "key_configured", lambda p: p != "groq")
    assert client("extraction", CH).call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10)["model"] == "o1"
    assert seen == [("openrouter", "o1")]


def test_groq_request_shape_and_role_effort(env):
    client, _, _ = env
    c = client("agent", [("groq", "openai/gpt-oss-120b")])
    req = c._request("groq", "openai/gpt-oss-120b", "sys", [{"role": "user", "content": "x"}], 900, None,
                     {"type": "object", "properties": {"a": {"type": ["string", "null"], "enum": ["x", None]}}}, "medium")
    kw = to_groq(req)
    assert kw["max_completion_tokens"] == 900 and "max_tokens" not in kw
    assert kw["temperature"] == 0.2 and kw["top_p"] == 1 and kw["stream"] is False
    assert kw["reasoning_effort"] == "high"  # agent role on Groq
    assert kw["response_format"]["json_schema"]["strict"] is True
    e = client("extraction", [("groq", "openai/gpt-oss-120b")])
    assert to_groq(e._request("groq", "openai/gpt-oss-120b", "s", [], 10, None, None, None))["reasoning_effort"] == "medium"
    assert "reasoning_effort" not in to_groq(e._request("groq", "llama-x", "s", [], 10, None, None, "medium"))
    assert "extra_body" not in to_openrouter({"model": "nvidia/nemotron-3.5-super-vl:free", "messages": [], "max_tokens": 5})


def test_shared_daily_pool_and_token_day_limit(tmp_path):
    q = tmp_path / "q.json"
    q.write_text(json.dumps({"models": {"a:free": {"rpm": 100, "tpm": 10**6, "rpd": 50, "pool": "or"},
                                        "b:free": {"rpm": 100, "tpm": 10**6, "rpd": 50, "pool": "or"},
                                        "g": {"rpm": 100, "tpm": 10**6, "rpd": 100, "tpd": 1000}},
                             "pools": {"or": {"rpd": 3}}}))
    lim = rl.Limiter(q, tmp_path / "s.json", sleep=lambda s: None)
    for m in ("a:free", "a:free", "b:free"):
        lim.acquire(m, 10)
    assert not lim.available("a:free") and not lim.available("b:free")  # one pool for the key
    r = lim.acquire("g", 10)
    lim.settle("g", r, 600, 500)
    assert not lim.available("g")
    with pytest.raises(rl.DailyLimit):
        lim.acquire("g", 10)


def test_package_check_flags_groq_and_openrouter_keys(tmp_path):
    from runner.package_check import scan_zip
    z = tmp_path / "code.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("code/a.py", "k = 'gsk_" + "A1" * 26 + "'\n")
        zf.writestr("code/b.md", "sk-or-v1-" + "ab12" * 16 + "\n")
    names = {f for _, f in scan_zip(z, tmp_path / "missing.env")}
    assert {"groq_key", "openrouter_key"} <= names


def test_served_report_counts_models_and_flags_fallback_cases(tmp_path, monkeypatch):
    from evaluation import served as sv
    monkeypatch.setattr(sv, "RUNS_DIR", tmp_path)
    (tmp_path / "r").mkdir()
    recs = [{"case_id": "c1", "role": "agent", "purpose": "t1", "provider": "groq", "served_by": "g1", "chain_position": 1},
            {"case_id": "c2", "role": "agent", "purpose": "t1", "provider": "openrouter", "served_by": "o1",
             "chain_position": 2, "overflow_reason": "groq:g1: daily limit"},
            {"case_id": "c3", "role": "agent", "purpose": "t1", "provider": "groq", "served_by": "g1", "chain_position": 1},
            {"case_id": "c3", "role": "agent", "purpose": "t1", "provider": "openrouter", "served_by": "o1", "chain_position": 2}]
    (tmp_path / "r" / "usage.jsonl").write_text("\n".join(json.dumps(r) for r in recs))
    s = sv.served(["r"])
    assert s["agent"] == {"g1": 2, "o1": 2}
    assert set(s["fallback_cases"]) == {"c2", "c3"}
    assert any("restarted" in x for x in s["fallback_cases"]["c3"])
    assert "### Fallback cases: 2" in sv.served_markdown(["r"])
