# ARCHITECTURE_REVIEW.md

An independent critique of TECHNICAL_ARCHITECTURE.md v1, followed by a revised architecture (v2). Where the two conflict, **v2 here supersedes v1**.
Evidence script: `docs/investigation/review_checks.py`.

---

## 0. The finding that changes the review

v1 leaned on "the probe matches 37/37 samples, so allocation is solved". **That evidence does not transfer to the scored set.**

| Check | Samples (37) | Scored (500) |
| --- | --- | --- |
| Question openings shared with samples | — | **0 of 500** (138 distinct openings) |
| "Require at least N confirmed outcomes" | 0 | **40** |
| Named reference delivery (`delivery_1963`) | 0 | **57** |
| Named ad in a rule ("test for ad_46 only if…") | 0 | **46** |
| Result-by / effective dates in text | 0 | **27** |
| Per-ad signed contribution terms | 0 | 6 |
| Peer / benchmark questions | 1 | 19 |
| Creative asks (copy, opening, timestamp, image) | 11 | 81 |
| Eligible scope with **no cap** (assumption A3) | **0** | **73** |
| Probe funds something | 32/37 | **499/500**: suspicious. It ignores text rules that should hold money. |

The scored set is dominated by templates the samples never show:

- "Where would the next spend be…" (44)
- "A past campaign report looks stronger…" (38)
- "The latest performance deck credits one creative…" (34)
- "Which additional spend can we actually use…" (34)
- "The account team credits a single creative edit…" (30)
- "The client asks whether to revise…" (20)
- "Which existing ad can we fund under the placement review…" (20)

Some rules let a creative's content decide eligibility. For example: *"Placement approval requires the shipped creative to use the football-season first-app-session explainer."*

**Consequence:** semantic reasoning about the request and the creative *does* move dollars. v1 walled the LLM off from the allocation entirely. That wall is in the wrong place.

---

## 1. Unnecessary components and complexity

| v1 item | Verdict |
| --- | --- |
| Separate request-parser LLM call *and* analyst agent | Merge partly: one small extraction call stays, because it is cheap, typed and testable. Interpretation moves into the agent (see §6). |
| Up to 6 tool turns over a **pre-stuffed** context | Contradictory: if the context already holds everything, the tools are ceremony and the traces show no retrieval. Either pre-stuff or retrieve. v2 retrieves. |
| Beta posteriors **and** Wilson intervals | Keep only Wilson for fragility notes. Beta adds explanation burden and no decision change. |
| 8-page UI spec | Over-scoped for the hours left. Five screens (§7). |
| MCP stretch goal | Drop. It earns nothing in scoring and the interview can be served by the UI. |
| Separate evaluator recomputation module | Keep, but see §8: it shares the agent's assumptions, so it is less independent than claimed. |

## 2. Weaknesses in the reasoning pipeline

1. **Missed rule = confident wrong answer.** If the parser misses "require at least 9 outcomes", the solver happily funds. Nothing downstream notices, because the validator checks *the solver's* rules. **Fix:** a coverage check. Every sentence of the question must be tagged as a definition, an ask or a constraint. Untagged sentences fail the case into repair.
2. **Conditional rules** ("only if the cohort has a settled count of zero") need evaluation against facts, not just extraction. **Fix:** typed constraints with a condition the solver evaluates on facts.
3. **Creative-gated eligibility** (case_61 template) requires reading the copy or video before allocation. v1 ran the media after the solver. **Fix:** creative checks can emit `exclude`/`require` constraints with an evidence reference, which the verifier checks against the media card.
4. **"Explain which breakdown matters"**: delivery dimensions (OS, language, age band, placement). v1 had no breakdown tool. **Fix:** a `compare_breakdown(dimension)` tool.
5. **Sub-question answering.** Samples ask for specific derived numbers (claims per $100, percentage-point cushion, max tolerable failures). v1 left these to prose. **Fix:** a `compute` tool with whitelisted formulas, so derived numbers come from code.

## 3. Sources of hallucination

