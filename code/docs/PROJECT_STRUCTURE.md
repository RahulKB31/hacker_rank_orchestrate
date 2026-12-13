# PROJECT_STRUCTURE.md

Everything lives under `code/`, because that folder becomes `code.zip`. The dataset is read from `../dataset` (configurable) and never copied.

```text
code/
├── README.md                    # setup, one command to reproduce output.csv, eval, nondeterminism notes
├── pyproject.toml / requirements.txt
├── .env.example                 # key names only
├── main.py                      # CLI: run all → ../output.csv (calls the API layer in-process)
├── config/settings.py           # paths, model routing, budgets, concurrency (pydantic-settings)
├── schemas/                     # Pydantic: RequestSpec, Fact, Ledger, PlanDraft, Output row, Trace events
├── data_pipeline/
│   ├── warehouse.py             # attach DBs, typed views, media path split
│   ├── probe.py                 # Phase 2 baseline rule (regression only; never called by the agent)
│   └── validate_data.py         # data validation report
├── core/
│   ├── snapshot.py              # as_of visibility, latest restatement, invisible list
│   ├── facts.py                 # per (ad,scope)/arm metrics, statuses, source ids
│   ├── comparisons.py           # A/B arm pooling, isolation verdict
│   ├── stats.py                 # Wilson, Beta posteriors, what-if arithmetic
│   ├── validator.py             # hard gates (placeholder + enum checks)
│   ├── compute.py               # compute / compare_breakdown helpers (reference operands only)
│   ├── constraints.py           # v2: typed Constraint schema (9 types)
│   └── constraint_verifier.py   # v2: span/evidence verification
├── optimisation/
│   ├── solver.py                # capped greedy + ledger
│   └── test_costing.py          # cost_test, fits_budget, fits_deadline
├── multimodal/
│   ├── pipeline.py              # build cards (offline)
│   ├── image.py · video.py · ocr.py · asr.py · vlm.py
├── agent/
│   ├── request_parser.py        # LLM → RequestSpec (verbatim spans + coverage tags)
│   ├── manifest.py              # v2: case manifest + retrieval checklist
│   ├── renderer.py              # v2: fact-placeholder rendering
│   ├── analyst.py               # tool loop
│   ├── tools.py                 # tool schemas + handlers (snapshot-scoped)
│   ├── prompts/                 # versioned prompt files
│   └── fallback.py              # template plan
├── models/
│   ├── client.py                # provider adapter, retries, cache, usage log
│   └── cache.py
├── api/app.py                   # FastAPI
├── runner/batch.py              # concurrency, resume, trace writing
├── serialization/csv_writer.py  # the only writer of output.csv
├── evaluation/
│   ├── main.py                  # evaluator CLI
│   ├── checks/ (schema, decision, evidence, numeric, gold, metamorphic)
│   ├── judge.py · rubric.md
│   ├── evaluation.md · usage_report.md   # generated
├── frontend/                    # CampaignIQ: React (Vite+Tailwind+Recharts) or Streamlit fallback
├── tests/ (unit, integration, fixtures/ synthetic DBs)
├── cache/ (media_cards/, llm/)  # committed cards; llm cache optional
├── reports/                     # generated: data_validation.md, template_taxonomy.md, uncapped_scopes.md
├── traces/                      # scored agent traces (shipped in code.zip)
├── scripts/ (package_submission.py, verify_submission.py, export_log_helpers)
└── docs/ (these planning docs, investigation/)
```

## Module contracts

| Module | Responsibility | Key functions / classes | Inputs → outputs | Depends on | Tests |
| --- | --- | --- | --- | --- | --- |
| `data_pipeline` | Load and validate | `Warehouse.open()`, `.query()`, `media_paths(ad)` | SQLite files → typed rows | sqlite3, pandas | view correctness, path split |
| `core.snapshot` | Cutoff truth | `build_snapshot(case_id, as_of)` | IDs → `Snapshot` | warehouse | leakage, restatement |
| `core.facts` | Metrics + status | `build_facts(snapshot, spec)` | → `list[Fact]` | snapshot, stats | status table, rounding |
| `core.comparisons` | A/B analysis | `analyze(comparison_id, snapshot)` | → `ComparisonResult` | facts | 2- and 3-arm, pending arms |
| `optimisation.solver` | Allocation | `solve(facts, caps, spec)` | → `Allocation, Ledger` | facts | 37/37, properties |
| `optimisation.test_costing` | Test feasibility | `cost_test(...)` | → feasibility dict | — | sample 636/637 |
| `multimodal.pipeline` | Media cards | `build_all()`, `get_card(ad_id)` | files → JSON cards | ffmpeg, tesseract, whisper, VLM | schema, timestamps |
| `agent.request_parser` | Spec | `parse(row, brief)` | → `RequestSpec` | models | golden specs on 30 hand-labelled requests (dev only) |
| `agent.analyst` | Reasoning | `run_case(ctx)` | → `PlanDraft` | tools, models | fault injection, turn cap |
| `core.validator` | Hard gate | `validate(draft, facts, snapshot)` | → violations | facts | seeded violations |
| `serialization.csv_writer` | Output | `write(rows)` | → `output.csv` | schemas | round-trip, header, LF |
| `evaluation` | Verdicts + usage | `main.py --run latest` | traces + csv → md/json | own recompute | evaluator self-tests |
| `frontend` | UI | pages | API/traces → views | streamlit | smoke |

## Repo-root files (outside code.zip, not committed)

`log.txt` (per AGENTS.md, started now), `output.csv`, `code.zip`, `agent-trace/`, `agent-trace.zip`, `chat_transcript.zip`, `submission-stage/`.
