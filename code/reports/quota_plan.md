# Quota and spend plan (2026-12-13, cross-provider chains)

Routing (`LLM_PROVIDER=chain`, the default) is one ordered chain per stage: **Groq → OpenRouter → Gemini → NVIDIA**. Within each provider, every model that passed the probe comes before the next provider, because limits are per model. Source: `config/settings.py` `CHAINS`.

| Stage | Chain (link order) |
| --- | --- |
| Extraction (both passes) | groq openai/gpt-oss-120b* → openrouter nvidia/nemotron-3.5-super-vl:free → openrouter meta/muse-ember-1.1:free → openrouter nvidia/nemotron-3-ultra-550b-a55b:free → gemini-3.5-flash-lite → gemini-3.1-flash-lite → nvidia nemotron-3.5-super-vl-120b |
| Agent | groq openai/gpt-oss-120b* → openrouter meta/muse-ember-1.1:free → openrouter nvidia/nemotron-3.5-super-vl:free → gemini-3.5-flash-lite → gemini-3.1-flash-lite → nvidia nemotron-3-ultra-550b |
| Media (image input) | openrouter muse-ember-1.1:free → openrouter nemotron-3.5-super-vl:free → gemini-3.5-flash-lite → gemini-3.1-flash-lite → nvidia nemotron-3.5-super-vl-120b |
| Judge | same order as the agent, plus nvidia mistral-large-4 before Ultra; never the model that produced the case's plan (`exclude`) |

\* **Groq is unprobed.** The configured `GROQ_API_KEY` was rejected (`401 invalid_api_key` on `GET /openai/v1/models`, 2026-12-13). The value does not have Groq's `gsk_` key format, so it is probably a key from another service. gpt-oss-120b is in the chains as the user's named default. The client marks the provider down after the first 401 and moves on (logged).

**Fallback rules** (`models/client.py`):
- **Move to the next link** on credit or daily-limit errors, 402, a 429 whose retry delay is over 60 s, repeated 5xx, timeouts, model unavailable (404), request too large for the model (413), or a rejected key (401/403, which takes out the whole provider).
- **Never move** on validation or schema failures: those are repaired on the same model.
- **Agent:** one model per case. A provider failure mid-case raises `CaseRestart`, and the case restarts from turn 1 on the next link.
- **Logging:** every call logs `provider`, `requested_model`, `served_by`, `chain_position` and `overflow_reason`.
- **All links out:** `QuotaExhausted`, and the batch pauses with resumable state (run journal).

## Probe results (system prompt / strict JSON with nullable enum / parallel tools / image)

Probe script: `tests/analysis/nvidia_probe.py --provider groq|openrouter|nvidia`. Gemini image input was probed with the google-genai SDK, using the same 8×8 PNG.

| Provider | Model | System | Strict JSON | Parallel tools | Image | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| Groq | (all) | – | – | – | – | key rejected (401); model list not readable |
| OpenRouter | nvidia/nemotron-3.5-super-vl:free | ok | ok | ok (3 calls) | ok | upstream Nvidia; writes "None" for a null string (fixed by `null_strings`) |
| OpenRouter | meta/muse-ember-1.1:free | ok | ok | ok (3 calls) | ok | upstream Google; cleanest output; 13 s first call |
| OpenRouter | nvidia/nemotron-3-ultra-550b-a55b:free | ok | ok | **fail** (1 of 3 calls) | no image endpoint | extraction chain only |
| OpenRouter | google/gemma-4-31b-it:free | 429 | 429 | 429 | 429 | upstream "Provider returned error"; not in the chains |
| Gemini | gemini-3.5-flash-lite, gemini-3.1-flash-lite | (earlier probes) | | | ok | |
| NVIDIA | (earlier probes, below) | | | | | |

OpenRouter lists 431 models on the key, 14 of them free. The rest need credits, and the key has **$0 credits** (`/api/v1/credits`: total_credits 0).

## Rate limits per provider and model

| Provider / model | Limit | Source |
| --- | --- | --- |
| **OpenRouter key** | free tier (`is_free_tier: true`). Key spend limit $100 (`limit`, `limit_remaining` 100), but 0 credits. **`free_model_daily_requests`: limit 50/day, shared by every `:free` model**, reset at UTC midnight; 11 used on 2026-12-13 by the probes. | `GET https://openrouter.ai/api/v1/key` (read 2026-12-13) |
| OpenRouter `:free` models | **20 RPM** per model; **50 requests/day** while under 10 credits purchased all-time, 1,000/day at 10+ credits. Successful responses carry no rate-limit headers; 429s carry `X-RateLimit-Limit/Remaining/Reset`. | openrouter.ai/docs/api/reference/limits (read 2026-12-13) |
| Groq gpt-oss-120b / gpt-oss-20b | **30 RPM, 1K RPD, 8K TPM, 200K TPD** (org level). The docs page's plan label is ambiguous (free vs developer). Groq sends `x-ratelimit-*` headers on every response (requests = RPD, tokens = TPM) and `retry-after` on 429. **Not confirmed from headers yet** because the key is rejected. | console.groq.com/docs/rate-limits (read 2026-12-13) |
| Gemini flash-lite (×2) | 15 RPM / 250K TPM / 500 RPD each | AI Studio, read by the user |
| NVIDIA | ~5 RPM sustained per model (see below) | observed |

The limiter (`config/quotas.json`) now covers:
- a shared daily pool (`pools.openrouter_free`, 50);
- a total-tokens-per-day cap (`tpd`, Groq).

A per-day 429 marks a model out regardless of the local count.

