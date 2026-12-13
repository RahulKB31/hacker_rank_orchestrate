"""LLM paths with a stub transport: no network. Client cache/usage log, extractor
post-processing, analyst loop (checklist, typed-number refusal, gate repair, fallback)."""
import json

import pytest

import config.settings as settings
import models.client as mc
from agent.analyst import run_case
from agent.manifest import checklist
from agent.request_parser import interpret, split_sentences
from core import constraints as C
from models.client import LLMClient
from optimisation.solver import solve

pytestmark = pytest.mark.fast


@pytest.fixture(autouse=True, params=["chain", "nvidia", "openai", "gemini", "anthropic"])
def provider(request, monkeypatch):
    """Every stub test runs under both routings: the Anthropic path stays covered."""
    monkeypatch.setenv("LLM_PROVIDER", request.param)
    return request.param


@pytest.fixture(autouse=True)
def tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(mc, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(settings, "credentials_available", lambda: True)
    return tmp_path


def _resp(content, stop="end_turn", usage=None):
    return {"content": content, "stop_reason": stop, "model": "claude-haiku-5-5",
            "usage": usage or {"input_tokens": 1000, "output_tokens": 200}}


def _text(obj):
    return _resp([{"type": "text", "text": json.dumps(obj)}])


def test_client_cache_and_usage_log(tmp_dirs):
    calls = []

    def transport(req):
        calls.append(req)
        return _text({"ok": True})
    c = LLMClient("extraction", run_id="r1", transport=transport, cache=True)
    a = c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10, schema={"type": "object"},
               case_id="k", purpose="p")
    b = c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10, schema={"type": "object"},
               case_id="k", purpose="p")
    assert a == b and len(calls) == 1
    log = [json.loads(x) for x in (tmp_dirs / "runs" / "r1" / "usage.jsonl").read_text().splitlines()]
    assert [r["cached"] for r in log] == [False, True]
    assert log[0]["cost_usd"] == pytest.approx((1000 * 0.10 + 200 * 0.50) / 1e6)  # priced by the answering model
    assert log[0]["price_source"] and log[0]["price_date"] == "2026-12-13"
    assert log[1]["cost_usd"] == 0.0
    assert all("x" not in json.dumps(r.get("purpose")) for r in log)
    assert set(mc.usage_summary("r1")["claude-haiku-5-5"]) >= {"calls", "input_tokens", "cost_usd"}


def test_client_retries_unparseable_json_then_fails():
    n = {"i": 0}

    def transport(req):
        n["i"] += 1
        return _resp([{"type": "text", "text": "not json"}])
    c = LLMClient("extraction", run_id="r2", transport=transport, cache=False)
    with pytest.raises(mc.LLMError):
        c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10, schema={"type": "object"})
    # plain-JSON models (Gemma) get exactly one re-ask; enforced-schema models retry up to max_attempts
    assert n["i"] == (2 if c._plain_json(c.model) else c.max_attempts)


def test_sentence_split_keeps_decimals_and_quotes():
    s = split_sentences('Spend $12.50 on “Order now.” Then stop. Keep 4.5% at most.')
    assert s == ["Spend $12.50 on “Order now.”", "Then stop.", "Keep 4.5% at most."]


# ---- extractor post-processing: fixture constraints round-trip through the model JSON ----

def _as_model_json(cs):
    out = []
    for c in cs:
        d = c.model_dump(mode="json", exclude={"kind", "span", "evidence", "note"})
        out.append({"kind": c.kind, "span": c.span or "", "evidence": list(c.evidence), "params_json": json.dumps(d)})
    return out


def test_interpret_round_trips_fixture_constraints(all_snapshots, fixture_constraints):
    """A model that returned exactly the reference constraints gets them all applied."""
    from core.constraint_verifier import verify
    checked = 0
    for cid, cs in fixture_constraints.items():
        if not cs:
            continue
        snap = all_snapshots[cid]
        pr = interpret(snap, {"sentences": [], "constraints": _as_model_json(cs), "test_prices": []})
        want = sorted(v.kind for v in verify(cs, snap).verdicts if v.status == "applied")
        assert sorted(c.kind for c in pr.applied()) == want, cid
        checked += 1
    assert checked > 100