| Source | v1 mitigation | Weakness | v2 fix |
| --- | --- | --- | --- |
| Numbers in rationale or findings | Regex span check after the fact | Brittle ("one in 16", "a day late", "$3 more") | The LLM writes with **fact placeholders** (`{f:ad_12@scope_110.cpo}`) and code renders them. Free numerals are allowed only if they match a `compute` result. |
| Citation IDs | Post-hoc existence check | Repairs cost calls | **Enum-constrained** `source_id` in the output schema: only IDs in this case's snapshot can be emitted |
| On-image text | VLM caption | VLMs misread small text and non-Latin scripts | Quoted text must match the OCR string (fuzzy ≥ 0.9). The VLM is used for visual semantics only. |
| Video timestamps | Card timeline | 1 fps sampling misses sub-second cuts | Force frame extraction at every `video_segment_metrics` boundary. Timestamps are an enum from card ∪ segments. |
| `held_fixed` / `varied` in analysed tests | LLM summary | Can invent controls | Derived from the `ab_tests` text by extraction, then verified; the LLM can only shorten it |
| Request-parser constraints | Pydantic validity | Valid ≠ true | Each constraint must carry a **verbatim span** from the question; the span must exist in the text |

## 4. Data retrieval bottlenecks

Volume is trivial (under 5k rows per table, 23 MB of media), so SQL speed is not a bottleneck. The real issues:

- **Per-case snapshot builds** repeat joins 500 times. Precompute all snapshots in one pass (seconds).
- **Media deduplication**: 92 video ads use only **28 distinct video files**. Cards are keyed by file hash, so differences between those ads are mostly copy and CTA. The agent must be told this, or it will invent visual differences.
- **Retrieval visibility.** Evaluators inspect "what evidence it retrieved". A pre-stuffed prompt shows none. v2 starts the agent from a **case manifest** (IDs and labels only) and requires tool calls. A code-enforced retrieval checklist (brief, facts for each scope, every comparison touching the case, the creative when the question asks) blocks `submit_plan` until it is satisfied.

## 5. Budget optimisation weaknesses

1. **73 scored cases have an eligible uncapped scope.** v1's A3 ("no cap = budget binds") would put an entire $150 into one scope on the back of a single ~$60 delivery. No sample tests this. **This is the riskiest assumption in the plan.** Before Phase 3, read those 73 requests and the briefs' testing allowances for an implied cap. If none is found, keep A3 and state it in the rationale.
2. **Linear returns.** Greedy assumes each extra dollar performs like the history. With 1–5 deliveries per scope we cannot fit response curves, so diminishing returns go in as a caveat, not a model. Correct for the contract, but the rationale should say so when the allocation exceeds about 2× observed spend.
3. **Optimality is never checked independently.** Add a **SciPy `linprog`** cross-check in the evaluator (same caps, linear objective). It is a cheap independent proof that the greedy result is optimal. OR-Tools is unnecessary.
4. **Rounding.** All 500 probe amounts are whole dollars today. Keep whole-dollar floors, and make the remainder explicit in `unallocated`.
5. **Time-dependent capacity** ("before the next operating cutoff", 34 requests) depends on `effective_on` vs `as_of` vs `decision_deadline`. A2 needs a precise rule: a limit is visible if `reported_on <= as_of`, and **applies** to spend scheduled in its effective window. The request text decides which window.

## 6. Statistical mistakes that would produce bad decisions

| Mistake | Where it bites | Guard |
| --- | --- | --- |
| Mean of per-delivery CPOs instead of Σspend/Σoutcomes | Scopes with several deliveries | Ratio of sums only. Unit test. |
| Pooling secondary rates across markets | A failing market hidden by a passing one (case_07 checks each "on its own") | Per-scope pass/fail; pooled shown only as an extra |
| Pooling deliveries with different windows or definitions | `measurement_definition` mismatches (522 rows carry one) | Pool only identical definition + window. Otherwise `partial_window` or `unavailable`. |
| Pending treated as 0, or 0/0 as 0% | Guardrail checks | `null` + `pending` / `unavailable`. Property test. |
| Simpson's paradox across breakdowns | "Which breakdown matters" questions | Show per-dimension *and* aggregate; flag direction reversals |
| Element credit from a non-isolating test | "Credits a single creative edit" (30 requests) | Isolation verdict from `changed_element` (count of changes = 1) |
| Benchmarking against incomparable peers | 19 peer requests | Goal, audience and window comparability check; otherwise "ideas only" |
| Engagement as outcome proxy | Video segment CTA clicks | Segment data picks *what to test*. Funding needs qualifying outcomes (the problem statement says this explicitly). |
| Multiple comparisons in 3-arm tests | 14 tests | Report each arm against control; no "winner" claim when the CPO difference is within Wilson noise on outcome rate |
| Ranking on noisy point estimates | n ≈ 8–20 cohorts | Follow the contract's point-estimate rule. Add a fragility note and a test proposal when the ranking would flip with ±1 outcome. |

