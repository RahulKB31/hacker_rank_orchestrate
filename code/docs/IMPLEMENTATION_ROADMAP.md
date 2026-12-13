# IMPLEMENTATION_ROADMAP.md

> **v2 deltas (from ARCHITECTURE_REVIEW.md §13):**
> - Phase 2 adds a template taxonomy (138 scored openings → ~15 intent types) and the uncapped-scope rule, decided after reading those 73 cases.
> - Phase 3 adds the constraint schema + verifier, `compare_breakdown`, `compute`, the SciPy LP check, and segment-boundary frames.
> - Phase 4 adopts manifest-first retrieval with an enforced checklist, fact-placeholder rendering and enum citations.
> - Phase 7 separates hard gates from quality scores and adds judge-with-media and a stratified 25-case audit.
> - Phase 8 builds the CampaignIQ UI (5 screens).
> - Phase 9: **the final scored run is uncached.**
> - Acceptance for Phase 3 adds "37/37 still holds after constraints are introduced."

Principle: **a valid 500-row `output.csv` exists by the end of Phase 4**, and every later phase improves it without breaking that guarantee. Times assume a 24-hour window. Adjust them once we know your actual start and end times.

## Priority matrix

| | High impact | Lower impact |
| --- | --- | --- |
| **Low effort** | Snapshot + facts + solver · CSV serializer + schema checks · RequestSpec parsing · citation and status completeness · usage logging | MCP exposure · extra UI polish |
| **High effort** | Analyst agent + validator repair loop · media cards (video ASR + timeline) · comparison analysis + test costing · evaluator with judge + metamorphic | Bayesian diagnostics · React UI · peer comparability scoring |

## MVP vs advanced

| MVP (must ship) | Advanced (if time) |
| --- | --- |
| Cutoff-correct facts, solver, validator | Beta/Wilson fragility notes |
| LLM request parser + analyst agent writing recs, comparisons, rationale | Multi-model judge, model comparison table |
| Media cards (OCR + VLM + ASR) cached | Visual similarity across variants, fatigue signals |
| Evaluator: deterministic + gold diff + judge, `evaluation.md`, `usage_report.md` | Metamorphic + adversarial suites in the report |
| FastAPI + CLI entry point, traces | Streamlit dashboard (all 8 views) |
| Packaging scripts + log.txt | MCP server for the same tools |

## Phases

| # | Phase | Tasks | Deliverables | Depends on | Acceptance criteria | Blockers / risks | Tests | Est. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Requirements | This review. Confirm model provider and keys, UI scope, time window. | Approved docs | — | You sign off | Key availability | — | 0.5h |
| 2 | Data and ingestion | Warehouse views. Media path split. Validation report. Verify A2–A7 against samples. | `data_pipeline/`, `reports/data_validation.md` | 1 | All 37 samples' visible-evidence sets reproduce gold citations ≥ 90% recall | Ambiguous NULL semantics | Unit tests per view. Leakage test (nothing after `as_of`). | 2h |
| 3 | Core tools | Snapshot, facts, statuses, solver + ledger, `what_if`, `cost_test` | `core/`, `optimisation/` | 2 | **37/37 allocations + unallocated**. Status labels match gold on ≥ 95% of decision-metric rows. | Text-rule constraints (R2b) | Property tests: Σ ≤ budget, caps, monotonicity | 3h |
| 4 | Agent baseline | Model adapter + cache + usage log. RequestSpec parser. Analyst agent with tools. Validator + fallback. Serializer. FastAPI + `main.py`. | First full `output.csv`, traces | 3 | 500 rows, schema-valid, 0 validator hard fails, fallback < 5% | Rate limits → concurrency 4–8 + cache | Integration test on 37 samples. End-to-end smoke on 20 scored cases. | 4h |
| 5 | Multimodal | Media pipeline. VLM bake-off on 10 files. Cards for all 88. `inspect_creative` joins segments. | `cache/media_cards/` | 2 (parallel with 3–4) | Every ad with media has a card. Timestamps validated. Unreadable files flagged. | CPU ASR time (88 short clips is fine) | Card schema tests. Timestamp bounds. | 3h |
| 6 | Decision depth | RequestSpec overrides (contribution terms, min outcomes, reference deliveries, test prices and dates). Comparison isolation logic. Peer comparability. Fragility notes. | Better recs and comparisons | 4, 5 | Gold-sample judge score ↑. Requests with prices have feasibility fields 100%. | Long-tail templates | Targeted tests per override type | 3h |
| 7 | Evaluation | Evaluator CLI. Deterministic suite. Gold diff. LLM judge with rubric. Metamorphic twins. Adversarial fixtures. Reports. | `evaluation/main.py`, `evaluation.md`, `usage_report.md` | 4 (built from Phase 3 onward) | One verdict per scored case. Report reproducible from traces. | Judge cost → batch, smaller judge | Evaluator self-tests on seeded bad plans | 3h |
| 8 | Frontend | Streamlit pages over the API and traces | `frontend/` | 4, 7 | All pages work on a live run of one case and on stored full-run results | Time | Smoke test with `streamlit.testing` | 3h |
| 9 | Integration | Full run. Fix root causes, never rows. Rerun. | Final `output.csv` | 6, 7 | Eval pass-rate target met. Zero hard violations. | — | Full regression suite | 1.5h |
| 10 | Performance | Concurrency, prompt trimming, cache hit-rate | Faster run, lower tokens | 9 | Full run < 30 min, cost within budget | Provider limits | Latency in usage report | 0.5h |
| 11 | Submission | README, packaging scripts, `log.txt` review, trace export, zip verification | `code.zip`, `output.csv`, `chat_transcript.zip` | 9 | Unzip-to-clean-dir rerun reproduces the CSV (from cache). Header and 500 IDs verified. No secrets (grep). | Trace export of hosted sessions | `scripts/verify_submission.py` | 1h |

The total is about 24.5h of work. Phases 5 and 8 can run in parallel with 3–4 and 7 if you split the work, otherwise trim Phase 8 first.

## Risk register

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Scored requests contain override types absent from samples | High | High | RequestSpec has an `unparsed_constraints` field. The judge flags cases where the rationale ignores the question's ask. Review the top 20 templates manually. |
| LLM invents numbers or citations | Medium | High | Numbers come from facts by code. Validator span checks. Citation whitelist from the snapshot. |
| Cutoff leakage via a tool | Medium | High | Single snapshot choke point plus a leakage test on every tool |
| API keys, rate limits, outage | Medium | High | Response cache, retries, deterministic fallback plan, resumable runner (skips finished cases) |
| Media inference slow on CPU | Low | Medium | Offline once, cached, small files |
| Judge bias (same model grades itself) | Medium | Medium | Different model or provider for the judge. Deterministic checks dominate the verdict. |
| Packaging mistakes (paths, secrets, nested zips) | Medium | High | Scripted packaging + verification + clean-room rerun |
| Over-building the UI | High | Medium | UI only after a valid CSV and the evaluator exist. It reads traces, so no extra backend logic. |
