# TECHNOLOGY_COMPARISON.md

Selection rule: adopt a technology only if it improves decision quality, reliability, debuggability or demo value for **this** dataset (under 5k rows per table, 23 MB media, 500 requests, 24 hours).

| Layer | Candidates evaluated | Decision | Justification |
| --- | --- | --- | --- |
| Language | Python, TypeScript | **Python 3.11** | Starter is Python; data, media and LLM SDKs |
| Orchestration | LangGraph, LangChain, CrewAI, plain Python | **Plain Python state machine** (reversible) | 6 nodes and one loop. Checkpointing equals a file per case, streaming is SSE. Easier to debug and explain. Porting to LangGraph is about 100 lines if wanted. |
| Schemas / structured output | Pydantic v2, dataclasses, TypedDict | **Pydantic v2** | Validation plus JSON Schema for tools and outputs; enum-constrained source IDs |
| Tool protocol | Native function calling, MCP | **Native function calling** | MCP adds nothing to the scored run |
| Data access | sqlite3, DuckDB, pandas, Polars | **sqlite3 + pandas** | DuckDB needs its sqlite extension (a network download that may be blocked); Polars is unnecessary at this size |
| Retrieval | Vector DB (Milvus, Chroma), BM25, direct lookup | **Direct keyed lookup** | Everything joins on IDs; 30 briefs ≈ 3.5k words fit in context |
| Optimisation | Greedy, SciPy linprog, OR-Tools, PuLP | **Greedy in the engine + SciPy linprog in the evaluator** | Linear objective with nested caps: greedy is optimal and matches the contract; the LP gives an independent proof |
| Statistics | Wilson, Beta-binomial, bootstrap, bandits | **Wilson intervals** | Fragility notes only; no live feedback loop for bandits |
| Images | Hosted VLM, Qwen2.5-VL-3B, Moondream, OCR only | **Hosted VLM + Tesseract OCR** (bake-off on 10 files) | Exact text from OCR, visual semantics from the VLM; run once and cache |
| Video | Video-native LLM, frames + VLM, OpenCV | **ffmpeg frames (1 fps + scene + segment boundaries) + VLM; OpenCV perceptual hash** | Exact timestamps; dedupe of 28 distinct videos across 92 ads |
| Audio | faster-whisper, hosted ASR | **faster-whisper (small, multilingual, CPU)** | Videos have audio; offline and reproducible |
| LLMs | Claude, GPT, Gemini, open models | **Provider adapter (Gemini routed, 2026-12-13)**: `google-genai` SDK; agent, Phase 5 images and Phase 7 judge on the strongest available Gemini model, extraction on Gemini Flash. Anthropic path kept and stub-tested (`LLM_PROVIDER=anthropic`). The judge shares the agent's model family unless another provider's key is added; the evaluation report must say so | Only a Gemini key is available. Model IDs come from the key's `models.list()`, prices from Google's price list (config/prices.json, with source and date) |
| Backend | FastAPI, Flask | **FastAPI** | "Run through its API"; SSE for the UI |
| Frontend | Streamlit, React (Vite + Tailwind + Recharts) | **React if ≥ 8h remain after CSV + evaluator, else Streamlit** | Same API contract, so the choice can be made late |
| Testing | pytest, hypothesis | **Both** | Unit, property and integration tests |
| Observability | LangSmith, OpenTelemetry, JSONL traces | **JSONL traces + usage log** | Shipped inside code.zip; read by the evaluator and UI |
| Infra | Docker, Kafka, Kubernetes, Neo4j | **None** | No workload justifies them |

## NVIDIA routing for testing (2026-12-13, current)

Decision: test on the NVIDIA API Catalog (NVIDIA_API_KEY; OpenAI had no credit). Provider "nvidia"
reuses `models/openai_api.py` in Chat Completions mode against https://integrate.api.nvidia.com/v1
(NVIDIA documents only /v1/chat/completions). OpenAI and Gemini paths are unchanged.

