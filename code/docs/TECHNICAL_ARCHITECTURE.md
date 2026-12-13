# TECHNICAL_ARCHITECTURE.md

> **Revision 2 (2026-12-12 18:30 IST).** This file is v1. The self-review in [ARCHITECTURE_REVIEW.md](ARCHITECTURE_REVIEW.md) found that the scored requests use templates the samples never show and contain text and creative rules that change allocations. **Where the two differ, ARCHITECTURE_REVIEW.md §12 (v2) is authoritative.** Main v2 changes: manifest-first orchestrator with an enforced retrieval checklist; typed, verified constraints as the only path by which the LLM moves dollars; fact-placeholder narratives with enum-constrained citations; segment-boundary video frames; SciPy LP cross-check in the evaluator; uncached final run; CampaignIQ UI. Diagrams for v2: [ARCHITECTURE_DIAGRAMS.md](ARCHITECTURE_DIAGRAMS.md).

## 1. Design stance

**A hybrid: deterministic evidence and solver core, one tool-using LLM analyst agent, an independent validator, and an evaluator with an LLM judge.**

The candidate list of eight agents (request, brief, analytics, creative, experimentation, budget, validator, writer) is the wrong shape for this problem:

- Budget, cutoffs and limit checks are exact arithmetic. The probe reproduces 37/37 sample allocations without any model. Putting an "optimisation agent" there only adds a way to be wrong.
- Agent-to-agent chat multiplies calls (500 cases × 8 agents), creates loops, and makes traces hard to explain in the interview.
- The genuinely semantic work is reading request-specific rules, judging creative evidence, designing tests, and writing grounded explanations. That suits **one analyst agent with good tools**, not a committee.

So "agents" here are **roles with distinct contracts**. Only two of them are LLM loops.

| Responsibility | Implementation | Why |
| --- | --- | --- |
| Request understanding | **LLM, structured output** → `RequestSpec` (overrides, per-ad values, thresholds, test prices, result-by dates, reference deliveries, asks) | Free text varies across 329 distinct question texts (138 distinct openings). CSV columns stay authoritative for budget, objective and limit. |
| Brief retrieval | Deterministic tool | 30 short files, loaded whole. No vector DB. |
| Performance analytics | Deterministic tools over a **cutoff-scoped snapshot** | Exactness, provenance IDs, testability |
| Creative intelligence | **Offline VLM/ASR/OCR media cards** + LLM interpretation at decision time | Analyse each file once. Reason per case. |
| Experimentation | **LLM** designs tests. Deterministic costing and feasibility (cost, `fits_budget`, `fits_deadline`). | Design needs judgement. Feasibility needs arithmetic. |
| Budget optimisation | **Deterministic solver** (capped greedy plus an exact check), parameterised by `RequestSpec` | Matches the contract. LP adds nothing at 1–4 scopes. |
| Decision validation | **Deterministic validator** plus a bounded LLM repair loop | Hard rules must be hard |
| Response generation | **LLM, structured output** for creative recs, comparisons, evidence notes and rationale. Numbers are injected from facts, not typed by the model. | Prevents hallucinated figures |
| Evaluation | Deterministic checks + sample gold diff + **LLM-as-judge** on reasoning + metamorphic tests | Required by the contract |

## 2. High-level architecture

```mermaid
flowchart LR
  subgraph Offline["Offline, run once, cached"]
    ING[Ingest & validate<br/>8 SQLite + CSV + briefs] --> WH[(Warehouse<br/>single SQLite/DuckDB<br/>typed views)]
    MED[Media pipeline<br/>ffmpeg · OCR · ASR · VLM] --> MC[(Media cards<br/>JSON, keyed by sha256)]
  end
  subgraph Online["Per request"]
    RQ[Request row] --> RP[Request Parser<br/>LLM → RequestSpec]
    RP --> SNAP[Cutoff Snapshot Builder<br/>as_of-visible evidence]
    WH --> SNAP
    SNAP --> FACTS[Fact Table<br/>per ad×scope metrics<br/>with source IDs]
    FACTS --> SOLVER[Allocation Solver<br/>deterministic]
    FACTS --> AGENT[Analyst Agent<br/>LLM + tools]
    MC --> AGENT
    SOLVER --> AGENT
    AGENT --> DRAFT[Plan Draft<br/>structured]
    DRAFT --> VAL{Validator}
    VAL -- violations --> AGENT
    VAL -- ok --> SER[Serializer → output row]
  end
  SER --> OUT[(output.csv)]
  AGENT -. trace .-> TR[(traces/*.jsonl)]
  TR --> EVAL[Evaluator<br/>checks + judge]
  OUT --> EVAL
  EVAL --> REP[evaluation.md · usage_report.md]
  TR --> UI[Streamlit dashboard]
  OUT --> UI
```

