# RISK_REGISTER.md

Scale: L = likelihood, I = impact (H/M/L). Ordered by exposure.

| # | Risk | L | I | Evidence | Mitigation | Owner phase |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | Scored request rules that the samples never show are missed, so money goes out confidently and wrongly | H | H | 0/500 scored openings match samples; 40 min-outcome, 57 reference-delivery, 46 named-ad rules | Verbatim-span extraction, coverage tagging, typed constraints + verifier, template taxonomy, stratified audit | 2–6 |
| R2 | Uncapped eligible scopes (A3) mishandled | M | M | 73 scored cases, 0 samples. Phase 2: nothing implies a hidden cap; budget-only allocations are median 0.21× and max 2.06× of past spend | A3 approved. Rationale states when the budget is the only binding limit; linear-returns caveat above 2× past spend; evaluator flag | 3 |
| R2b | Text-rule constraints (shared caps, indivisible blocks, minimum outcomes, conditional tests, creative rules) ignored | H | H | Capped greedy without them breaks the shared cap in 2 of 4 cases and books blocks wrongly in 6 of 6 (reports/uncapped_scopes.md) | Typed constraints with verbatim spans + verifier (core/constraints.py); per-type twin tests; evaluator re-measures violations | 3–6 |
| R3 | Numeric or citation hallucination | M | H | — | Fact placeholders, enum source IDs, OCR-matched quotes, timestamp enum | 4 |
| R4 | Cutoff leakage through any tool | M | H | 54 outcome / 11 secondary (+44 peer secondary) / 116 limit rows after as_of | Snapshot choke point + leakage assertion in every handler | 3 |
| R5 | Creative-gated eligibility ignored | M | H | "Placement approval requires…" template (20) | Creative constraints with evidence refs; `ask_creative` | 5–6 |
| R6 | Evaluator shares the agent's wrong assumptions | M | M | — | Gold tests per assumption, LP check, independent judge, stratified audit | 7 |
| R7 | Usage report misleading because the final run hit the cache | M | M | — | Final run uncached; run ID stamped | 9 |
| R8 | API keys, rate limits or provider outage | M | H | — | Retries, resumable runner, deterministic fallback | 4 |
| R9 | Packaging errors (paths, missing reports or traces, secrets, nested zips) | M | H | — | Allowlist staging, verify script, clean-room rerun, secret grep | 11 |
| R10 | Statistical errors (mean of ratios, pooling across markets or windows, Simpson) | M | M | 522 rows with measurement definitions | Ratio of sums, per-scope gates, definition-matched pooling, breakdown tool | 3 |
| R11 | Non-English OCR gaps | M | L | ko-KR, VN, IN locales | Multilingual ASR, VLM fallback, record the OCR language | 5 |
| R12 | Frontend consumes core build time | H | M | — | Built after CSV + evaluator; Streamlit fallback | 8 |
| R13 | Overfitting prompts to samples | M | M | — | Samples used for format only; scored IDs never in prompts; ID-swap metamorphic test | 4–7 |
| R14 | Transcript requirements (log.txt, hosted-chat export) missed | M | M | This session is a hosted chat | Keep log.txt per turn; export this conversation; note the format in log.txt | 11 |