## 7. Multimodal limitations

- 1 fps sampling misses cuts. Fix: segment-boundary frames (above).
- **Non-English media**: scopes include ko-KR, VN, IN and other locales. The workspace has Tesseract installed but language packs are unverified. Use Whisper multilingual for audio, the VLM for scripts Tesseract lacks, and record the OCR language used.
- Carousels (6 ads) need frame-indexed references.
- **Offline cards answer generic questions only.** Requests ask specific ones ("is the football-season explainer visible?", "which bundled incentive?"). Add a targeted `ask_creative(ad_id, question)` that re-queries the VLM on cached frames, cached by (file hash, question hash). That's at most ~100 extra calls across the run.
- Video-native VLM upload is not worth it: exact timestamps matter more than holistic understanding.

## 8. Evaluation blind spots

1. **Correlated errors.** The evaluator recomputes with the same A1–A7 assumptions, so an assumption error passes both. Mitigations: every assumption is gold-tested where samples cover it; the LP cross-check; a stratified manual audit of 25 scored traces (one per major template) recorded in `evaluation.md` as an audit, never fed back as labels.
2. **Gold overestimates quality.** The samples share no templates with the scored set, so report gold metrics as "development fit", never as expected score.
3. **Judge can't see media.** Give the judge the media card and OCR text for any creative claim.
4. **Judge self-preference.** Use a different provider or model family for the judge; hard gates dominate the verdict.
5. **Hard vs quality separation** (your point 2, adopted fully): `FAIL` comes only from hard gates (schema, budget, caps, eligibility, guardrail, cutoff, citation existence, numeric mismatch). Judge scores can lower `PASS` to `WARN`, never raise a `FAIL`.
6. **Coverage of asks.** Add an "unanswered sub-question" detector that maps the question's asks (from the coverage tagging) to plan fields.

## 9. Runtime and cost problems

- **Tool loops resend context every turn.** 6 turns × 8k tokens ≈ 48k input tokens per case. Use provider prompt caching for the static prefix (system prompt, tool schemas, brief) and cap at 5 turns.
- **Usage-report trap:** if the final scored run replays from our response cache, the report would show near-zero tokens, which is misleading. **The final run must be a fresh, uncached run.** The cache is for development and for the clean-room reproduction check, and the README says so.
- Rate limits: 500 cases at concurrency 6 with exponential backoff; the runner resumes, skipping finished cases.
- Budget estimate (to confirm with real prices): about 25–35k tokens per case including the judge, or 12–18M tokens for the run.

## 10. Requirements that could fail the submission

| Risk | Guard |
| --- | --- |
| `output.csv` written to `dataset/` instead of repo root | Single writer with a configured path; verify script |
| Embedded newlines or quotes break record count | `csv` module, `QUOTE_MINIMAL`; verify script counts *parsed records*, not lines |
| Non-compact JSON, `NaN`, `0` vs `null` | `json.dumps(separators=(",",":"), allow_nan=False)`; schema checks |
| Hand-editing or post-processing the CSV | Forbidden. Fix code and rerun. Runner records the code commit hash in traces. |
| `code.zip` missing `evaluation/evaluation.md`, `usage_report.md` or the **scored agent traces**, or including `dataset/`, `.env`, `.venv` | `scripts/package_submission.py` stages from an allowlist; `verify_submission.py` unzips to a clean dir and checks |
| `evaluation.md` lacking one verdict per scored case | Evaluator asserts 500 verdicts |
| Usage report not from the final run | Run ID stamped in both CSV-run traces and the report |
| `log.txt` format, or this hosted chat missing from `agent-trace.zip` | Export this claude.ai conversation and note its format in `log.txt` (hosted-chat clause in the trace instructions) |
| Secrets in traces (env dumps, headers) | Trace writer allowlists fields; grep for key patterns before zipping |
| Running out of time mid-run | Resumable runner; first valid full CSV by end of Phase 4 |