def test_interpret_rejects_paraphrased_span_and_bad_params(all_snapshots, fixture_constraints):
    cid, cs = next((c, v) for c, v in fixture_constraints.items() if any(x.kind == "min_outcomes" for x in v))
    snap = all_snapshots[cid]
    c = next(x for x in cs if x.kind == "min_outcomes")
    para = {"kind": "min_outcomes", "span": "require some outcomes please", "evidence": [], "params_json": '{"n": 3}'}
    bad = {"kind": "min_outcomes", "span": c.span, "evidence": [], "params_json": '{"n": "many"}'}
    wrong_n = {"kind": "min_outcomes", "span": c.span, "evidence": [], "params_json": json.dumps({"n": c.n + 7})}
    pr = interpret(snap, {"sentences": [], "constraints": [para, bad, wrong_n], "test_prices": []})
    assert pr.applied() == []
    reasons = " | ".join(r.reason for r in pr.rejected)
    assert "verbatim" in reasons and "schema" in reasons and "rejected" in reasons


def test_interpret_test_price_must_be_in_span(all_snapshots):
    snap = next(s for s in all_snapshots.values() if "$25" in s.request.question and "arm" in s.request.question)
    span = next(x for x in split_sentences(snap.request.question) if "$25" in x)
    base = {"span": span, "arms": 2, "fees_usd": 0, "result_by": None, "start_on": None, "run_days": 0, "settle_days": 0}
    ok = interpret(snap, {"sentences": [], "constraints": [], "test_prices": [{**base, "price_per_arm_usd": 25}]})
    assert ok.pricing is not None and ok.pricing.price_per_arm == 25
    bad = interpret(snap, {"sentences": [], "constraints": [], "test_prices": [{**base, "price_per_arm_usd": 30}]})
    assert bad.pricing is None


# ---- analyst loop with a scripted agent ---------------------------------------------------

class Script:
    """Turn 1: all checklist tools. Turn 2: submit with a typed number. Turn 3: valid submit."""

    def __init__(self, snap, typed_first=True, never_valid=False):
        self.snap, self.turn, self.typed_first, self.never_valid = snap, 0, typed_first, never_valid

    def __call__(self, req):
        if "output_config" in req and "format" in req["output_config"]:
            props = req["output_config"]["format"]["schema"].get("properties", {})
            return _text({k: [] for k in props})  # single-pass, pass A and pass B schemas
        self.turn += 1
        if self.turn == 1:
            plan = solve(self.snap)
            uses = []
            for i, item in enumerate(checklist(self.snap, plan).required):
                name, _, arg = item.partition(":")
                args = {} if not arg else {
                    "query_performance": {"scope_id": arg, "ad_id": None},
                    "get_comparison": {"comparison_id": arg}, "inspect_creative": {"ad_id": arg}}[name]
                uses.append({"type": "tool_use", "id": f"t{i}", "name": name, "input": args})
            return _resp(uses or [{"type": "text", "text": "nothing to retrieve"}], "tool_use" if uses else "end_turn")
        good = "The plan funds what the engine selected within [[budget]] and the [[limit]] limit on [[secondary]]."
        rationale = "Spend 40 dollars." if (self.never_valid or (self.typed_first and self.turn == 2)) else good
        findings = [{"comparison_id": c, "finding": "Both arms are reported in the arm results."}
                    for c in self.snap.comparisons()]
        args = {"rationale": rationale, "evidence": [], "findings": findings, "creative": [], "proposed_tests": []}
        return _resp([{"type": "tool_use", "id": f"s{self.turn}", "name": "submit_plan", "input": args}], "tool_use")


def _clients(script):
    return (LLMClient("extraction", run_id="t", transport=script, cache=False),
            LLMClient("agent", run_id="t", transport=script, cache=False))


def test_analyst_repairs_typed_number_then_accepts(all_snapshots):
    snap = next(s for s in all_snapshots.values() if s.comparisons() and solve(s).allocations)
    script = Script(snap)
    ex, ag = _clients(script)
    res = run_case(snap, extractor=ex, agent=ag)
    assert res.gates.ok and not res.used_fallback, res.trace[-3:]
    steps = [t["step"] for t in res.trace]
    assert "submit_refused" in steps and steps.count("tool") >= 1 and "submit_accepted" in steps
    assert res.row["allocations_json"] == solve(snap).allocations
    assert "[[" not in res.row["rationale"] and "$" in res.row["rationale"]


def test_analyst_falls_back_after_repairs(all_snapshots):
    snap = next(s for s in all_snapshots.values() if solve(s).allocations)
    ex, ag = _clients(Script(snap, never_valid=True))
    res = run_case(snap, extractor=ex, agent=ag)
    assert res.used_fallback and res.gates.ok
    assert sum(t["step"] == "llm" for t in res.trace) <= 5


