"""Provider adapter: one `call()` for every model use, with retries, a response cache and a
per-call usage log tagged with the run ID.

* Providers: NVIDIA API Catalog (Chat Completions mode of models/openai_api.py), OpenAI
  (models/openai_api.py), Gemini (models/gemini.py; the
  cross-family judge) and Anthropic (kept, stub-tested).
* Spending guard: MAX_RUN_USD (models/budget.py) checks each paid call's projected cost. Routing
  lives in config/settings.py; prices with their source and date in config/prices.json.
* The judge (Phase 7) uses another provider only if its key is set; otherwise the agent's
  family, which the evaluation report must state.
* Requests and responses are plain dicts, so they can be cached, traced and stubbed.
  Tests inject a `transport` (request dict -> response dict); no network in tests.
* Cache: code/cache/llm/<sha256 of the canonical request>.json. Off with LLM_CACHE=off
  (the final scored run). A cache hit is logged with cached=true and zero cost.
* Usage log: code/runs/<run_id>/usage.jsonl. No prompt text, no keys.
* Refusals on claude-sonnet-5-5 use server-side fallbacks (beta). Every log entry records
  requested_model and served_by (the model that answered), on both providers.
* Free tier (models/ratelimit.py, config/quotas.json): each role has a route (first model,
  then overflow models). Calls are paced per model (RPM, input TPM, RPD). A per-minute 429
  waits for the server's retryDelay; a daily-limit 429 or a model that stays unavailable
  (503 after retries) moves the call to the next model of the route. That move is never
  silent: the usage log and the response carry route_primary, requested_model and
  overflow_reason. When every model of the route is out, QuotaExhausted is raised and the
  batch runner pauses the case (resume picks it up; nothing is lost).
* Run journal: code/runs/<run_id>/journal/<request sha256>.json. A resumed run reuses the
  answers it already paid for (logged with journal=true, zero cost, tokens counted once).
  This is not the cross-run cache: it never crosses run IDs, so LLM_CACHE=off still holds.
* Plain-JSON mode (models without enforced structured output, i.e. Gemma, see
  models/gemini.py): the reply is parsed leniently, validated (schema, then the caller's
  Pydantic validator) and re-asked once with the errors.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from config.settings import (CACHE_DIR, GROQ_EFFORT, RUNS_DIR, chain_for, key_configured, llm_cache_on, load_env,
                             parse_link)
from models.ratelimit import DailyLimit, Limiter, QuotaExhausted, error_info, estimate_tokens, limiter

__all__ = ["CaseRestart", "LLMClient", "LLMError", "QuotaExhausted", "cost_usd", "price_meta", "usage_summary"]

# Prices: config/prices.json (source URL and retrieval date per provider).
_PRICE_FILE = Path(__file__).resolve().parents[1] / "config" / "prices.json"
_PRICE_CFG = json.loads(_PRICE_FILE.read_text(encoding="utf-8"))
PRICES = {m: (p["input"], p["output"], p["cache_read"], p["cache_write"]) for m, p in _PRICE_CFG["models"].items()
          if p.get("input") is not None}
FREE_ONLY = {m for m, p in _PRICE_CFG["models"].items() if p.get("input") is None}  # e.g. Gemma: no paid tier


def price_meta(model: str) -> dict:
    p = _PRICE_CFG["models"].get(_base_model(model)) or _PRICE_CFG["models"].get((model or "").split("/")[-1])
    if p is None:
        return {"price_source": None, "price_date": None}
    src = _PRICE_CFG["sources"][p["source"]]
    return {"price_source": src["url"], "price_date": src["retrieved"]}


def _base_model(model: str) -> str:
    """'models/gemini-3.8-flash' or a dated version string -> the price-table key."""
    m = (model or "").split("/")[-1]
    if m in PRICES:
        return m
    best = max((k for k in PRICES if m.startswith(k)), key=len, default=m)
    return best


FALLBACK_MODELS = {"claude-sonnet-5-5"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"

Transport = Callable[[dict], dict]


class LLMError(RuntimeError):
    pass


CAPACITY_CODES = (408, 500, 502, 503, 504)


class _Unavailable(RuntimeError):
    """The model kept failing with 5xx/timeouts or per-minute 429s: try the next route model."""


class _ProviderDown(_Unavailable):
    """The provider rejected the key (401/403): skip all its links for this process."""


class CaseRestart(RuntimeError):
    """The agent's pinned model failed mid-case with a provider failure. The case restarts on the
    next chain link (agent/analyst.py); one model answers every turn of a case."""

    def __init__(self, model: str, reason: str) -> None:
        super().__init__(f"{model}: {reason}")
        self.model, self.reason = model, reason


MAX_RETRY_WAIT_S = 60.0   # a 429 asking to wait longer than this moves to the next link
_DOWN: set = set()        # providers whose key was rejected in this process
_TRANSPORTS: dict = {}


def schema_problems(obj, schema: dict, path: str = "$") -> list[str]:
    """Small JSON-Schema check for plain-JSON replies: type, required, enum, properties,
    additionalProperties, items, anyOf. Enough for this repo's schemas; Pydantic does the rest."""
    out: list[str] = []
    if "anyOf" in schema:
        if all(schema_problems(obj, s, path) for s in schema["anyOf"]):
            out.append(f"{path}: matches no allowed form")
        return out
    t = schema.get("type")
    types_ = t if isinstance(t, list) else ([t] if t else [])
    py = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float),
          "boolean": bool, "null": type(None)}
    if types_ and not any(isinstance(obj, py[x]) and not (x in ("integer", "number") and isinstance(obj, bool))
                          for x in types_):
        return [f"{path}: expected {'/'.join(types_)}"]
    if "enum" in schema and obj not in schema["enum"]:
        return [f"{path}: {str(obj)[:60]!r} is not one of the allowed values"]
    if isinstance(obj, dict):
        props = schema.get("properties", {})
        for k in schema.get("required", []):
            if k not in obj:
                out.append(f"{path}.{k}: missing")
        if schema.get("additionalProperties") is False:
            out += [f"{path}.{k}: not allowed" for k in obj if k not in props]
        for k, v in obj.items():
            if k in props:
                out += schema_problems(v, props[k], f"{path}.{k}")
    if isinstance(obj, list) and "items" in schema:
        for i, v in enumerate(obj):
            out += schema_problems(v, schema["items"], f"{path}[{i}]")
    return out