---

## 11. Alternatives compared

| Criterion | **A. v1** deterministic core + analyst | **B. Your proposal** orchestrator + capability modules (LangGraph, OR-Tools, DuckDB) | **C. LLM-first** ReAct agent with a SQL tool | **D. Deterministic + LLM prose** |
| --- | --- | --- | --- | --- |
| Decision correctness on hard rules | High | High if the modules are code | Low: arithmetic and cutoffs drift | High |
| Handles text-only rules and creative gating | **Weak** (LLM walled off) | Good | Good | Poor |
| Visible retrieval in traces | Weak (pre-stuffed) | Good | Good | None |
| Hallucination surface | Low | Medium (depends on the write path) | High | Low |
| "Not merely deterministic" requirement | Borderline | Good | Good | **Penalised** |
| Build risk in 24h | Low | Medium (framework learning, graph debugging) | Low build, high fix-up | Lowest |
| Interview story | Good | **Very good** (maps to your diagram) | Weak | Weak |
| Cost per case | Low | Medium | High | Lowest |

**Verdict:** take B's *shape*: an orchestrator agent coordinating Data Retrieval, Creative Intelligence, Performance Analysis and Experimentation, then a Decision & Optimisation Engine and Independent Validation. Implement the capability boxes as **tools over the deterministic core**, not as separate LLM agents, and put the LLM's influence on dollars through a **typed, verified constraint interface**. That gives B's agentic reasoning and interview story with A's correctness.

On B's stack candidates:

| Candidate | Decision | Reason |
| --- | --- | --- |
| LangGraph | **Not adopted (reversible)** | Our graph is 6 nodes and one loop. Checkpointing equals one file per case, streaming is an SSE endpoint. Nodes are explicit functions with typed state, so porting to LangGraph is about 100 lines if you want it for the interview. |
| DuckDB | Not adopted | Reading SQLite files needs its sqlite extension, a network download that may be blocked here; stdlib `sqlite3` already does window functions |
| Polars | Not adopted | 5k rows |
| SciPy | **Adopted** | Wilson intervals + `linprog` optimality cross-check |
| OR-Tools | Not adopted | Nothing integer- or combinatorial-hard; greedy plus the LP check covers it |
| OpenCV | **Adopted, narrowly** | Perceptual hashes for duplicate or near-duplicate frames across variants; ffmpeg does extraction |
| FastAPI, Pydantic, pytest, structured traces | Adopted | As v1 |

---

## 12. Revised architecture (v2)

```mermaid
flowchart TB
  REQ[Marketing request row] --> EXT[Request extraction<br/>small LLM · verbatim spans · coverage tags]
  EXT --> CC
  subgraph CC[Case Compiler · deterministic]
    SNAP[as_of snapshot] --> FACTS[Facts + statuses + source IDs]
    FACTS --> MAN[Case manifest<br/>IDs & labels only]
  end
  MAN --> ORC
  subgraph ORC[Orchestrator Agent · one LLM loop, ≤5 turns, retrieval checklist enforced]
    direction LR
    T1[Data Retrieval<br/>get_brief · get_delivery · query_performance]
    T2[Performance Analysis<br/>compare_breakdown · compute · get_comparison]
    T3[Creative Intelligence<br/>inspect_creative · ask_creative · list_peer_ads]
    T4[Experimentation<br/>propose_test · cost_test · what_if]
  end
  ORC -->|typed Constraints with span / evidence ref| CV[Constraint Verifier · deterministic]
  CV --> DE[Decision & Optimisation Engine<br/>capped greedy · ledger · Wilson fragility]
  DE --> ORC
  ORC -->|PlanDraft with fact placeholders + enum source IDs| VAL[Independent Validation<br/>hard gates: budget · caps · eligibility · guardrail · cutoff · citations · numbers · timestamps]
  VAL -- violations ≤2 repairs --> ORC
  VAL -- fail --> FB[Safe fallback plan]
  VAL -- ok --> REN[Renderer + CSV writer]
  FB --> REN
  REN --> OUT[(output.csv)]
  ORC -.-> TR[(traces)]
  MEDIA[(Media cards<br/>OCR · ASR · VLM · segment-boundary frames)] --> T3
  TR --> EV[Evaluator<br/>hard gates → FAIL · LP check · judge with media cards · metamorphic · stratified audit]
  OUT --> EV
  EV --> RPT[evaluation.md · usage_report.md]
  TR & OUT & RPT --> UI[CampaignIQ UI]
```

