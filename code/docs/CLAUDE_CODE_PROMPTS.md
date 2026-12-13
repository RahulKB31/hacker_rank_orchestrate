# Prompts for Claude Code

Use with `CLAUDE.md` at the repo root (loaded automatically). Start Claude Code from the repo root. Paste one prompt per phase; review the report before sending the next.

---

## Prompt 0: kickoff (Phase 2, data and ingestion)

```text
We're starting implementation of CampaignIQ for HackerRank Orchestrate December 2026.

First, orient yourself without writing code:
1. Read CLAUDE.md, AGENTS.md, problem_statement.md, SUBMISSION.md and dataset/output_json.md.
2. Read code/docs/README.md and then the docs in the order it lists. Treat ARCHITECTURE_REVIEW.md §12 (v2) as authoritative.
3. Run the investigation scripts in code/docs/investigation/ against dataset/ and confirm their numbers still hold (especially probe_alloc.py = 37/37).
4. Append the session-start entry and this turn's entry to log.txt per AGENTS.md.

Then implement Phase 2 (data and ingestion) from IMPLEMENTATION_ROADMAP.md, including the v2 deltas:
- data_pipeline/warehouse.py: read-only attach of all 8 SQLite files, typed views, newline-split media paths
- data_pipeline/validate_data.py → reports/data_validation.md
- core/snapshot.py: as_of visibility, latest-restatement selection, invisible list with settle dates
- Tests: view correctness, media path split, leakage (nothing after as_of), restatement selection, plus a pytest port of probe_alloc.py marked `fast`
- Template taxonomy: group the 138 scored question openings into ~15 intent types with counts and one example each → reports/template_taxonomy.md
- Investigation of the riskiest assumption: read all 73 scored cases with an eligible scope whose max_spend_usd is NULL, plus their briefs, and report whether anything implies a cap → reports/uncapped_scopes.md
- Re-check assumptions A2 (future-effective ad limits, 68 rows) and A4 (remaining_capacity units, 18 rows) against the data → append findings to reports/data_validation.md

Do not call any LLM yet. Do not start Phase 3.

When done, stop and report: files created, test results, acceptance-criteria evidence, the taxonomy table, your recommendation for the uncapped-scope rule, and any place where the data contradicts the docs.
```

---

## Prompt 1: Phase 3 (deterministic core)

```text
Phase 2 approved. [Add your decision on the uncapped-scope rule here.]
Implement Phase 3 per the roadmap and ARCHITECTURE_REVIEW.md §12: core/facts.py (statuses, ratio of sums, per-scope guardrails, definition-matched pooling, source IDs), core/comparisons.py (arm pooling, isolation verdict), core/stats.py (Wilson, what-if arithmetic), core/constraints.py + core/constraint_verifier.py, optimisation/solver.py (capped greedy + ledger), optimisation/test_costing.py, and the compute / compare_breakdown helpers.
Acceptance: 37/37 sample allocations and unallocated amounts; decision-metric status agreement ≥95% with sample_output; hypothesis property tests (Σ ≤ budget, caps respected, monotonic in budget). Still no LLM calls. Stop and report.
```

## Prompt 2: Phase 4 (agent baseline → first full CSV)

```text
Phase 3 approved. Model provider for testing: NVIDIA API Catalog (openai SDK, Chat Completions at integrate.api.nvidia.com; decision 2026-12-13): agent nvidia/nemotron-3-ultra-550b-a55b, extraction nvidia/nemotron-3.5-lightning-30b-a3b, media nvidia/nemotron-3.5-super-vl-120b-a12b, judge Gemini free tier. Previous OpenAI routing (blocked, no credit): agent gpt-6.3-astra, extraction gpt-6-luna, media gpt-6.1-terra, spending guard MAX_RUN_USD. Gemini (google-genai SDK) is kept as the cross-family Phase 7 judge. Earlier routing, kept for reference: Model provider: Gemini (google-genai SDK; decision 2026-12-13, no Anthropic key). Agent model: the strongest available Gemini model from models.list() (gemini-4-carbon picked). Extraction model: the current Gemini Flash (gemini-3.8-flash). Judge model: the Gemini agent model unless another provider's key is added; the evaluation report states the shared family. Keys are in code/.env (names only in code/.env.example).
Implement Phase 4: models/client.py (adapter, retries, cache, per-call usage log), agent/request_parser.py (verbatim spans + coverage tags), agent/manifest.py (manifest + retrieval checklist), agent/tools.py (four capability groups, snapshot-scoped), agent/analyst.py (≤5 turns), agent/renderer.py (fact placeholders), core/validator.py (hard gates), agent/fallback.py, serialization/csv_writer.py, runner/batch.py (concurrency, resume, JSONL traces), api/app.py, code/main.py.
First run the 37 samples and report gold metrics. Then run 20 scored cases and show 3 full traces. Only then run all 500 with LLM_CACHE=on. Acceptance: 500 rows, header exact, 0 hard-gate failures, fallback <5%. Stop and report.
```