**What the limits mean for a full run.** A full 500-case run needs about 885 extraction calls, about 2,000 agent turns and 500 judge calls (about 3,400 calls).
- **Groq (if the key is fixed, at the documented limits):**
  - 8K TPM is below a typical agent turn from turn 2 or 3 on (8–11K input tokens), so those turns get 413 and the case restarts on the next link.
  - 200K TPD covers about 20 cases of extraction, or about 5 cases of agent work, per day.
  - Groq would serve only a small slice unless the key is on a higher plan.
- **OpenRouter:** 50 requests/day covers about 8 agent cases or about 28 extraction cases.
- **Gemini:** 2 × 500 RPD = 1,000 calls/day.
- **NVIDIA:** takes the remainder, at ~5 RPM sustained per model (~2 calls/case/min across Ultra and Super). That is about 3–4 h for the remainder of one full run.

## Data logging / training

- **OpenRouter:** its endpoint metadata publishes no per-endpoint data policy. The docs say a free/paid "may train" setting applies per account (openrouter.ai/settings/privacy), and that an endpoint with an unclear policy is treated as one that "both retains and trains on data". **Assume every chosen `:free` endpoint may log and train on prompts.** Super-VL:free and Ultra:free are served by NVIDIA (trial terms below); muse-ember:free is served by Google (free-tier content is used to improve Google products).
- **Groq:** not assessed; no working key.
- The dataset is the hackathon's synthetic data, with no personal data.

## NVIDIA rate limits

| Source | Finding |
| --- | --- |
| Response headers | **None.** No `x-ratelimit-*` or similar header on any response: models list, probes, smoke, 500 extractions. |
| NVIDIA docs (docs.api.nvidia.com, build.nvidia.com model pages; read 2026-12-13) | No numbers. Per-model API references list only `429 "Request rate limit exceeded"` and `402 "Insufficient API credits"`. |
| Observed (extraction run, 8 workers paced at 40 RPM) | HTTP 429 began once about 36–40 requests (accepted plus in flight) fell within 60 s, on Lightning. This is consistent with a **40 RPM** limit. Whether it applies per model or per account is unknown. |
| Observed, sustained (Super-120B, 2026-12-13 07:00–12:00 IST) | Per model. Bursts of 35+ RPM pass, but after ~830 Super calls in ~50 min (15–18 RPM, ~6K reasoning tokens each) the endpoint allowed only ~1 call/min for 2 h while we stayed under 35 RPM. With adaptive pacing the run then held **~5 RPM** with 1–3 throttle 429s per 5 min. A single call answered at once after the 2 h. Treat ~5 RPM sustained per model as the planning figure. |
| Limiter config (`config/quotas.json`) | Super-120B ceiling **12 RPM**; the limiter halves a model's working RPM on a throttle 429 (once per 30 s, floor 1) and climbs back ~1 RPM per minute of successes. Other NVIDIA models: **35 RPM** per NVIDIA model (marked `assumed`, with the observation recorded). No daily cap was observed. A 429 waits and retries; a 402 pauses the run, which is resumable. |

## Credits and terms (config/prices.json)

These are from the NVIDIA API Trial Terms of Service, read 2026-12-13:
- Usage deducts trial **Credits** (§1.4).
- Use is "for limited trial purposes only and without use of the API Service or Generated Content in production" (§1.2).
- Without a Subscription, "you may only use the API Service for internal testing and evaluation purposes, not in production" (§1.4).
- NVIDIA collects "User Content and Generated Content to improve NVIDIA products and services" (§3.3).

**Accepted by the user on 2026-12-13 for this hackathon evaluation use.** NVIDIA is now last in every chain, so its ~5 RPM sustained limit matters less.

No per-token price is published, so `cost_usd` is null for NVIDIA calls. `usage_report.md` shows tokens and a **reference cost** at OpenAI list prices (agent → gpt-6.2-sol, extraction → gpt-6-luna).

## Calls and tokens per stage

All figures below are measured.

| Stage | Calls | Tokens (in / out) | Wall time |
| --- | ---: | ---: | ---: |
| Smoke, case_01 (`smoke-nvidia-2`) | 1 extract + 4 agent | 37K / 7K | 130 s |
| Extraction, 500 (`extract-500-nvidia`) | about 520 (some 429 retries) | about 3.1K / 0.45K per case | about 15 min at 35–40 RPM |
| Agent, per case (from smoke) | 3–5 turns | about 34K / 6.5K | 60–130 s of model time |

**Full 500 at 35 RPM:** the agent pass is bound by latency, not by RPM. At about 130 s per case and concurrency 4 it takes roughly 4.5 h; at concurrency 8, roughly 2.3 h, using about 15 requests a minute. Extraction takes about 15 min. If the 40 RPM limit is per account, extraction and agent together stay under it at concurrency ≤ 8.

## Judge (Phase 7): Gemini free tier

These are the limits you read from AI Studio:

| Model | RPM / TPM / RPD |
| --- | --- |
| gemini-3.5-flash-lite | 15 / 250K / 500 |
| gemini-3.1-flash-lite | 15 / 250K / 500 |
| gemma-4-26b | 30 / 16K / 14,400 |

One judge call per case means 500 calls, which fits one Pacific day (resets at 13:30 IST) in about 35 minutes. Actual cost is $0. Free-tier content is used to improve Google's products.

## History (same day)

- **OpenAI:** blocked. Every call returned `429 insufficient_quota / credit_balance_exhausted`, still after a 15-minute wait. $0 spent.
- **Gemini free tier:** carbon and neon have zero quota; hydrogen allows 20 requests a day. The rate limiter and overflow routing were built for it and are kept.

## Deadline

The deadline is still a placeholder ("[FILL IN DATE AND TIME, IST]" in the 2026-12-13 message). A full run on the chains is bound by daily quotas, not latency. Gemini resets at 13:30 IST, OpenRouter at 05:30 IST (UTC midnight), and NVIDIA has no daily reset.
