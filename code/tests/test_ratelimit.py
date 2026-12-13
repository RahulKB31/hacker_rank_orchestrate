"""Free-tier pacing and routing: no network, fake clock.

Limiter (RPM/TPM/RPD, Pacific-day rollover, persisted state), client route overflow on a
daily-limit 429, per-minute 429 wait, QuotaExhausted when the route is out, run journal
reuse, Gemma plain-JSON mode (lenient parse, validation, one re-ask), batch pause + fill.
"""
import json

import pytest

import config.settings as settings
import models.client as mc
import models.gemini as g
import models.ratelimit as rl
from models.client import LLMClient

pytestmark = pytest.mark.fast


class Clock:
    def __init__(self, t=1_765_600_000.0):  # a fixed instant
        self.t = t

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def _quota(tmp_path, models, seed=None, seed_day=None):
    p = tmp_path / "quotas.json"
    p.write_text(json.dumps({"models": models, "safety": {"rpm": 1, "tpm": 1, "rpd": 1},
                             "used_before_tracking": seed or {}, "used_before_tracking_day": seed_day}))
    return p


@pytest.fixture(autouse=True)
def tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(mc, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    return tmp_path


def test_rpm_window_paces_requests(tmp_path):
    c = Clock()
    lim = rl.Limiter(_quota(tmp_path, {"m": {"rpm": 2, "tpm": 10**6, "rpd": 100}}), tmp_path / "s.json", c, c.sleep)
    t0 = c.t
    for _ in range(3):
        lim.acquire("m", 10)
    assert c.t - t0 >= 60  # the third request waited for the window


def test_tpm_window_paces_large_requests(tmp_path):
    c = Clock()
    lim = rl.Limiter(_quota(tmp_path, {"m": {"rpm": 100, "tpm": 16000, "rpd": 100}}), tmp_path / "s.json", c, c.sleep)
    t0 = c.t
    r = lim.acquire("m", 12000)
    lim.settle("m", r, 11000)
    lim.acquire("m", 12000)  # 11000 + 12000 > 16000: waits for the first to leave the window
    assert c.t - t0 >= 60


def test_rpd_counts_persist_and_roll_over(tmp_path):
    c = Clock()
    q = _quota(tmp_path, {"m": {"rpm": 100, "tpm": 10**6, "rpd": 2}})
    lim = rl.Limiter(q, tmp_path / "s.json", c, c.sleep)
    lim.acquire("m", 1)
    lim.acquire("m", 1)
    with pytest.raises(rl.DailyLimit):
        lim.acquire("m", 1)
    assert not rl.Limiter(q, tmp_path / "s.json", c, c.sleep).available("m")  # state survives a restart
    c.t += 86400  # next Pacific day
    assert rl.Limiter(q, tmp_path / "s.json", c, c.sleep).available("m")


def test_seeded_usage_applies_only_on_its_day(tmp_path):
    c = Clock()
    day = rl.pacific_day(c.t)
    q = _quota(tmp_path, {"m": {"rpm": 9, "tpm": 10**6, "rpd": 20}}, seed={"m": 7}, seed_day=day)
    assert rl.Limiter(q, tmp_path / "a.json", c, c.sleep).remaining()["models"]["m"]["left"] == 13
    q2 = _quota(tmp_path, {"m": {"rpm": 9, "tpm": 10**6, "rpd": 20}}, seed={"m": 7}, seed_day="2000-01-01")
    assert rl.Limiter(q2, tmp_path / "b.json", c, c.sleep).remaining()["models"]["m"]["left"] == 20


class ApiErr(Exception):
    def __init__(self, code, quota_ids=(), retry="3s"):
        super().__init__(f"http {code}")
        self.code = code
        self.details = {"error": {"details": [
            {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
             "violations": [{"quotaId": q} for q in quota_ids]},
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry}]}}


def _ok(model, text="hi"):
    return {"model": model, "content": [{"type": "text", "text": text}], "stop_reason": "end_turn",
            "usage": {"input_tokens": 10, "output_tokens": 2}}


def _client(tmp_path, transport, route, quotas=None, run_id="r1"):
    c = Clock()
    lim = rl.Limiter(_quota(tmp_path, quotas or {m: {"rpm": 50, "tpm": 10**6, "rpd": 50} for m in route}),
                     tmp_path / "state.json", c, c.sleep)
    return LLMClient("agent", run_id=run_id, transport=transport, cache=False, route=list(route), limiter=lim), c


