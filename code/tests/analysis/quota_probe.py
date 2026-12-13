"""Measure free-tier quota information for candidate Gemini models from the API itself.

Google's rate-limit page (aistudio.google.com/docs/rate-limits) says free-tier limits are
shown only in AI Studio, so this reads what the API returns:
  * every response: rate-limit-like HTTP headers, if any;
  * a 429: the QuotaFailure violations (quotaId, quotaMetric, quotaValue) and RetryInfo.
`--burst N` sends N tiny requests back to back to surface the per-minute limit as a 429.
Prints model names, header names/values and quota metadata only; never the key.

  .venv/bin/python -I code/tests/analysis/quota_probe.py [--burst N] model ...
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from config.settings import load_env  # noqa: E402


def parse_429(e) -> dict:
    out: dict = {"code": getattr(e, "code", None), "status": getattr(e, "status", None), "violations": [],
                 "retry_delay": None}
    det = getattr(e, "details", None) or {}
    items = (det.get("error") or {}).get("details") or []
    for d in items:
        t = d.get("@type", "")
        if t.endswith("QuotaFailure"):
            for v in d.get("violations", []):
                out["violations"].append({k: v.get(k) for k in ("quotaMetric", "quotaId", "quotaValue",
                                                                  "quotaDimensions") if v.get(k) is not None})
        elif t.endswith("RetryInfo"):
            out["retry_delay"] = d.get("retryDelay")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("models", nargs="+")
    ap.add_argument("--burst", type=int, default=1)
    ap.add_argument("--concurrent", action="store_true", help="send the burst at once (RPM probe)")
    a = ap.parse_args()
    load_env()
    from google import genai
    from google.genai import errors, types
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"),
                          http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)))
    if a.concurrent:
        from concurrent.futures import ThreadPoolExecutor

        def one(model):
            try:
                client.models.generate_content(model=model, contents="Reply with the single word: ok",
                                               config=types.GenerateContentConfig(max_output_tokens=64))
                return "ok"
            except errors.APIError as e:
                return parse_429(e) if e.code == 429 else {"code": e.code}
        for model in a.models:
            with ThreadPoolExecutor(a.burst) as ex:
                res = list(ex.map(one, [model] * a.burst))
            errs = [r for r in res if r != "ok"]
            ids = sorted({v["quotaId"] for r in errs if isinstance(r, dict) for v in r.get("violations", [])})
            print(json.dumps({"model": model, "sent": a.burst, "ok": res.count("ok"),
                              "errors": len(errs), "violated": ids,
                              "other": [r for r in errs if "violations" not in r][:3]}))
        return
    for model in a.models:
        rec: dict = {"model": model, "ok": 0, "first_429_at": None}
        for i in range(a.burst):
            t0 = time.monotonic()
            try:
                r = client.models.generate_content(
                    model=model, contents="Reply with the single word: ok",
                    config=types.GenerateContentConfig(max_output_tokens=64))
                rec["ok"] += 1
                if i == 0:
                    h = dict((r.sdk_http_response.headers or {}) if r.sdk_http_response else {})
                    rec["rate_headers"] = {k: v for k, v in h.items()
                                           if any(s in k.lower() for s in ("rate", "limit", "quota", "retry"))}
                    rec["header_names"] = sorted(h)
                    rec["served_by"] = r.model_version
                    rec["latency_s"] = round(time.monotonic() - t0, 2)
            except errors.APIError as e:
                rec["first_429_at"] = i + 1 if e.code == 429 else None
                rec["error"] = parse_429(e) if e.code == 429 else {"code": e.code, "message": str(e)[:200]}
                break
        print(json.dumps(rec))


if __name__ == "__main__":
    main()