## Prompt 3: Phase 5 (multimodal)

```text
Implement Phase 5: multimodal/ pipeline per ARCHITECTURE_REVIEW.md §7. ffprobe metadata, frames at 1 fps + scene changes + every video_segment_metrics boundary, Tesseract OCR (report which language packs exist), faster-whisper multilingual ASR, VLM card with a fixed schema, cards keyed by sha256, carousel frame indexing, ask_creative(ad_id, question) with a cache. Run a VLM bake-off on 10 files first and show me the comparison before processing all 88. Wire inspect_creative / ask_creative into the agent tools. Stop and report.
```

## Prompt 4: Phases 6–7 (decision depth + evaluator)

```text
Implement Phase 6 (RequestSpec overrides, comparison analysis, peer comparability, fragility notes, test feasibility fields) and Phase 7 (code/evaluation/main.py per EVALUATION_STRATEGY.md with v2 changes: hard gates → FAIL only, SciPy linprog optimality check, retrieval checks, judge with media cards (a different model family from the agent: Gemini while the agent is OpenAI; if no second provider's key exists, the agent's family, stated as same-family in the report), metamorphic suite on the 171 twin requests, gold diff labelled as development fit, a stratified 25-case audit list for me to review). Calibrate the judge on gold plans and seeded bad plans before scoring scored cases. Generate evaluation.md (one verdict per scored case) and usage_report.md. Stop and report the pass/warn/fail breakdown and the top 10 failure causes.
```

## Prompt 5: Phase 8 (CampaignIQ UI)

```text
Build the CampaignIQ frontend per UI_UX_DESIGN.md (v2: 5 screens). Use [React (Vite + Tailwind + Recharts) served by FastAPI | Streamlit]. The UI reads only the API and traces and holds no business logic. Screens: Portfolio; Case workspace (spec with highlighted spans → tool timeline → allocation waterfall + constraint checks); Evidence & creatives (scope×ad heatmap, report timeline vs cutoff, side-by-side creatives with seekable video and segment drop-off); Experiments; Evaluation & observability. Must work live on one case and on stored full-run results. Stop and report with screenshots.
```

## Prompt 6: final run and submission

```text
Prepare the submission. 1) Fix root causes from the last evaluation, never individual rows. 2) Run the full 500 with LLM_CACHE=off and record the run ID. 3) Run the evaluator on that run. 4) Finish code/README.md (setup, one reproduce command, how comparisons are used, how the evaluator reviews decisions, costs, nondeterminism). 5) scripts/package_submission.py: stage from an allowlist into submission-stage/ and build code.zip (include traces, evaluation.md, usage_report.md; exclude dataset/, .env, .venv, caches). 6) scripts/verify_submission.py: header, 500 parsed records, case-ID match, compact JSON, LF, secret grep, unzip into a clean dir and rerun from cache. Do not build chat_transcript.zip; I'll export the sessions myself. Report all checks.
```

---

## After the build: transcript export

1. Close the Claude Code session.
2. Copy its JSONL files from `~/.claude/projects/<project-folder>/` into `agent-trace/claude-code/`.
3. Export this claude.ai planning conversation into `agent-trace/claude-ai/` and note in `log.txt` that it is a hosted-chat export.
4. Merge the planning entries from the provided `log.txt` into your checkout's `log.txt`.
5. Zip per `agent_trace_instructions.md`.
