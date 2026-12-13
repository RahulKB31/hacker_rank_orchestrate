# CLAUDE.md: standing rules for this repository

Project: CampaignIQ, an agent + evaluator for HackerRank Orchestrate December 2026 ("Are the Campaigns Working?").
The design is in `code/docs/`. Read `code/docs/README.md` first. **`code/docs/ARCHITECTURE_REVIEW.md` §12 (v2) is the authoritative architecture**; other docs are v1 detail where they don't conflict.

## Prerequisite

These planning files must sit inside the cloned starter repo (`interviewstreet/hackerrank-orchestrate-december26`), next to `AGENTS.md`, `problem_statement.md` and `dataset/`. If those are missing, stop and say so.

## Non-negotiable rules

1. **Logging.** Follow `AGENTS.md` exactly: append one entry per user turn to `log.txt` at the repo root (User Prompt / Agent Response Summary / Actions / Context). Never rewrite earlier entries.
2. **Dataset is read-only.** Open SQLite files with `file:...?mode=ro`. Never modify anything in `dataset/`.
3. **No hardcoding.** No case IDs, campaign IDs, ad IDs, expected values or template-specific branches in code or prompts. Sample outputs are for evaluation only. At most one or two sample rows may appear in a prompt as a *format* example, and no scored case ID may ever appear in a prompt.
4. **Cutoff discipline.** Every tool reads through `core/snapshot.py`. Records with `reported_on > as_of` are never counted. Each tool handler asserts this.
5. **The LLM never types a dollar amount or a metric value.** Allocations come from the decision engine. Narratives use fact placeholders rendered by code. `source_id`s are enum-constrained to the case snapshot. The LLM can affect allocations only through typed `Constraint` objects that carry a verbatim request span or an evidence reference and pass `constraint_verifier.py`.
6. **Arithmetic is code.** Ratio of sums (Σspend/Σoutcomes). Per-scope guardrail checks. Pending → `null` + `pending`. Zero denominator → `unavailable`. The operator decides equality.
7. **`output.csv` has one writer** (`serialization/csv_writer.py`) and is written to the repo root. Never hand-edit or post-process it. If a row is wrong, fix the code and rerun.
8. **Secrets.** Keys only in `code/.env` (gitignored). Nothing secret in traces, logs or zips.
9. **Regression gate.** `pytest -m fast` must pass before any phase is called done. It includes the 37/37 sample allocation test from `code/docs/investigation/probe_alloc.py`.
10. **Final scored run is uncached** (`LLM_CACHE=off`) so `usage_report.md` reflects real tokens.

## Working style

- Work phase by phase from `code/docs/IMPLEMENTATION_ROADMAP.md` (with the v2 deltas at its top). At the end of each phase, **stop and report**: what was built, the evidence for each acceptance criterion (test output, counts), open questions. Wait for approval before starting the next phase.
- Get to a valid 500-row `output.csv` early (end of Phase 4). Then improve it without ever breaking validity.
- Prefer small, tested modules matching `code/docs/PROJECT_STRUCTURE.md`. Plain Python orchestration; no LangGraph/LangChain unless asked.
- When the data contradicts a doc, trust the data, say so, and propose a doc update.
- Ask before adding a dependency that isn't in `code/requirements.txt`.

## Commands (keep updated)

```bash
python3 -m venv .venv && .venv/bin/pip install -r code/requirements.txt   # pinned deps (Phase 3 + 4)
.venv/bin/pytest -m fast                               # regression gate (repo root or code/)
.venv/bin/python code/data_pipeline/validate_data.py --check    # -> code/reports/data_validation.md
.venv/bin/python -I code/docs/investigation/phase2_reports.py   # -> code/reports/{template_taxonomy,uncapped_scopes}.md
.venv/bin/python -I code/tests/analysis/phase3_reports.py      # -> code/reports/constraint_impact.md (uses test fixtures)
.venv/bin/python code/main.py --no-llm                          # safety CSV -> code/reports/safety_output.csv (no LLM)
.venv/bin/python code/main.py --samples --out code/reports/samples_output.csv   # 37 samples via the agent (needs a credential)
.venv/bin/python code/main.py --cases $(.venv/bin/python -I code/tests/analysis/phase4_reports.py select | paste -sd,) --out code/reports/scored20_output.csv
.venv/bin/python -I code/tests/analysis/phase4_reports.py extract   # extractor vs fixtures -> code/reports/extractor_agreement.md
.venv/bin/python -I code/tests/analysis/phase4_reports.py usage <run_id>   # cost/latency per case, projection for 500
cd code && ../.venv/bin/uvicorn api.app:app                     # HTTP API
python3 code/main.py --mode extract-constrained                # SUBMITTED output.csv: replay cached extraction, no network
python3 code/runner/output_check.py output.csv                  # output contract check (read-only)
python3 code/main.py --dataset dataset --out output.csv         # full live agent run (needs a key)
python3 code/evaluation/main.py                                 # evaluation.md + usage_report.md (no LLM calls)
.venv/bin/python code/runner/package_check.py code.zip         # refuse a zip with a key-shaped string or .env
.venv/bin/python code/models/budget.py show|reset             # MAX_RUN_USD spend ledger (code/runs/spend_ledger.json)
.venv/bin/python -I code/tests/analysis/quota_probe.py MODEL...  # Gemini free-tier quota probe (no key printed)
.venv/bin/python -I code/tests/analysis/nvidia_probe.py --provider groq|openrouter|nvidia MODEL...  # capability probe (no key printed)
```
