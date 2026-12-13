# EVALUATION_STRATEGY.md

The contract asks for one verdict per scored case, covering **Evidence → Reasoning → Decision**, plus a token and cost report. Our evaluator reads only `output.csv` and the per-case traces. It never imports the agent's decision code, so it checks the agent's work independently rather than re-running it. It has its own small cutoff-aware recomputation module, written separately from `core/`.

## 1. Layers

| Layer | Runs on | Method | Blocking? |
| --- | --- | --- | --- |
| L0 Schema | all 500 | Header and order, 500 unique IDs matching the request file, UTF-8/LF, each `_json` an array of objects, required keys, `null` vs `0`, compact JSON | Yes |
| L1 Decision rules | all 500 | Independent recomputation: eligibility, scope + ad caps, Σ alloc + unallocated = budget, every funded (ad, scope) has confirmed outcomes and a confirmed secondary pass at `as_of`, ranking optimality (no unfunded better candidate with room) | Yes |
| L2 Evidence | all 500 | Cited IDs exist; visible at `as_of`; belong to this case's scopes, ads or campaign; **recall** of required evidence (each funded pair's delivery, outcome report, secondary report, binding cap source); trace shows the brief was retrieved; creative inspected when the question mentions copy, image, video, opening or timestamp | Yes for existence and visibility; scored for recall |
| L3 Numeric faithfulness | all 500 | Every number in `decision_metrics_json`, comparison findings and the rationale matches recomputed facts (±0.01 or ±0.5%); statuses correct; `meets_limit` correct | Yes |
| L4 Reasoning (LLM judge) | all 500 | Rubric below; judge sees the request, the brief excerpt, the cited evidence and the plan | Scored |
| L5 Gold | 37 samples | Allocation exact match; unallocated exact; decision-metric row overlap and status agreement; evidence-ID recall/precision vs gold; judge pairwise (ours vs gold rationale) | Dev metric |
| L6 Metamorphic | 171 twin pairs + synthetic | See §3 | Dev + report |
| L7 Robustness | fixtures | See EDGE_CASE_MATRIX | CI |

## 2. LLM-judge rubric (each scored 0–2 with a one-line justification)

1. **Answers the ask.** Every sub-question in the request is addressed (e.g. "largest number of late orders tolerable", "which placement has room for one more dollar").
2. **Claim support.** Each claim in the rationale and findings is backed by a cited record.
3. **Causal discipline.** Element-level credit only when a comparison isolates the element; correlation language otherwise.
4. **Comparison quality.** Analysed tests report both arms on primary and secondary and note pending results; proposed tests state arms, varied, held_fixed and a decision rule tied to the primary *and* secondary metric.
5. **Creative grounding.** Timestamps, copy lines and image details exist in the media card; the recommendation follows from segment or outcome evidence.
6. **Test feasibility.** When prices or dates are given: cost, available budget, `fits_budget`, `fits_deadline` (with delivery + reporting time).
7. **Honesty about uncertainty.** Pending, partial and fragile results are stated; unallocated money is explained with what would change it.

The judge is calibrated on the 37 gold plans first (they should score near maximum) and on seeded bad plans (they should score low) before we trust it on scored cases.

## 3. Metamorphic and perturbation tests (no labels needed)

| Transform | Expected invariant |
| --- | --- |
| Twin requests (same text, different scopes or data) | Plans differ only where the facts differ. Same template reasoning. |
| Move `as_of` back before a report's `reported_on` | That record disappears from citations. Status → pending or unavailable. Allocation follows the solver. |
| Tighten the secondary limit below a funded pair's rate | That pair is unfunded. Unallocated rises or money moves. |
| Raise the budget by $1 | Money goes only to a pair with cap room. Otherwise unallocated +1. |
| Swap ad IDs consistently | Plan is identical up to renaming (detects hardcoding) |
| Add one return to a funded cohort (what-if) | Matches the arithmetic the sample cases ask for |

## 4. Verdict per case

`FAIL` = any hard-gate violation (L0–L3, or a cited record that does not exist or is not visible at `as_of`). Nothing else can produce a FAIL. `PASS` = hard gates clean and judge ≥ 10/14 and L2 recall ≥ 0.8. `WARN` = hard gates clean but judge < 10/14 or L2 recall < 0.8. The judge can lower PASS to WARN; it can never cause or remove a FAIL (ARCHITECTURE_REVIEW.md §8.5). Each verdict carries its reasons and the trace steps that matter (tools called, evidence IDs, repairs, fallbacks).

## 5. Reports

`evaluation/evaluation.md`: a summary table (pass/warn/fail counts, per-layer rates, gold-sample metrics, metamorphic results, latency p50/p95, fallback count), then **one row per scored case_id**: verdict | objective | funded pairs | unallocated | judge score | issues | trace link.

`evaluation/usage_report.md` (from the final run's call log only): provider and model, number of calls, input/output tokens, per-model and overall totals, average per request (÷500), estimated cost at the listed price per million tokens with the date of the price source, cache-hit share, and the offline media-card cost listed separately.

## 6. Regression

- `pytest -m fast` (unit + solver properties + 37-sample allocation) on every change.
- `make eval-samples` (agent on 37 samples + L0–L5) before merging any prompt change. Prompt versions are hashed into traces.
- The full run is resumable. The evaluator diff against the previous run lists cases whose verdict or allocation changed.
