"""Per-model free-tier pacing: requests/minute, input tokens/minute and requests/day.

* Limits come from config/quotas.json (numbers from the project's AI Studio rate-limit page,
  with source and date). A model not in the file is not paced.
* RPM and TPM are sliding 60-second windows, shared by all threads of the process. A request
  waits until it fits. TPM uses an estimate before the call and the real prompt token count
  after it.
* RPD is counted per Pacific day (Google resets daily quotas at midnight America/Los_Angeles)
  and persisted in code/runs/quota_state.json, so a restarted or resumed run knows what is
  left. A daily-limit 429 from the API marks the model exhausted for the day even if the
  local count disagrees (the API is the authority).
* A per-minute 429 blocks the model for the server's retryDelay.
* `DailyLimit` tells the caller to move to the next model of the route; models/client.py raises
  `QuotaExhausted` when every model of a route is out, and the batch runner pauses.
"""
from __future__ import annotations

import json
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from config.settings import CODE_DIR, RUNS_DIR

QUOTA_FILE = CODE_DIR / "config" / "quotas.json"
STATE_FILE = RUNS_DIR / "quota_state.json"
PACIFIC = ZoneInfo("America/Los_Angeles")
WINDOW = 60.0


class DailyLimit(RuntimeError):
    """This model has no requests left today (local count or the API said so)."""


class QuotaExhausted(RuntimeError):
    """Every model of a route is out of daily quota (or unavailable): pause and resume later."""


def pacific_day(now: Optional[float] = None) -> str:
    return datetime.fromtimestamp(now if now is not None else time.time(), PACIFIC).date().isoformat()


def next_reset_utc(now: Optional[float] = None) -> str:
    d = datetime.fromtimestamp(now if now is not None else time.time(), PACIFIC)
    nxt = datetime(d.year, d.month, d.day, tzinfo=PACIFIC).timestamp() + 86400
    return datetime.fromtimestamp(nxt, ZoneInfo("UTC")).isoformat(timespec="minutes")


def estimate_tokens(req: dict) -> int:
    """Conservative input-token estimate for pacing (about 3 characters per token)."""
    return len(json.dumps({k: v for k, v in req.items() if k != "max_tokens"}, default=str)) // 3 + 50


@dataclass
class Limits:
    rpm: int
    tpm: int
    rpd: int
    tpd: int = 0          # total tokens per day (Groq); 0 = not limited
    pool: str = ""        # shared daily request pool (OpenRouter: all :free models of a key)