def cost_usd(model: str, usage: dict) -> Optional[float]:
    p = PRICES.get(_base_model(model))
    if p is None:
        return None
    return round((usage.get("input_tokens", 0) * p[0] + usage.get("output_tokens", 0) * p[1]
                  + (usage.get("cache_read_input_tokens") or 0) * p[2]
                  + (usage.get("cache_creation_input_tokens") or 0) * p[3]) / 1e6, 6)


def _canonical(req: dict) -> str:
    return json.dumps(req, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def anthropic_transport() -> Transport:
    import anthropic
    load_env()
    client = anthropic.Anthropic(max_retries=4, timeout=300)

    def send(req: dict) -> dict:
        req = dict(req)
        if req["model"] in FALLBACK_MODELS:
            resp = client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **req)
        else:
            resp = client.messages.create(**req)
        return resp.model_dump(mode="json", exclude_none=True)
    return send


def _make_transport(prov: str) -> Transport:
    if prov == "openai":
        from models.openai_api import openai_transport
        return openai_transport()
    if prov == "nvidia":
        from models.openai_api import nvidia_transport
        return nvidia_transport()
    if prov == "groq":
        from models.openai_api import groq_transport
        return groq_transport()
    if prov == "openrouter":
        from models.openai_api import openrouter_transport
        return openrouter_transport()
    if prov == "gemini":
        from models.gemini import gemini_transport
        return gemini_transport()
    if prov == "anthropic":
        return anthropic_transport()
    raise LLMError(f"no transport for provider {prov}")


