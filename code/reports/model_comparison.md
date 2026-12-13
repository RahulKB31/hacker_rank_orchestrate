# Model comparison: 37 sample cases (step 3, 2026-12-13)

Bar: no worse than the deterministic engine on allocations 37/37, decision metrics 270/270 and citation recall 0.947. Scoring: `tests/analysis/phase4_reports.py score <csv>` against the sample outputs. The samples are used for evaluation only and appear in no prompt.

| Run | Agent | Extraction | Allocations | Decision metrics | Citation recall | Citation precision | Hard-gate failures | Agent accepted / template fallback |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| deterministic (`--no-llm`) | – (template narratives) | – | 37/37 | 270/270 | 0.947 (712/752) | 0.994 | 0 | – |
| `samples-ultra` | NVIDIA nemotron-3-ultra-550b | NVIDIA nemotron-3.5-super-vl-120b (two-pass) | **37/37** | **270/270** | **0.964** (725/752) | 0.882 (725/822) | **0** | 24 / 13 |
| Groq (primary) | groq openai/gpt-oss-120b | – | not run | | | | | |

**Ultra meets the bar.** Allocations and decision metrics are unchanged; they come from the engine, through the constraints that extraction applied. Recall is up 0.017.

**Precision drop: 0.994 → 0.882.** The agent cites 70 more source IDs than the samples do (822 against 752). Precision isn't part of the bar, but it is lower than the deterministic run's.

**Groq arm: not run.** The configured `GROQ_API_KEY` is rejected by Groq (401). The value does not have Groq's `gsk_` key format.

## Turn distribution (Ultra, cap 5 turns)

| Turns used | Cases |
| ---: | ---: |
| 3 | 4 |
| 4 | 15 |
| 5 | 18 |

Accepted by the agent: 24/37. Reached the cap: 18/37 (7 of them accepted on the last turn). Deterministic template fallback: 13/37 (35%).

**Why cases reach the cap.** The cap was not raised; the evidence points to fixable causes.
1. **Typed-number/ID refusals: 49 in total, about 2 per case.** The agent writes a literal amount, metric or record ID in the narrative instead of a placeholder. The renderer refuses it (by design: the LLM never types a number), and each repair costs a turn.
2. **`compute` cannot take its own results.** The tool returns `placeholder: calc.N`, but rejects `calc.N` as an operand (`KeyError: field '1' is not computable`). The agent then repeats the same failing call until the cap, as in case_06 (turns 3–5). In case_08 it also guessed fact names (`ad@scope.num`); the error message does not list the valid names.
3. **One tool per turn.** In case_22, case_636 and case_637, retrieval was spread over all 5 turns (one or two tools per turn), so the agent never reached `submit_plan`.

**Proposed fixes** (not implemented; they need approval because they change agent tools and prompts):
- Accept `calc.N` operands in `compute`.
- List the valid fact references in its error.
- Add a final-turn notice ("last turn: call submit_plan now").
- Show a short placeholder example next to the typed-number refusal.

## Usage (Ultra run)

| | Value |
| --- | --- |
| Live calls | 162 agent (Ultra) + 49 extraction (Super); 1 throttle 429 (waited, same model) |
| Tokens | 1.56M input / 0.36M output (42K / 9.7K per case) |
| Model time per case | p50 130 s, p90 194 s |
| Wall clock | 917 s for 37 cases at concurrency 6 |
| Money | $0 (NVIDIA trial credits) |
