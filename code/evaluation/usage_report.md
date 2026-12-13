# Usage report

**`output.csv` was produced by replaying the cached extraction answers of the scored extraction run `extract-500-super-2pass`.** The submission run `submission` made **0 live model calls**. It served 885 cached answers from `code/data/extraction_replay/` (logged with `journal=true`, zero cost). The tokens below are the real tokens of the model calls that produced those answers.

## Models that produced the submitted output

| Provider | Model (as served) | Role | Calls | Input tokens | Output tokens (of which reasoning) | Total tokens |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| NVIDIA API Catalog | private/nvidia/nemotron-3.5-super-120b-a12b | extraction (two-pass: tag + per-type) | 885 | 1,488,852 | 2,586,529 (2,487,127) | 4,075,381 |
| **total** | | | **885** | **1,488,852** | **2,586,529** (2,487,127) | **4,075,381** |

Per scored request (500 requests): **1.77 calls**, 2,978 input + 5,173 output = **8,151 tokens**.

No other model ran for the submitted rows. Narratives are templates (no agent model), and there is no LLM judge.

## Cost

- **Actual cost: $0.** NVIDIA API Catalog trial credits, with no published per-token price (source: https://build.nvidia.com (model pages) and the NVIDIA API Trial Terms of Service (https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf), read 2026-12-13).
- **Reference estimate:** the same tokens at the list price of a comparable small model (gpt-6-luna: https://developers.openai.com/api/docs/pricing (model pages: https://developers.openai.com/api/docs/models/<id>), read 2026-12-13) come to **$1.44 total, $0.0029 per request**. This is not an NVIDIA price.

## Real runs behind the submission (from the per-call usage logs)

| Run | What | Live calls OK | Failed calls (429 etc.) | Input tokens | Output tokens | Models |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `extract-500-super-2pass` | 500-case two-pass extraction (source of the cache). Includes re-asked calls, the throttled-and-resumed portion and one creative-prompt iteration | 957 | 2519 | 1,637,054 | 2,886,208 | private/nvidia/nemotron-3.5-super-120b-a12b |
| `samples-ultra` | 37 samples with the live agent (Ultra) and live extraction (Super) | 211 | 1 | 1,556,492 | 357,625 | nvidia/nemotron-3-ultra-550b-a55b, private/nvidia/nemotron-3.5-super-120b-a12b |
| `samples-extract-constrained` | 37 samples in the submitted mode (replay of samples-ultra's extraction) | 0 | 0 | 0 | 0 | – |
| `submission` | the submission run (replay only) | 0 | 0 | 0 | 0 | – |

Failed calls are almost all HTTP 429 rate-limit rejections, retried by the client. They return no tokens, and their tokens are not counted above. All of these were billed against NVIDIA trial credits ($0). The per-call logs are in `code/runs/<run>/usage.jsonl` (no prompt text, no keys).

## Reproducibility

- Replaying the cache gives the same `output.csv` byte for byte. The engine, verifier, template and writer are deterministic.
- `--mode extract-constrained` never calls a model. A request missing from the cache is planned without constraints and listed in the report.
- A **live** re-extraction (`tests/analysis/phase4_reports.py extract`, or `--mode agent`, both need a key) would call the model again. Its answers are not deterministic (reasoning model, sampling on the provider), so the constraints, and through them the plans, could differ.