def test_submit_refused_until_checklist_done(all_snapshots):
    snap = next(s for s in all_snapshots.values() if s.comparisons())

    class Skipper(Script):
        def __call__(self, req):
            if "output_config" in req and "format" in req["output_config"]:
                return super().__call__(req)
            self.turn += 1
            return _resp([{"type": "tool_use", "id": f"s{self.turn}", "name": "submit_plan",
                           "input": {"rationale": "Plan within [[budget]].", "evidence": [], "findings": [],
                                     "creative": [], "proposed_tests": []}}], "tool_use")
    ex, ag = _clients(Skipper(snap))
    res = run_case(snap, extractor=ex, agent=ag)
    assert res.used_fallback and res.gates.ok
    assert any(t["step"] == "submit_refused" and t.get("reason") == "checklist" for t in res.trace)


def test_extraction_failure_uses_base_engine(all_snapshots):
    snap = next(iter(all_snapshots.values()))

    def broken(req):
        raise ConnectionError("down")
    ex = LLMClient("extraction", run_id="t", transport=broken, cache=False, max_attempts=1)
    ag = LLMClient("agent", run_id="t", transport=broken, cache=False, max_attempts=1)
    res = run_case(snap, extractor=ex, agent=ag)
    assert res.used_fallback and res.gates.ok and res.error
    assert res.row["allocations_json"] == solve(snap).allocations


def test_prompts_carry_no_case_ids_or_fixture_text():
    import agent.analyst as an
    import agent.request_parser as rp
    for text in (an.SYSTEM, rp.SYSTEM, rp.kind_catalog(), rp.SYSTEM_A, *(rp.system_b(k) for k in rp.C.KINDS)):
        import re
        assert not re.search(r"\b[a-z][a-z-]*_\d+\b", text), re.search(r"\b[a-z][a-z-]*_\d+\b", text)


def test_usage_log_and_trace_record_the_serving_model(tmp_dirs, all_snapshots, monkeypatch):
    """Refusal fallbacks stay on only because every entry names the model that answered."""
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    def transport(req):
        return {"content": [{"type": "text", "text": "{}"}], "stop_reason": "end_turn", "model": "claude-sonnet-5",
                "usage": {"input_tokens": 100, "output_tokens": 10, "iterations": [
                    {"type": "message", "model": "claude-sonnet-5-5", "input_tokens": 100, "output_tokens": 0},
                    {"type": "fallback_message", "model": "claude-sonnet-5", "input_tokens": 100, "output_tokens": 10}]}}
    c = LLMClient("agent", run_id="fb", transport=transport, cache=False)
    c.call(system="s", messages=[{"role": "user", "content": "x"}], max_tokens=10, schema={"type": "object"})
    rec = json.loads((tmp_dirs / "runs" / "fb" / "usage.jsonl").read_text().splitlines()[0])
    assert rec["requested_model"] == "claude-sonnet-5-5" and rec["served_by"] == "claude-sonnet-5"
    assert rec["fallback"] is True and len(rec["attempts"]) == 2
    snap = next(s for s in all_snapshots.values() if solve(s).allocations)
    ex, ag = _clients(Script(snap))
    res = run_case(snap, extractor=ex, agent=ag)
    for step in res.trace:
        if step["step"] in ("llm", "extract"):
            assert step["served_by"] and step["requested_model"]


def test_two_pass_calls_one_focused_extraction_per_tagged_kind(all_snapshots, monkeypatch):
    """Pass A tags kinds on sentences and limit reasons; pass B runs once per tagged kind only,
    and its candidates go through interpret() (span check + verifier)."""
    import agent.request_parser as rp
    monkeypatch.delenv("EXTRACTION_MODE", raising=False)
    snap = next(s for s in all_snapshots.values() if rp.rule_sources(s))
    src = rp.rule_sources(snap)[0].limit_id
    seen = []

    def transport(req):
        props = req["output_config"]["format"]["schema"]["properties"]
        if "sources" in props:
            seen.append("A")
            assert src in props["sources"]["items"]["properties"]["id"]["enum"]
            return _text({"sentences": [{"n": 1, "tags": ["objective"], "kinds": ["min_outcomes"]}],
                          "sources": [{"id": src, "kinds": ["creative_requirement"]}], "test_prices": []})
        kind = props["constraints"]["items"]["properties"]["kind"]["enum"][0]
        seen.append(kind)
        assert "## Kind to extract: " + kind in req["messages"][0]["content"]
        if kind == "min_outcomes":
            return _text({"constraints": [{"kind": kind, "span": "not in the request", "evidence": [], "params_json": "{\"n\": 3}"}]})
        return _text({"constraints": []})

    pr = rp.parse_request(snap, LLMClient("extraction", run_id="t", transport=transport, cache=False))
    assert seen == ["A", "min_outcomes", "creative_requirement"]
    assert pr.tags[1] == ["objective"]
    assert any(r.kind == "min_outcomes" and "verbatim" in r.reason for r in pr.rejected)
