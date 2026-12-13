# CampaignIQ: campaign budget agent for HackerRank Orchestrate (December 2026)

CampaignIQ answers each marketing request in four steps:
1. It reads the request and the case's records, and decides which ads to fund, where, and how much.
2. It uses only evidence visible at the request's `as_of` cutoff.
3. It respects the client's budget, the caps, eligibility and the secondary-metric limit.
4. It explains what was funded and what was held back.

An LLM reads the request text. It turns the request's written rules into typed, verified constraints. Code does all the arithmetic and makes every allocation decision.

The design documents are in [docs/](docs/README.md). The evaluation is in [evaluation/evaluation.md](evaluation/evaluation.md) and the usage report in [evaluation/usage_report.md](evaluation/usage_report.md).

## Setup

Python 3.12 (tested with 3.12.13). No API key or network access is needed to reproduce `output.csv`.

```bash
# from the repository root: the folder that holds code/ and the kickoff dataset/
python3 -m venv .venv && source .venv/bin/activate
pip install -r code/requirements.txt
cp code/.env.example code/.env      # only for live LLM runs; names only, never commit .env
```

The supplied `dataset/` folder must sit beside `code/`. Otherwise, pass `--dataset /path/to/dataset`. SQLite files are opened read-only.

## Reproduce `output.csv` (one command)

```bash
python3 code/main.py --mode extract-constrained
```

The command writes `output.csv` at the repository root, with 500 rows and 0 hard-gate failures, in about 8 seconds. It also writes the run's traces and usage log to `code/runs/<run_id>/`.

This is how the submitted file was produced, as run `submission`. For each case:
1. The two-pass LLM extraction is **replayed** from the cached answers of the scored extraction run, in `code/data/extraction_replay/`: 885 answers, one per request hash, about 0.7 MB. No model is called.
2. The replayed constraints pass the same verifier as live ones.
3. The decision engine solves with the verified constraints.
4. The narrative is a template.
5. Every hard gate runs.

A request missing from the cache is planned without constraints and is listed. There were 0 such cases.

Then check the file and run the evaluator:

```bash
python3 code/runner/output_check.py output.csv     # header, 500 records, case IDs, compact JSON, UTF-8, LF
python3 code/evaluation/main.py                    # -> code/evaluation/evaluation.md, usage_report.md (no LLM calls)
python3 -m pytest -m fast                          # regression gate (256 tests)
```

Other modes:
- `--mode deterministic` is the engine with no constraints. It is the safety baseline.
- `--mode agent` runs live extraction and the live tool-using agent writing the narrative. It needs a provider key in `code/.env`.

## Architecture (summary)

```
dataset (read-only) ─► data_pipeline/warehouse.py ─► core/snapshot.py (cutoff: reported_on ≤ as_of)
                                                         │
request text ─► agent/request_parser.py (LLM, two-pass) ─► core/constraint_verifier.py ─► verified constraints
                                                         │
core/facts.py + core/stats.py (ratio of sums, pending → null) ─► optimisation/solver.py (allocations + ledger)
                                                         │
agent/assemble.py + agent/fallback.py (template narrative, placeholders rendered by code)
                                                         │
core/validator.py (10 hard gates) ─► serialization/csv_writer.py (the only writer) ─► output.csv
```

Every case goes through the in-process HTTP API: `api/app.py` and `runner/batch.py`.

| Part | Module | What it does |
| --- | --- | --- |
| Snapshot | `core/snapshot.py` | Every tool reads through it. A record reported after `as_of` is never counted. |
| Facts | `core/facts.py`, `core/stats.py` | Per ad and scope: spend, qualifying outcomes, primary metric (Σspend/Σoutcomes), secondary metric and its status. Pending data gives `null` and `pending`; a zero denominator gives `unavailable`. |
| Extraction | `agent/request_parser.py` | **Pass A** tags each request sentence, and each record rule source such as an ad-limit reason, with a constraint type. **Pass B** makes one focused call per tagged type, with a filled example. The prompts are general: no case IDs, no expected values. |
| Verification | `core/constraint_verifier.py` | A constraint is applied only if it carries a verbatim request span or a record reference, and its values are grounded in that text or record. |
| Engine | `optimisation/solver.py` | Candidates are client pairs in eligible scopes with confirmed outcomes and a passing secondary metric. They are ranked on the client's objective and filled up to the ad cap, scope room, shared caps and budget. Whole blocks are booked at their exact price. Every client pair gets a ledger entry: funded, excluded or not funded, with a reason. |
| Narrative | `agent/assemble.py`, `agent/fallback.py` | The text uses fact placeholders rendered by code, so the LLM never types a dollar amount or a metric. |
| Gates | `core/validator.py` | schema, allocation, eligibility, caps, guardrail, metrics, citations, numbers, tests, credit |
| Agent (not used for the submission) | `agent/analyst.py`, `agent/tools.py` | Tool-using analyst: retrieval, `compute`, `submit_plan` with a checklist and repairs on gate failures |

The LLM can change an allocation only through a verified constraint. The constraint types are: `min_outcomes`, `shared_cap`, `whole_block`, `creative_requirement`, `value_terms`, `source_precedence`, `worst_case_rate`, `projected_options`, `quality_floor`, `conditional_test` and `reference_evidence`. Constraints can only remove candidates, limit their room, or change the facts the ranking reads (contribution terms, which report counts).

## How the solution uses comparison results