def _usage(tmp_path, run_id="r1"):
    return [json.loads(x) for x in (tmp_path / "runs" / run_id / "usage.jsonl").read_text().splitlines()]


def test_daily_429_overflows_to_next_model_and_is_logged(tmp_path):
    def transport(req):
        if req["model"] == "a":
            raise ApiErr(429, ["GenerateRequestsPerDayPerProjectPerModel-FreeTier"], "50000s")
        return _ok(req["model"])
    c, _ = _client(tmp_path, transport, ["a", "b"])
    r = c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10, purpose="p")
    assert r["model"] == "b" and r["routing"]["requested_model"] == "b"
    assert "a: daily limit" in r["routing"]["overflow_reason"]
    log = _usage(tmp_path)
    assert log[-1]["route_primary"] == "a" and log[-1]["requested_model"] == "b" and log[-1]["served_by"] == "b"
    assert log[-1]["overflow_reason"] and not c.limiter.available("a")
    # the next call skips the exhausted model without a request
    seen = []
    c.transport = lambda req: seen.append(req["model"]) or _ok(req["model"])
    c.call(system="s", messages=[{"role": "user", "content": "y"}], max_tokens=10)
    assert seen == ["b"]


def test_minute_429_waits_and_retries_same_model(tmp_path):
    n = {"i": 0}

    def transport(req):
        n["i"] += 1
        if n["i"] == 1:
            raise ApiErr(429, ["GenerateRequestsPerMinutePerProjectPerModel-FreeTier"], "7s")
        return _ok(req["model"])
    c, clock = _client(tmp_path, transport, ["a", "b"])
    t0 = clock.t
    r = c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10)
    assert r["model"] == "a" and r["routing"]["overflow_reason"] is None and clock.t - t0 >= 7


def test_route_out_of_quota_raises_quota_exhausted(tmp_path):
    def transport(req):
        raise ApiErr(429, ["GenerateRequestsPerDayPerProjectPerModel-FreeTier"])
    c, _ = _client(tmp_path, transport, ["a", "b"])
    with pytest.raises(rl.QuotaExhausted):
        c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10)


def test_unavailable_model_overflows(tmp_path, monkeypatch):
    monkeypatch.setattr(mc.time, "sleep", lambda s: None)

    def transport(req):
        if req["model"] == "a":
            raise ApiErr(503)
        return _ok(req["model"])
    c, _ = _client(tmp_path, transport, ["a", "b"])
    r = c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10)
    assert r["model"] == "b" and "a: unavailable" in r["routing"]["overflow_reason"]


def test_journal_reuses_paid_answers_on_resume(tmp_path):
    calls = []
    c, _ = _client(tmp_path, lambda req: calls.append(1) or _ok(req["model"]), ["a"])
    c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10)
    c2, _ = _client(tmp_path, lambda req: calls.append(1) or _ok(req["model"]), ["a"])
    r = c2.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10)
    assert len(calls) == 1 and r["model"] == "a"
    log = _usage(tmp_path)
    assert log[-1]["journal"] is True and log[-1]["cost_usd"] == 0.0
    assert mc.usage_summary("r1")["a"]["calls"] == 1  # tokens counted once


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["size"],
          "properties": {"size": {"type": "string", "enum": ["S", "M"]}}}


def test_plain_json_lenient_parse_and_one_reask(tmp_path):
    replies = iter(['{"size": "XL"}', ' {"size": "M"}\n```'])
    seen = []

    def transport(req):
        seen.append(req["messages"])
        return _ok(req["model"], next(replies))
    c, _ = _client(tmp_path, transport, ["gemma-4-31b-it"])
    r = c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10, schema=SCHEMA)
    assert c.json_of(r) == {"size": "M"}
    assert len(seen) == 2 and "did not pass validation" in seen[1][-1]["content"]


def test_plain_json_pydantic_validator_runs(tmp_path):
    def bad(obj):
        raise ValueError("size must be M")
    c, _ = _client(tmp_path, lambda req: _ok(req["model"], '{"size": "S"}'), ["gemma-4-31b-it"])
    with pytest.raises(mc.LLMError):
        c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10, schema=SCHEMA, validator=bad)