## 3. Components

### 3.1 Warehouse (`data_pipeline/`)
- Attach all eight SQLite files read-only into one connection. Build typed views: `v_deliveries` (delivery + scope + ad), `v_outcomes_latest(as_of)` and `v_secondary_latest(as_of)` (window functions picking the latest `reported_on <= as_of`), `v_limits_effective(as_of)`.
- Split `media_path` on newlines. Resolve paths against `dataset/`. Record missing or unreadable files.
- Validation report: orphans, restatements, NULL semantics, metric-name mismatches. It runs as a test, not by hand.
- **Choice: stdlib `sqlite3` + pandas.** The data is 4.5k rows at most. DuckDB is optional, used only if the window-function views get awkward. No Polars, Spark or vector DB.

### 3.2 Cutoff Snapshot Builder (`core/snapshot.py`)
Given `(case_id, as_of)`, it returns only the records visible at the cutoff. Each record carries its `source_id` and `visible: bool`. Late records are kept in an `invisible` list with `reported_on` and `settles_on`. That list explains "arrives Jun 8, after the deadline" without ever counting those records. **Every tool reads the snapshot, never the raw tables.** This single choke point is what makes leakage testable.

### 3.3 Fact Table (`core/facts.py`)
One row per (ad, scope) and per comparison arm:

```
spend_usd, qualifying_outcomes (status), primary{name,value,unit,status},
secondary{name,value,num,den,window,status,operator,limit,meets_limit},
funnel{impressions,clicks,starts,...}, eligibility, scope_cap, ad_cap(+source),
definition_flags[], source_ids[]
```

Status logic: `confirmed` | `pending` (null count with settles_on) | `unavailable` (missing report, zero denominator, metric mismatch) | `partial_window` (window shorter than the brief requires) | `projected` (forecasts only). The primary metric is derived from `objective` plus `RequestSpec`, for example per-ad contribution terms for `net_value`.

### 3.4 Allocation Solver (`optimisation/solver.py`)
- Candidate = eligible scope ∧ confirmed outcomes > 0 ∧ secondary confirmed and passing ∧ the `RequestSpec` filters (min outcomes, excluded ads, required reference delivery, and so on).
- Ranking key by objective: CPO ascending; net value per dollar descending; confirmed outcomes descending (tie-break CPO). Ties are broken deterministically by secondary headroom, then `ad_id`.
- Greedy fill with three nested caps: per-ad limit, shared scope cap, remaining budget. Whole-dollar amounts, as in the samples (to confirm).
- It also emits an **explanation ledger**: each candidate's fate (funded / cap-bound / failed-limit / pending / ineligible / no outcomes / out-ranked) and the binding constraint. The LLM explains from this ledger. It never invents reasons.
- **Why not LP, Bayes or bandits for the allocation itself?** With 1–4 scopes and linear caps, greedy-by-efficiency is optimal for a linear objective, and it is what the scorer expects. We still compute **Wilson intervals** as *diagnostics* (v2 dropped the Beta-binomial posteriors). When a pass is fragile, e.g. 1/16 at a 9% limit, the rationale says so and the agent proposes a test. This addresses the "what would change the plan" ask without second-guessing the contract's confirmed-pass rule. Thompson-sampling exploration budgets: out of scope (no live feedback loop).

### 3.5 Media pipeline (`multimodal/`)
Runs offline once for all 88 files (23 MB), cached by `sha256(file)+pipeline_version`.

| Media | Steps | Output |
| --- | --- | --- |
| Image | Tesseract OCR (exact on-image text) → VLM caption with a fixed schema (product, people, setting, headline, offer, CTA, brand marks, notable details) | `media_card.json` |
| Carousel | Each frame as an image, plus an ordered summary | Frame index cited as the reference |
| Video | ffprobe metadata → ffmpeg frames at 1 fps plus scene-change frames → OCR per frame → **ASR on audio** (faster-whisper small, CPU) → VLM over timestamped frame strips | Timeline `[{t_start,t_end,visual,on_screen_text,speech}]`, first product-demo time, CTA appearance time |