| Role | Model | Why (live probe, tests/analysis/nvidia_probe.py) |
| --- | --- | --- |
| extraction | nvidia/nemotron-3.5-lightning-30b-a3b | user's choice; strict JSON schema with nullable enum OK; thinking switched off (it ignores reasoning_effort and can spend 8000/8000 tokens thinking) |
| agent | nvidia/nemotron-3-ultra-550b-a55b | strongest model passing system prompt, strict JSON and parallel function calling (3 calls in one turn); 1-3 s on probes; 1M context (model page) |
| media (Phase 5) | nvidia/nemotron-3.5-super-vl-120b-a12b | fastest model passing the image check (answers as private/nvidia/nemotron-3.5-super-120b-a12b; logged) |
| judge (Phase 7) | Gemini free tier | different family |

Adapter notes: strict schemas sent as response_format json_schema / strict tools; Nemotron models
write the string "None" for nullable free-text tool arguments, which the adapter turns into null
(counted in usage.jsonl as null_strings_fixed). No rate-limit headers; NVIDIA publishes no limits
or per-token prices for the trial (terms in config/prices.json). A 402 (no credits) pauses the run.

## OpenAI routing for testing (2026-12-13, supersedes the Gemini routing below for the agent)

Decision: test on OpenAI (OPENAI_API_KEY added); Gemini kept, unused for now, as the cross-family
Phase 7 judge. Model IDs from the key's `models.list()` (94 models); positioning and prices from
developers.openai.com/api/docs/models and /pricing, read 2026-12-13 (config/prices.json).

| Role | Model | Why | $/1M in · cached · out |
| --- | --- | --- | --- |
| agent | gpt-6.3-astra | OpenAI's flagship reasoning model; function calling, Structured Outputs, image input | 8 · 0.40 · 40 |
| extraction | gpt-6-luna | cheapest current model, built for focused high-volume work; strict Structured Outputs | 0.10 · 0.01 · 0.50 |
| media (Phase 5) | gpt-6.1-terra | positioned for visual reasoning at 1/8 of Astra's price | 1 · 0.05 · 5 |
| judge (Phase 7) | Gemini (gemini-3.5-flash-lite route, provisional) | different family from the agent | free tier |

Adapter (`models/openai_api.py`, openai==3.68.0, Responses API): stateless (`store=False`), reasoning
items replayed with `encrypted_content`; strict schemas adapted in the adapter (all keys required,
optional → nullable, `additionalProperties: false`, nullable enums keep `null`); parallel tool calls;
`response.model` logged as the answering model; rate-limit headers logged when present; a 429
"no credits" (`insufficient_quota`) pauses the run at once. Spending guard: `MAX_RUN_USD`
(`models/budget.py`). Status 2026-12-13: blocked, the account has no API credit (see quota_plan.md).

## Gemini routing (2026-12-13)

| Role | Model | Why |
| --- | --- | --- |
| Agent, Phase 5 image analysis, Phase 7 judge | `gemini-4-carbon` (pending: this key's free tier has no quota for it; see log.txt) | Google's models page: "Our strongest reasoning model". The only Pro-named text model (gemini-3.1-pro-preview) is not offered to this key; gemini-2.5-pro is deprecated |
| Extraction | `gemini-3.8-flash` | Newest Flash, "Stable"; function calling and structured outputs verified live with nullable enums |

Prices (USD per 1M tokens, paid tier, Standard; aistudio.google.com/docs/pricing, retrieved 2026-12-13): carbon 4 / 20 / 0.20 cache read; 3.8-flash 0.75 / 3.75 / 0.075 through 2026-12-31, then double; hydrogen 1.50 / 7.50 / 0.075. The adapter (models/gemini.py) maps strict tools to function-calling mode VALIDATED and rewrites nullable enums to `anyOf` (both forms were accepted live). `google-genai==3.9.0`.