def test_gemma_request_shape():
    from google.genai import types
    req = {"model": "gemma-4-31b-it", "max_tokens": 100, "system": [{"type": "text", "text": "RULES"}],
           "messages": [{"role": "user", "content": "hello"}],
           "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}}}
    model, contents, cfg = g.to_gemini(req, types)
    assert cfg.system_instruction is None and cfg.thinking_config is None
    first = contents[0].parts[0].text
    assert first.startswith("## Instructions\nRULES") and '"enum":["S","M"]' in first
    assert contents[0].parts[-1].text == "hello"
    # non-Gemma keeps system instruction and thinking level
    _, _, cfg2 = g.to_gemini(dict(req, model="gemini-3.5-flash-lite"), types)
    assert cfg2.system_instruction == "RULES" and cfg2.thinking_config.thinking_level.name == "MEDIUM"


def test_routes_and_overrides(monkeypatch):
    monkeypatch.delenv("AGENT_MODEL", raising=False)
    prov, route = settings.route_for("agent")
    assert prov == "gemini" and route == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    assert settings.route_for("judge")[1][0] not in route  # the judge is not the agent's model
    monkeypatch.setenv("AGENT_MODEL", "gemini-4-hydrogen")
    assert settings.route_for("agent")[1] == ["gemini-4-hydrogen"]


def test_quota_config_has_source_and_every_routed_model():
    cfg = json.loads(rl.QUOTA_FILE.read_text())
    assert cfg["source"] and cfg["retrieved"]
    for role, route in settings.ROUTES["gemini"].items():
        for m in route:
            assert cfg["models"][m]["rpd"] > 0, (role, m)


def test_batch_pauses_quota_cases_and_fills_deterministic_rows(tmp_path, monkeypatch):
    from api import service
    from runner import batch
    monkeypatch.setattr(batch, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(batch, "_all_routes_out", lambda: True)
    monkeypatch.setattr(batch, "_quota", lambda: {})
    ids = service.case_ids(True)[:3]
    real = service.plan_case

    def fake(case_id, mode="deterministic", run_id=None):
        if mode == "agent":
            raise rl.QuotaExhausted("agent route out")
        return real(case_id, mode, run_id)
    monkeypatch.setattr(service, "plan_case", fake)
    out = tmp_path / "out.csv"
    s = batch.run_batch(mode="agent", out=out, cases=ids, run_id="p1", concurrency=1, order=list(reversed(ids)))
    assert s.rows == 3 and s.gate_failures == 0 and sorted(s.paused) == sorted(ids)
    assert sorted(s.deterministic_fill) == sorted(ids)
    assert not (tmp_path / "runs" / "p1" / "rows.jsonl").exists()  # nothing marked done: resume reruns them


def test_priority_order_puts_money_rules_first():
    from runner.priority import order
    ids = ["c1", "c2", "c3", "c4"]
    kinds = {"c2": {"value_terms"}, "c3": {"conditional_test"}, "c4": {"whole_block", "reference_evidence"}}
    assert order(ids, kinds) == ["c2", "c4", "c1", "c3"]


def test_throttle_429_halves_working_rpm_and_successes_restore_it(tmp_path):
    import json
    from models.ratelimit import Limiter
    qf = tmp_path / "q.json"
    qf.write_text(json.dumps({"models": {"m": {"rpm": 8, "tpm": 10**9, "rpd": 10**6}}}))
    t = [1000.0]
    lim = Limiter(qf, tmp_path / "s.json", clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s))
    assert lim.rate("m") == 8
    lim.penalize("m", 1)
    assert lim.rate("m") == 4
    lim.penalize("m", 1)            # same burst (<30 s): no second cut
    assert lim.rate("m") == 4
    t[0] += 31
    lim.penalize("m", 1)
    assert lim.rate("m") == 2
    lim.penalize("m", 1, throttled=False)
    assert lim.rate("m") == 2
    for _ in range(3):              # only 2 requests fit a minute window now
        lim.settle("m", lim.acquire("m", 10), 10)
    assert t[0] >= 1031 + 60        # the third waited for the window
    for _ in range(200):
        lim.settle("m", 0, 1)
    assert lim.rate("m") == 8       # climbs back to the ceiling, never above