At decision time the agent calls `inspect_creative(ad_id)` and gets the card, joined with `video_segment_metrics` for that delivery (drop-off and CTA clicks per window). Timestamps cited in outputs must exist in the card's timeline or the segment table. The validator checks this.

**Model comparison for VLM work (final pick after a 10-file bake-off in Phase 5):**

| Option | Quality | Cost/latency | Ops risk |
| --- | --- | --- | --- |
| Hosted frontier VLM (Claude / GPT / Gemini) | Highest. Reads small on-image text well. | ~88 files × a few calls, done once, so negligible | Needs a key. Cache makes reruns free. |
| Open VLM on CPU (Qwen2.5-VL-3B, Moondream) | Adequate for captions, weaker OCR | Slow on 2 cores but feasible once | No key, fully reproducible |
| OCR + ASR only | Exact text, no visual semantics | Fast | Misses "demo appears late" |

Recommendation: hosted VLM + Tesseract + faster-whisper, with cached cards committed to `code/cache/` so the scored run never repeats media inference.

### 3.6 Analyst Agent (`agent/`)
One LLM loop per case with a **budget of at most 5 tool turns** (v2) and a hard token ceiling.

Context given up front (compact, about 2–4k tokens): the `RequestSpec`, the brief summary, the solver result and ledger, the fact table as a compact table, and the list of available comparisons and creatives.

Tools (native function calling, JSON-schema typed):

| Tool | Returns |
| --- | --- |
| `get_brief(campaign_id)` | Brief text and parsed criteria |
| `query_performance(filters)` | Fact rows plus source IDs (snapshot-scoped) |
| `get_delivery(delivery_id)` | Raw delivery, outcome and secondary rows incl. invisible-with-settle-dates |
| `get_comparison(comparison_id)` | Arms, deliveries, pooled metrics per arm, `changed_element`, `held_fixed`, isolation verdict |
| `inspect_creative(ad_id)` | Media card + copy + CTA + segment metrics |
| `list_peer_ads(campaign_id)` | Peer creatives + comparability flags (goal / audience / window) |
| `what_if(change)` | Re-runs the solver or a metric under a hypothetical (one more return, a pending arm clears, +$1 budget) |
| `cost_test(arms, price_per_arm, fees, result_by)` | Estimated cost, available-for-test, `fits_budget`, `fits_deadline` |
| `submit_plan(draft)` | Triggers the validator. Returns violations or OK. |

Output: a `PlanDraft` (Pydantic) with creative recs, comparisons, evidence notes and the rationale. The **allocation and every metric value are copied from the solver and facts by code**, not by the model. The model chooses *which* facts to cite and *what they mean*.

### 3.7 Validator (`core/validator.py`)
Deterministic. It rejects on:
- Allocation ≠ solver output, or Σ alloc + unallocated ≠ budget, or a cap or eligibility breach
- A cited `source_id` that does not exist or is invisible at `as_of`
- A number in the rationale or findings that does not match a fact (numeric spans are extracted and checked against the fact set within rounding)
- A creative `reference` timestamp absent from the card or segment table
- A comparison crediting an element that the test did not isolate (`varied` vs. `changed_element` check)
- A proposed test without `decision_rule`, or a missing cost or deadline field when the request gave prices or dates
- Schema problems (JSON arrays of objects, `null` vs `0`)

It allows at most 2 repair rounds. If repair fails, the case falls back to a **safe template plan**: the solver allocation, facts-derived metrics, citations from the ledger and a templated rationale. The flag goes into the trace and into the evaluator. The CSV is always complete.

## 4. Interaction and data flow

```mermaid
sequenceDiagram
  participant R as Runner
  participant P as Request Parser (LLM)
  participant S as Snapshot+Facts
  participant O as Solver
  participant A as Analyst Agent (LLM)
  participant T as Tools
  participant V as Validator
  R->>P: request row + brief header
  P-->>R: RequestSpec (validated Pydantic)
  R->>S: case_id, as_of, RequestSpec
  S-->>R: facts + invisible list + source ids
  R->>O: facts, caps, RequestSpec
  O-->>R: allocation + ledger
  R->>A: compact context
  loop ≤6 turns
    A->>T: tool call
    T-->>A: snapshot-scoped result
  end
  A->>V: submit_plan(draft)
  alt violations
    V-->>A: list (≤2 repairs)
  else ok
    V-->>R: validated plan
  end
  R->>R: serialize row, append trace
```