Completed A/B tests come from `ab_tests.sqlite` and are analysed in `core/comparisons.py`. They are visible only when completed at the cutoff.

- **Arms:** each arm's metrics are pooled from its own delivery and outcome records, by ratio of sums, and reported side by side with their status. A pending arm is not presented as a winner.
- **Isolation verdict:** the arms' actual ad records are compared: copy, CTA, the sha256 of every media file, scope fields, dates and spend. That is cross-checked against the test's own "changed element" and "held fixed" text. The verdict is `isolated` only when exactly one creative element differs and nothing else does.
- **Credit:** only an isolated comparison may credit an element in a creative recommendation, and the `credit` gate enforces this. A confounded test is reported with its reasons ("text reports a CTA change the ad records do not show"), and no element is credited.
- **Allocations:** test results do not move money directly. Money follows the per-pair facts (cost per outcome, outcomes, net value) and the secondary limit. A `conditional_test` constraint decides whether a follow-up test is recommended. `reference_evidence` marks benchmark records as context, not proof.
- **Proposed tests:** when the request asks for one, the plan states the arms, what varies, what stays fixed and a decision rule on the primary and secondary metric. Cost and feasibility fields come from code (`optimisation/test_costing.py`), and only when the request gives verified prices or a result date.

## How the evaluator reviews decisions

`python3 code/evaluation/main.py` writes one verdict per scored case to `evaluation/evaluation.md`. It parses each row back from the submitted `output.csv` and rebuilds the case's snapshot and plan from the same replayed constraints, with no network. Then it runs every hard gate:

| Problem-statement dimension | Gates |
| --- | --- |
| Evidence: the right scope and records, visible at the cutoff | `citations`: every cited ID is a record visible at `as_of`; comparison arms match the records; every visible completed comparison is reported |
| Reasoning: metrics from the right records; claims follow from the evidence | `metrics`: metrics equal the recomputed facts, with pending/unavailable as null; `numbers`: every number in the text is a rendered fact; `credit`; `tests` |
| Decision: objective, eligibility, budget, secondary limit | `allocation`: equals the engine's plan, with budget arithmetic; `eligibility`; `caps`; `guardrail`; `schema` |

**Result: PASS 500/500.** Each verdict lists the case's steps: the extraction replay and its verified constraints, the solver result, metrics, comparisons, evidence and narrative.

The gates show consistency with the evidence and the engine. They do not show that an extracted constraint is the right reading of the request. That is measured separately, and both measures are in the report:
- **37 sample requests:** the submitted pipeline gets allocations 37/37, decision metrics 270/270 and citation recall 0.947.
- **Extractor agreement:** every disagreement with the reference fixtures across the 500 cases was reviewed by hand and labelled.

There is **no LLM judge** in this submission.

## Providers, costs and nondeterminism

| Use | Provider · model | Calls | Tokens | Cost |
| --- | --- | ---: | ---: | ---: |
| Extraction for the submitted file (run `extract-500-super-2pass`, cached) | NVIDIA API Catalog · nemotron-3.5-super-vl-120b-a12b | 885 (1.77 per request) | 1.49M in / 2.59M out (8.2K per request) | $0 (trial credits). Reference estimate about $1.44 at a small model's list price. |
| The submission run itself (replay) | none | 0 | 0 | $0 |
| Development only: 37 samples with the live agent | NVIDIA · nemotron-3-ultra-550b (agent) + Super (extraction) | 211 | 1.56M in / 0.36M out | $0 |

Full breakdown: [evaluation/usage_report.md](evaluation/usage_report.md). The provider routing for live runs is in `config/settings.py`. The default is an ordered chain, Groq → OpenRouter → Gemini → NVIDIA, with fallback only on provider failures. Live runs are paced by `models/ratelimit.py` against `config/quotas.json`.

**Nondeterminism**
- Replaying the cache is fully deterministic. The engine, verifier, template and writer have no randomness, and `output.csv` comes out byte for byte the same.
- A **live** re-extraction calls a reasoning model whose answers vary between calls. The constraints could then differ, and through them the plans, mainly in creative-gated cases.
- The cache exists to make the submitted run reproducible without a key. It holds the model's answers only, keyed by request hash: no prompts and no keys.

## What's not done (honest status)

- **Visual creative rules are not checked against the media.** The media cards, a vision and OCR pass over `dataset/media`, were not built. An ad whose creative requirement cannot be verified is excluded (`creative_unverified`) rather than checked.
- **creative_requirement extraction is at 72.7% fixture-corrected agreement**, below the 90% target. A larger model (Ultra) measured lower, at 69.6%. Some creative-gated plans may exclude or keep an ad wrongly.
- **source_precedence** appears in only 2 scored cases, and only 1 is extracted (50% corrected). This is a known weakness.
- **The narratives are templates, not agent-written.** The live agent meets the bar on the samples (37/37, 270/270, recall 0.964). But it hit its 5-turn cap in 18 of 37 cases, for three reasons: typed-number refusals, `compute` not accepting its own `calc.N` results, and one tool per turn. It was not used for the submission, and these fixes were not made.
- **No LLM judge:** the cross-family judge was not run. Verdicts are rule-based.
- **The submitted extraction comes from one provider** (NVIDIA trial credits; terms accepted for evaluation use). The multi-provider chain is implemented and tested with stubs. Groq was not usable (key rejected), and OpenRouter's free tier allows only 50 requests a day.
- **No UI.**