### Component justification

| Component | Why it exists | Why not simpler / more |
| --- | --- | --- |
| Request extraction (small LLM) | 138 templates and conditional rules; spans make it verifiable | Regex fails on long-tail phrasing (and is penalised). A big model is unnecessary for extraction. |
| Case Compiler | Single cutoff choke point: no leakage, exact metrics | An LLM cannot be trusted with ratios of sums and restatement logic |
| Manifest-first Orchestrator | Real, visible retrieval; one coherent reasoner | Multiple agents add calls and handoff errors without new information |
| Capability tools (4 groups) | Match the challenge's named tools and your diagram | Separate agents would re-read the same context |
| Typed constraints + verifier | The only path by which semantics move dollars, and it is audited | Letting the LLM type allocations re-opens arithmetic errors |
| Decision engine | Exact, optimal for the linear structure, explainable ledger | LP or OR-Tools in the loop: same answer, harder to explain (kept as an evaluator check) |
| Placeholder narrative + enum IDs | Removes numeric and citation hallucination at the source | Post-hoc regex checks are brittle |
| Independent validation | Hard rules fail regardless of prose quality | — |
| Fallback plan | The CSV is always complete and valid | — |
| Evaluator (hard gates, LP, judge, metamorphic, audit) | Covers retrieval, reasoning, decision; separates hard from quality | Judge alone is unreliable; gold alone is unrepresentative |
| CampaignIQ UI | Interview demonstrability: understood → retrieved → inspected → compared → allocated → checked → test next | Built from traces, so it cannot overstate what the agent did |

### What is simplified, strengthened, differentiated

- **Simplified:** no Beta model, no MCP, no LangGraph, 5 UI screens instead of 8, one agent.
- **Strengthened:** constraint interface, coverage tagging, manifest-first retrieval, placeholder rendering, enum citations, segment-boundary frames, OCR-verified quotes, LP cross-check, uncached final run, stratified audit.
- **Genuine competitive advantage:** (1) zero arithmetic or citation hallucination by construction; (2) creative and text rules that legitimately change allocations with an audit trail; (3) an evaluator that separates hard failures from quality and admits what it can't verify; (4) a UI that replays the agent's actual trace.

### UI: CampaignIQ (5 screens)

1. **Portfolio**: KPIs, objective mix, guardrail health per client.
2. **Case workspace**: what the agent understood (spec with highlighted spans) → what it retrieved (tool timeline) → allocation waterfall + constraint checks.
3. **Evidence & creatives**: scope × ad heatmap, report timeline vs cutoff, side-by-side creatives with a seekable video and segment drop-off.
4. **Experiments**: analysed tests (arm tables) and proposed tests (cost and deadline feasibility).
5. **Evaluation & observability**: verdicts, gate failures, judge scores, latency, tokens and cost.

Framework: **React (Vite + Tailwind + Recharts) served by FastAPI** if at least 8 hours remain after the CSV and evaluator are done. Otherwise Streamlit with a custom theme. The API contract is identical, so the choice can be made late.

## 13. Roadmap deltas

- Phase 2 adds a **template taxonomy** (138 openings → ~15 intent types) and a decision on the **uncapped-scope rule** after reading those 73 cases.
- Phase 3 adds the constraint schema + verifier, `compare_breakdown`, `compute`, the LP check, and segment-boundary frames.
- Phase 4 adopts manifest-first + retrieval checklist + placeholder rendering.
- Phase 7 adds hard/quality separation, the LP check, judge-with-media and the stratified audit.
- Phase 9: **the final scored run is uncached.**