## 5. Error handling

```mermaid
flowchart TD
  X[LLM call] -->|timeout / 5xx| RT[Retry with backoff ×3]
  RT -->|still failing| FB1[Mark case degraded → deterministic parser for CSV fields + template narrative]
  X -->|invalid JSON| RS[Re-ask with schema error ×2] -->|fail| FB1
  TL[Tool error] --> TE[Return structured error to agent; count toward turn budget]
  LOOP[Turn budget hit, 5 turns] --> FORCE[Force submit_plan with current draft]
  VAL[Validator fail after 2 repairs] --> FB2[Safe template plan]
  MEDIA[Unreadable media] --> MC[Card status=unreadable; agent told explicitly; no creative claims]
```

Every degradation is recorded in the trace and counted in `evaluation.md`. Nothing fails silently.

## 6. Model strategy and routing

Provider-agnostic adapter (`models/client.py`) behind one interface. Usage is logged per call (provider, model, input and output tokens, latency, cache hit).

| Task | Model tier | Calls / case |
| --- | --- | --- |
| Request parsing | Small, fast model (e.g. `claude-haiku-5-5` or equivalent) | 1 |
| Analyst agent | Strong reasoning model (e.g. `claude-sonnet-5-5` or equivalent) | 1–5 turns, typically 3 |
| Repair | Same as the agent | 0–2 |
| Media cards (offline) | VLM | about 2 per file, once |
| Judge (evaluator) | A **different** model or provider from the agent where available | 1 per case |

Estimated cost: ~4–6 calls and ~15–25k tokens per case, so roughly 10M tokens for the full run. Exact prices will be filled into `usage_report.md` from the provider's price sheet at run time. **Determinism:** temperature 0, prompt and response cache keyed on `sha256(model, prompt, tools)`, so reruns replay exactly. The README will document the remaining nondeterminism (provider-side changes on a cache miss).

## 7. Technology choices

| Need | Choice | Rejected | Reason |
| --- | --- | --- | --- |
| Language | Python 3.11 | — | Ecosystem, starter is Python |
| Orchestration | **Plain Python state machine** | LangGraph, LangChain, CrewAI | Linear pipeline plus one bounded tool loop. A framework adds abstraction and debugging cost with no capability gain. Easier to explain and trace. |
| Schemas | **Pydantic v2** | dataclasses | Validation + JSON Schema for tool and structured output |
| Data | sqlite3 + pandas | DuckDB (optional), Polars, vector DB | Tiny data. Briefs fit in context. |
| Stats | scipy (Wilson; linprog in the evaluator) | PyMC, Beta posteriors | Closed forms suffice |
| Media | ffmpeg, Tesseract, faster-whisper, hosted VLM | Video-native LLM upload | Timestamps must be exact and cached |
| API | **FastAPI** `/plan`, `/run`, `/cases/{id}` | — | "Run through its API" requirement. Shared by the CLI and the UI. |
| UI | **Streamlit** (custom theme + Plotly) | React + Vite | Same polish ceiling for a data dashboard at about a third of the build time. Python-only. Reads the same traces. |
| Tool protocol | Native function calling | MCP | MCP gives the scored run nothing. Optional stretch: expose the same tools over MCP for the demo or interview. |
| Tests | pytest + hypothesis | — | Property tests for solver invariants |

## 8. Evaluation architecture (summary, details in EVALUATION_STRATEGY.md)

```mermaid
flowchart LR
  TR[(traces)] --> D[Deterministic checks<br/>schema·budget·caps·cutoff·citations·numbers]
  OUT[(output.csv)] --> D
  GOLD[(37 samples)] --> G[Gold diff<br/>alloc·status·refs recall]
  OUT --> G
  TR --> J[LLM judge<br/>evidence→claim support,<br/>test design, causality]
  PAIRS[171 twin requests] --> M[Metamorphic tests]
  D & G & J & M --> V[Per-case verdict] --> R[evaluation.md]
  TR --> U[usage_report.md]
```