class Limiter:
    def __init__(self, quota_file: Path = QUOTA_FILE, state_file: Path = STATE_FILE, clock=time.time,
                 sleep=time.sleep) -> None:
        cfg = json.loads(Path(quota_file).read_text(encoding="utf-8"))
        saf = cfg.get("safety", {})
        self.cfg = cfg
        self.limits = {m: Limits(max(0, int(v["rpm"] * saf.get("rpm", 1.0))), int(v["tpm"] * saf.get("tpm", 1.0)),
                                 int(v["rpd"] * saf.get("rpd", 1.0)), int(v.get("tpd", 0) * saf.get("tpm", 1.0)),
                                 v.get("pool", ""))
                       for m, v in cfg["models"].items()}
        self.pools = {k: int(v["rpd"]) for k, v in (cfg.get("pools") or {}).items()}
        self.state_file = Path(state_file)
        self.clock, self.sleep = clock, sleep
        self._lock = threading.Lock()
        self._req: dict[str, deque] = {}
        self._tok: dict[str, deque] = {}
        self._blocked_until: dict[str, float] = {}
        # Adaptive pacing (AIMD): the working RPM starts at the configured ceiling, halves on a
        # per-minute 429 (at most once per 30 s) and climbs back ~1 RPM per minute of successes.
        # Needed because some endpoints throttle on a longer window than a minute (NVIDIA, 2026-12-13).
        self._rate: dict[str, float] = {}
        self._last_cut: dict[str, float] = {}
        self._state = self._load()

    # -- persisted daily state -----------------------------------------------------
    def _load(self) -> dict:
        day = pacific_day(self.clock())
        st = None
        if self.state_file.is_file():
            try:
                st = json.loads(self.state_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                st = None
        if not st or st.get("day") != day:
            st = {"day": day, "models": {}}
            seed_day = self.cfg.get("used_before_tracking_day")
            if seed_day == day:
                for m, n in (self.cfg.get("used_before_tracking") or {}).items():
                    st["models"][m] = {"requests": int(n), "input_tokens": 0, "exhausted": None}
        return st

    def _roll(self) -> None:
        if self._state["day"] != pacific_day(self.clock()):
            self._state = {"day": pacific_day(self.clock()), "models": {}}

    def _save(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(f".tmp{threading.get_ident()}")
        tmp.write_text(json.dumps(self._state, indent=1), encoding="utf-8")
        tmp.replace(self.state_file)

    def _m(self, model: str) -> dict:
        return self._state["models"].setdefault(model, {"requests": 0, "input_tokens": 0, "exhausted": None})

    # -- queries -----------------------------------------------------------------------
    def known(self, model: str) -> bool:
        return model in self.limits

    def _out_reason(self, model: str, lim: "Limits") -> Optional[str]:
        """Why the model has nothing left today (None if it has)."""
        m = self._m(model)
        if m["exhausted"]:
            return m["exhausted"]
        if lim.rpd <= 0 or m["requests"] >= lim.rpd:
            return "local daily count reached"
        if lim.tpd and m.get("tokens", 0) >= lim.tpd:
            return "local daily token count reached"
        if lim.pool and lim.pool in self.pools:
            pm = self._m("pool:" + lim.pool)
            if pm["exhausted"] or pm["requests"] >= self.pools[lim.pool]:
                return f"shared daily pool {lim.pool} used up"
        return None

    def available(self, model: str) -> bool:
        with self._lock:
            self._roll()
            lim = self.limits.get(model)
            if lim is None:
                return True
            return self._out_reason(model, lim) is None

    def remaining(self) -> dict:
        with self._lock:
            self._roll()
            out = {}
            for model, lim in self.limits.items():
                m = self._state["models"].get(model, {"requests": 0, "exhausted": None})
                out[model] = {"rpd": lim.rpd, "used": m["requests"],
                              "left": 0 if m.get("exhausted") else max(0, lim.rpd - m["requests"]),
                              "exhausted": m.get("exhausted")}
            return {"day": self._state["day"], "next_reset_utc": next_reset_utc(self.clock()), "models": out}

    # -- pacing --------------------------------------------------------------------------
    def acquire(self, model: str, est_tokens: int) -> int:
        """Block until a request fits the model's minute windows; count it against the day.
        Returns the token reservation to pass to settle(). Raises DailyLimit."""
        lim = self.limits.get(model)
        if lim is None:
            return 0
        while True:
            with self._lock:
                self._roll()
                m = self._m(model)
                why = self._out_reason(model, lim)
                if why:
                    if not m["exhausted"]:
                        m["exhausted"] = why
                        self._save()
                    raise DailyLimit(f"{model}: {why}")
                now = self.clock()
                rq = self._req.setdefault(model, deque())
                tq = self._tok.setdefault(model, deque())
                while rq and now - rq[0] >= WINDOW:
                    rq.popleft()
                while tq and now - tq[0][0] >= WINDOW:
                    tq.popleft()
                used = sum(t for _, t in tq)
                waits = [self._blocked_until.get(model, 0) - now]
                rpm = max(1, int(self._rate.get(model, lim.rpm)))
                if len(rq) >= rpm:
                    waits.append(rq[len(rq) - rpm] + WINDOW - now)  # the window holds < rpm once this expires
                if tq and used + est_tokens > lim.tpm:
                    # wait until enough of the window has expired (a lone request may exceed tpm)
                    need, freed = used + est_tokens - lim.tpm, 0
                    for t0, t in tq:
                        freed += t
                        if freed >= need:
                            waits.append(t0 + WINDOW - now)
                            break
                    else:
                        waits.append(tq[-1][0] + WINDOW - now)
                wait = max(waits)
                if wait <= 0:
                    rq.append(now)
                    tq.append([now, est_tokens])
                    m["requests"] += 1
                    if lim.pool:
                        self._m("pool:" + lim.pool)["requests"] += 1
                    self._save()
                    return est_tokens
            self.sleep(min(max(wait, 0.05), 65.0))

    def settle(self, model: str, reserved: int, actual_input_tokens: Optional[int], output_tokens: int = 0) -> None:
        """Replace the estimate with the real prompt token count in the minute window; count the
        call's input + output tokens against the day (tpd)."""
        if model not in self.limits or actual_input_tokens is None:
            return
        with self._lock:
            for entry in reversed(self._tok.get(model, ())):
                if entry[1] == reserved:
                    entry[1] = actual_input_tokens
                    break
            self._m(model)["input_tokens"] += actual_input_tokens
            self._m(model)["tokens"] = self._m(model).get("tokens", 0) + actual_input_tokens + (output_tokens or 0)
            rate = self._rate.get(model, self.limits[model].rpm)
            self._rate[model] = min(float(self.limits[model].rpm), rate + 1.0 / max(rate, 1.0))
            self._save()

    def rate(self, model: str) -> Optional[float]:
        """Current working RPM (None for an unknown model)."""
        lim = self.limits.get(model)
        return None if lim is None else self._rate.get(model, float(lim.rpm))

    def penalize(self, model: str, seconds: float, throttled: bool = True) -> None:
        """Block the model for `seconds`; on a throttle 429 also halve its working RPM."""
        with self._lock:
            now = self.clock()
            self._blocked_until[model] = max(self._blocked_until.get(model, 0), now + seconds)
            lim = self.limits.get(model)
            if throttled and lim is not None and now - self._last_cut.get(model, -1e9) >= 30:
                self._rate[model] = max(1.0, self._rate.get(model, float(lim.rpm)) / 2)
                self._last_cut[model] = now

    def exhaust(self, model: str, reason: str) -> None:
        with self._lock:
            self._roll()
            self._m(model)["exhausted"] = reason
            self._save()


_GLOBAL: Optional[Limiter] = None
_GLOCK = threading.Lock()


def limiter() -> Limiter:
    global _GLOBAL
    with _GLOCK:
        if _GLOBAL is None:
            _GLOBAL = Limiter()
        return _GLOBAL


BILLING_CODES = ("insufficient_quota", "credit_balance_exhausted", "billing_hard_limit_reached")


def error_info(e: Exception) -> dict:
    """HTTP code, whether a 429 is a daily limit, and the server's retry delay (seconds)."""
    code = getattr(e, "status_code", None)
    if not isinstance(code, int):
        code = getattr(e, "code", None)
    out = {"code": code if isinstance(code, int) else None, "per_day": False, "retry_s": None, "quota_ids": []}
    if getattr(e, "code", None) in BILLING_CODES or getattr(e, "type", None) in BILLING_CODES:
        # OpenAI: no credit / billing quota. Not a minute window: stop at once (treated like a daily limit)
        out["quota_ids"].append(f"{getattr(e, 'type', None) or getattr(e, 'code', None)}:{getattr(e, 'code', None)} (PerDay-like: billing)")
    det = getattr(e, "details", None) or {}
    items = (det.get("error") or {}).get("details") or [] if isinstance(det, dict) else []
    for d in items:
        t = d.get("@type", "")
        if t.endswith("QuotaFailure"):
            out["quota_ids"] += [v.get("quotaId", "") for v in d.get("violations", [])]
        elif t.endswith("RetryInfo") and str(d.get("retryDelay", "")).endswith("s"):
            try:
                out["retry_s"] = float(d["retryDelay"][:-1])
            except ValueError:
                pass
    if out["code"] == 402:  # NVIDIA: "Insufficient API credits"
        out["quota_ids"].append("http 402 insufficient credits (PerDay-like: billing)")
        out["code"] = 429  # handled as a quota stop by models/client.py
    # Chat Completions providers (Groq, OpenRouter): retry-after / X-RateLimit-Reset headers and
    # the error text say whether a 429 is a per-day limit.
    headers = {}
    resp = getattr(e, "response", None)
    try:
        headers = {k.lower(): v for k, v in dict(getattr(resp, "headers", None) or {}).items()}
    except Exception:  # noqa: BLE001 - reporting only
        headers = {}
    if out["retry_s"] is None and headers.get("retry-after"):
        try:
            out["retry_s"] = float(headers["retry-after"])
        except ValueError:
            pass
    if out["retry_s"] is None and headers.get("x-ratelimit-reset"):
        try:  # OpenRouter: epoch milliseconds
            out["retry_s"] = max(0.0, float(headers["x-ratelimit-reset"]) / 1000 - time.time())
        except ValueError:
            pass
    text = str(e).lower()
    if out["code"] == 429 and any(s in text for s in DAILY_TEXT):
        out["quota_ids"].append("429 per-day limit (PerDay-like: from the error text)")
    out["per_day"] = any("PerDay" in q for q in out["quota_ids"])
    if out["code"] == 429 and not out["quota_ids"] and getattr(e, "status_code", None) == 429:
        out["retry_s"] = out["retry_s"] or 20.0  # OpenAI rate limit after the SDK's own retries
    # provider failures that move the call to the next chain link (models/client.py)
    name = type(e).__name__
    if out["code"] in (401, 403):
        out["kind"] = "auth"                # key rejected: the whole provider is out for this process
    elif out["code"] == 404 or "model_not_found" in text or "decommissioned" in text:
        out["kind"] = "model_unavailable"
    elif out["code"] == 413:
        out["kind"] = "too_large"           # e.g. Groq: request above the model's tokens-per-minute
    elif name in ("APITimeoutError", "APIConnectionError", "Timeout", "ReadTimeout", "ConnectTimeout"):
        out["kind"] = "timeout"
    else:
        out["kind"] = None
    return out


# Error text of per-day limits: Groq ("tokens per day (TPD)", "requests per day (RPD)"),
# OpenRouter ("free-models-per-day").
DAILY_TEXT = ("per day", "per-day", "(tpd)", "(rpd)", "free-models-per-day")