@dataclass
class LLMClient:
    role: str                      # agent | extraction | vlm | judge
    run_id: str = "adhoc"
    transport: Optional[Transport] = None   # tests: one transport for every provider
    cache: Optional[bool] = None
    max_attempts: int = 3          # on top of the SDK's own retries: bad JSON, empty output
    model: str = ""                # single-link override: "provider:model" (or a bare model)
    provider: str = ""             # provider of the first link
    route: list = field(default_factory=list)   # tests/legacy: bare models on `provider`
    limiter: Optional[Limiter] = None
    budget: Optional[object] = None    # models.budget.Budget (MAX_RUN_USD); real network only
    unavailable_attempts: int = 3  # 5xx/timeouts (after the SDK's own retries) before moving on
    chain: list = field(default_factory=list)   # [(provider, model)]; default from config
    kind: str = ""                 # extraction pass-B kind: per-kind chain (config KIND_CHAINS)
    exclude: set = field(default_factory=set)   # models never used (judge: the plan's model)
    sticky: Optional[bool] = None  # one model per case (default: the agent role)
    journal_dir: Optional[Path] = None  # read answers from here (replay of a cached run) instead of runs/<run_id>/journal
    journal_hits: list = field(default_factory=list, repr=False)  # journal keys served (replay manifest)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _pins: dict = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if not self.chain:
            links = chain_for(self.role, self.kind)
            if self.route:  # explicit bare-model route (tests, legacy callers)
                prov = self.provider or links[0][0]
                links = [(prov, m) for m in self.route]
            if self.model:
                links = [parse_link(self.model, self.provider or links[0][0])]
            self.chain = links
        self.chain = [tuple(x) for x in self.chain]
        self.provider = self.chain[0][0]
        self.model = self.chain[0][1]
        self.route = [m for _, m in self.chain]
        if self.sticky is None:
            self.sticky = self.role == "agent"
        if self.cache is None:
            self.cache = llm_cache_on()
        if self.transport is None and self.limiter is None and \
                any(p in ("gemini", "nvidia", "groq", "openrouter") for p, _ in self.chain):
            self.limiter = limiter()  # real network on free tiers: pace it
        if self.transport is None and self.budget is None:
            from models.budget import budget
            self.budget = budget()

    def _transport_for(self, prov: str) -> Transport:
        if self.transport is not None:
            return self.transport
        with self._lock:
            if prov not in _TRANSPORTS:
                _TRANSPORTS[prov] = _make_transport(prov)
            return _TRANSPORTS[prov]

    # -- public ------------------------------------------------------------------
    def call(self, *, system: str, messages: list[dict], max_tokens: int, tools: Optional[list] = None,
             schema: Optional[dict] = None, effort: Optional[str] = None, case_id: str = "",
             purpose: str = "", validator: Optional[Callable[[dict], object]] = None) -> dict:
        """One model answer. Walks the chain on provider failures; see the module docstring."""
        reasons: list[str] = []
        pinned = self._pins.get(case_id) if self.sticky and case_id else None
        links = [pinned] if pinned else [lk for lk in self.chain if lk[1] not in self.exclude]
        for prov, model in links:
            pos = self.chain.index((prov, model)) + 1
            if self.transport is None and (prov in _DOWN or not key_configured(prov)):
                reasons.append(f"{prov}:{model}: {'key rejected' if prov in _DOWN else 'no key configured'}")
                continue
            req = self._request(prov, model, system, messages, max_tokens, tools, schema, effort)
            routing = {"route_primary": self.chain[0][1], "requested_model": model, "provider": prov,
                       "chain_position": pos, "overflow_reason": "; ".join(reasons) or None}
            hit = self._journal_get(req)
            if hit is not None:
                self._log(case_id, purpose, hit, 0.0, cached=True, journal=True, routing=hit.get("routing") or routing)
                self._pin(case_id, prov, model)
                return hit
            if self.cache:
                hit = self._cache_get(self._key(req))
                if hit is not None:
                    self._log(case_id, purpose, hit, 0.0, cached=True, routing=routing)
                    self._pin(case_id, prov, model)
                    return hit
            failure = None
            if self.limiter is not None and not self.limiter.available(model):
                failure = f"{prov}:{model}: daily limit reached"
            else:
                try:
                    resp = self._send(req, prov, model, case_id, purpose, routing, schema, validator)
                except DailyLimit as e:
                    if self.limiter is not None:
                        self.limiter.exhaust(model, str(e))
                    failure = f"{prov}:{model}: daily limit ({e})"
                except _ProviderDown as e:
                    _DOWN.add(prov)
                    failure = f"{prov}:{model}: provider unavailable ({e})"
                except _Unavailable as e:
                    failure = f"{prov}:{model}: unavailable ({e})"
            if failure is not None:
                if pinned:
                    raise CaseRestart(model, failure)
                reasons.append(failure)
                continue
            resp["routing"] = routing
            self._journal_put(req, resp)
            if self.cache and resp.get("stop_reason") in ("end_turn", "tool_use"):
                self._cache_put(self._key(req), resp)
            self._pin(case_id, prov, model)
            return resp
        msg = f"{purpose}: no model of the {self.role} chain answered: " + " | ".join(reasons)
        # out of quota or capacity on every link: the case is paused, not degraded
        raise QuotaExhausted(msg)

    def _pin(self, case_id: str, prov: str, model: str) -> None:
        if self.sticky and case_id:
            self._pins.setdefault(case_id, (prov, model))

    def pinned_model(self, case_id: str) -> Optional[str]:
        lk = self._pins.get(case_id)
        return lk[1] if lk else None

    def restart_without(self, case_id: str, model: str) -> None:
        """After CaseRestart: drop the pin and never use that model again on this client."""
        self._pins.pop(case_id, None)
        self.exclude.add(model)

    def _request(self, prov, model, system, messages, max_tokens, tools, schema, effort) -> dict:
        if prov == "groq":
            effort = GROQ_EFFORT.get(self.role, effort)  # user setting: high for the agent, else medium
        req: dict = {"model": model, "max_tokens": max_tokens,
                     "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                     "messages": messages}
        oc: dict = {}
        if effort:
            oc["effort"] = effort
        if schema is not None:
            oc["format"] = {"type": "json_schema", "schema": schema}
        if oc:
            req["output_config"] = oc
        if tools:
            req["tools"] = tools
        return req

    @staticmethod
    def _key(req: dict) -> str:
        return hashlib.sha256(_canonical(req).encode()).hexdigest()

    def _plain_json(self, model: str, prov: str = "") -> bool:
        if (prov or self.provider) != "gemini":
            return False
        from models.gemini import plain_json
        return plain_json(model)

    def _send(self, req: dict, prov: str, model: str, case_id: str, purpose: str, routing: dict,
              schema: Optional[dict], validator) -> dict:
        """Paced attempts on one model. Raises DailyLimit or _Unavailable to move on; validation
        failures are repaired on this model (never a fallback)."""
        transport = self._transport_for(prov)
        est = estimate_tokens(req)
        last: Optional[Exception] = None
        bad_output = unavailable = minute_waits = 0
        reasked = False
        while True:
            if self.budget is not None:
                self.budget.check(model, cost_usd(model, {"input_tokens": est, "output_tokens":
                                                          self.budget.expected_output(model, req["max_tokens"])}))
            reserved = self.limiter.acquire(model, est) if self.limiter is not None else 0
            t0 = time.monotonic()
            try:
                resp = transport(req)
            except Exception as e:  # noqa: BLE001 - the SDK already retried transient 5xx
                info = error_info(e)
                self._log(case_id, purpose, {"error": f"{type(e).__name__}: http {info['code']}",
                                             "quota_ids": info["quota_ids"]},
                          time.monotonic() - t0, cached=False, routing=routing)
                kind = info.get("kind")
                if kind == "auth":
                    raise _ProviderDown(f"http {info['code']}") from e
                if kind in ("model_unavailable", "too_large"):
                    raise _Unavailable(f"{kind}: http {info['code']}") from e
                if info["code"] == 429:
                    if info["per_day"]:
                        raise DailyLimit(",".join(q for q in info["quota_ids"] if "PerDay" in q)) from e
                    if info["retry_s"] is not None and info["retry_s"] > MAX_RETRY_WAIT_S:
                        raise _Unavailable(f"429 retry in {info['retry_s']:.0f} s > {MAX_RETRY_WAIT_S:.0f} s") from e
                    minute_waits += 1
                    if minute_waits > 6:
                        raise _Unavailable("repeated per-minute 429") from e
                    wait = info["retry_s"] if info["retry_s"] is not None else 30.0
                    if self.limiter is not None:
                        self.limiter.penalize(model, wait + 1)
                    else:
                        time.sleep(min(wait, 60))
                    continue
                last = e
                if info["code"] in CAPACITY_CODES or kind == "timeout":  # overloaded/timeout: retry, then next link
                    unavailable += 1
                    if unavailable >= self.unavailable_attempts:
                        raise _Unavailable(f"{type(e).__name__}: http {info['code']}") from e
                    time.sleep(min(4 * 2 ** unavailable, 30))
                    continue
                bad_output += 1  # any other error: the old retry budget, then the case degrades
                if bad_output >= self.max_attempts:
                    raise LLMError(f"{purpose}: {type(e).__name__}: {e}") from e
                time.sleep(min(2 ** bad_output, 8))
                continue
            dt = time.monotonic() - t0
            if self.limiter is not None:
                self.limiter.settle(model, reserved, (resp.get("usage") or {}).get("input_tokens", 0)
                                    + ((resp.get("usage") or {}).get("cache_read_input_tokens") or 0),
                                    (resp.get("usage") or {}).get("output_tokens", 0))
            rec = self._log(case_id, purpose, resp, dt, cached=False, routing=routing)
            if self.budget is not None:
                self.budget.record(self.run_id, model, rec.get("cost_usd"), (resp.get("usage") or {}).get("output_tokens", 0))
            if resp.get("stop_reason") == "refusal":
                raise LLMError("model refused")
            if schema is None:
                return resp
            problems = self.validate_json(resp, schema, validator)
            if not problems:
                return resp
            if self._plain_json(model, prov) and not reasked:
                # plain-JSON mode: one re-ask with the validation errors
                reasked = True
                fix = ("Your reply did not pass validation:\n- " + "\n- ".join(problems[:8])
                       + "\nReturn the corrected JSON object only, no prose, no code fences.")
                req = dict(req, messages=list(req["messages"]) + [
                    {"role": "assistant", "content": [{"type": "text", "text": self.text_of(resp)[:6000]}]},
                    {"role": "user", "content": fix}])
                est = estimate_tokens(req)
                continue
            bad_output += 1
            last = LLMError("structured output did not validate: " + "; ".join(problems[:3]))
            if bad_output >= self.max_attempts or reasked:
                raise last

    @classmethod
    def validate_json(cls, resp: dict, schema: dict, validator=None) -> list[str]:
        obj = cls.json_of(resp)
        if obj is None:
            return ["reply is not a JSON object"]
        problems = schema_problems(obj, schema)
        if not problems and validator is not None:
            try:
                validator(obj)
            except Exception as e:  # noqa: BLE001 - pydantic ValidationError or ValueError
                problems = [str(e)[:600]]
        return problems

    @staticmethod
    def text_of(resp: dict) -> str:
        return "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")

    @classmethod
    def json_of(cls, resp: dict) -> Optional[dict]:
        """The reply's JSON object. Lenient for plain-JSON models: code fences and text around
        one object are ignored."""
        text = cls.text_of(resp)
        try:
            obj = json.loads(text)
            return obj if isinstance(obj, dict) else None
        except (json.JSONDecodeError, TypeError):
            pass
        i, j = text.find("{"), text.rfind("}")
        if i < 0 or j <= i:
            return None
        try:
            obj = json.loads(text[i:j + 1])
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            return None

    # -- run journal (resume within one run; not a cross-run cache) -------------------------
    def _journal_dir(self) -> Path:
        return self.journal_dir or RUNS_DIR / self.run_id / "journal"

    def _journal_get(self, req: dict) -> Optional[dict]:
        if self.run_id == "adhoc":
            return None
        p = self._journal_dir() / f"{self._key(req)}.json"
        if p.is_file():
            try:
                hit = json.loads(p.read_text(encoding="utf-8"))
                with self._lock:
                    self.journal_hits.append(p.name)
                return hit
            except json.JSONDecodeError:
                return None
        return None

    def _journal_put(self, req: dict, resp: dict) -> None:
        if self.run_id == "adhoc":
            return
        d = self._journal_dir()
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / f"{self._key(req)}.tmp{threading.get_ident()}"
        tmp.write_text(json.dumps(resp, ensure_ascii=False), encoding="utf-8")
        tmp.replace(d / f"{self._key(req)}.json")

    # -- cache and usage log ----------------------------------------------------------
    def _cache_get(self, key: str) -> Optional[dict]:
        p = CACHE_DIR / f"{key}.json"
        if p.is_file():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return None
        return None

    def _cache_put(self, key: str, resp: dict) -> None:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_DIR / f"{key}.tmp{threading.get_ident()}"
        tmp.write_text(json.dumps(resp, ensure_ascii=False), encoding="utf-8")
        tmp.replace(CACHE_DIR / f"{key}.json")

    def usage_path(self) -> Path:
        return RUNS_DIR / self.run_id / "usage.jsonl"

    def _log(self, case_id: str, purpose: str, resp: dict, seconds: float, cached: bool,
             journal: bool = False, routing: Optional[dict] = None) -> dict:
        u = resp.get("usage") or {}
        model = resp.get("model", self.model)  # top-level model = the model that produced the message
        iters = u.get("iterations") or []
        fell_back = any(i.get("type") == "fallback_message" for i in iters)
        routing = routing or resp.get("routing") or {}
        requested = routing.get("requested_model", self.model)
        if "error" in resp:
            model = requested
        rec = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run_id": self.run_id,
               "case_id": case_id, "role": self.role, "purpose": purpose,
               "provider": routing.get("provider", self.provider),
               "route_primary": routing.get("route_primary", self.model), "requested_model": requested,
               "chain_position": routing.get("chain_position"),
               "overflow_reason": routing.get("overflow_reason"),
               "model": model, "served_by": model, "fallback": fell_back,
               "cached": cached, "journal": journal, "latency_s": round(seconds, 3),
               "input_tokens": u.get("input_tokens", 0), "output_tokens": u.get("output_tokens", 0),
               "cache_read_input_tokens": u.get("cache_read_input_tokens") or 0,
               "cache_creation_input_tokens": u.get("cache_creation_input_tokens") or 0,
               "stop_reason": resp.get("stop_reason"), "error": resp.get("error")}
        if resp.get("quota_ids"):
            rec["quota_ids"] = resp["quota_ids"]
        if resp.get("upstream_provider"):
            rec["upstream_provider"] = resp["upstream_provider"]
        if resp.get("null_strings_fixed"):
            rec["null_strings_fixed"] = resp["null_strings_fixed"]
        if resp.get("ratelimit") and not cached:
            rec["ratelimit"] = resp["ratelimit"]
        rec["thinking_tokens"] = u.get("thinking_tokens", 0)
        rec["finish_reason"] = resp.get("finish_reason")
        rec.update(price_meta(model))
        if cached:
            rec["cost_usd"] = 0.0
        elif iters:  # per-attempt usage is the billing source of truth when present
            rec["attempts"] = [{"type": i.get("type"), "model": i.get("model", model),
                                "input_tokens": i.get("input_tokens", 0), "output_tokens": i.get("output_tokens", 0)}
                               for i in iters]
            rec["cost_usd"] = round(sum(cost_usd(i.get("model", model), i) or 0 for i in iters), 6)
        else:
            rec["cost_usd"] = cost_usd(model, rec)
        p = self.usage_path()
        with self._lock:
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
        return rec


def usage_summary(run_id: str) -> dict:
    """Per-model totals from a run's usage log (input for usage_report.md)."""
    p = RUNS_DIR / run_id / "usage.jsonl"
    out: dict = {}
    if not p.is_file():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        m = out.setdefault(r["model"], {"calls": 0, "cached_calls": 0, "input_tokens": 0, "output_tokens": 0,
                                        "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
                                        "cost_usd": 0.0, "latency_s": 0.0, "errors": 0, "cases": set()})
        if r.get("journal"):
            m["journal_hits"] = m.get("journal_hits", 0) + 1
            continue
        m["calls"] += 1
        m["cached_calls"] += r["cached"]
        m["errors"] += bool(r.get("error"))
        for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
            m[k] += r[k]
        m["cost_usd"] += r["cost_usd"] or 0
        m["latency_s"] += r["latency_s"]
        m["cases"].add(r["case_id"])
    for m in out.values():
        m["cases"] = len(m["cases"])
    return out
