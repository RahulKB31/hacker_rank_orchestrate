# EDGE_CASE_MATRIX.md

Legend for tests: **U** unit, **I** integration, **F** synthetic fixture DB, **S** a real sample/scored case that exhibits it.

| # | Edge case | Detection | Expected behaviour | Recovery | Test |
| --- | --- | --- | --- | --- | --- |
| 1 | Client has no campaign data at cutoff | Snapshot has 0 visible deliveries | Allocate $0, unallocated = budget. Propose a test if budget allows. | — | F |
| 2 | Scope has no deliveries | Fact table empty for scope | Scope not fundable. Cite the scope as "no evidence". | — | F |
| 3 | Ad has no media / no copy | `media_path=''`, `ad_copy` NULL (8 / 3 rows) | No creative claims about that element. Decisions on metrics only. | Card status `none` | U + S |
| 4 | Carousel (multi-path media) | Newline in `media_path` (6 ads) | Card per frame. References cite the frame index. | — | U + S (CHAGEE, DailyObjects) |
| 5 | Variants with conflicting performance | Same ad, two scopes, opposite pass/fail | Decide per scope. Never pool across markets for the decision. | — | S case_01 |
| 6 | One market has incomplete reporting | Secondary or outcome `count` NULL + `settles_on` | Status `pending`, `meets_limit: null`, not funded. State the settle date vs the deadline. | `what_if` shows the result if it cleared | S case_01, 19 |
| 7 | Report restated | > 1 row per (delivery, event) | Use the latest `reported_on <= as_of`. Cite that report ID. | — | U (167 + 76 series) |
| 8 | Report published after `as_of` | `reported_on > as_of` | Invisible. May be mentioned only as "arrives on X". | — | U leakage test on every tool |
| 9 | Many clicks, no qualifying outcomes | No `success_event` row / count 0 | Not fundable. Explicit "clicks ≠ outcomes" note when the question raises it. | — | S case_22 (installs leader) |
| 10 | Cheap outcomes, guardrail breach | Secondary fails the operator | Not funded. Reported with its CPO as the tempting option. | — | S case_01, 02 |
| 11 | Exactly at the limit | rate == limit | Operator decides (`<=`/`>=` pass at equality) | — | S case_25 |
| 12 | Excellent but tiny sample | n small (Wilson width > limit headroom) | Funded if the confirmed rule passes. Rationale flags fragility. One-more-failure what-if. | Propose a test | S case_08, 28 |
| 13 | Ad limit superseded | Multiple limit rows per (scope, ad) | Latest effective and visible row wins. Cite it. | — | U (194 pairs) |
| 14 | Limit announced but not yet effective | `effective_on > as_of` | Not applied today. Mentioned if relevant. | — | U (68 rows) |
| 15 | Zero cap (scope or ad) | `max_spend_usd = 0` | Not funded. Explain ("buy has ended", "names the other city's parlour"). | — | S case_03, 17, 35 |
| 16 | Eligible scope with NULL cap | `eligible=1, max NULL` (80) | Bounded by budget and ad limits only (per A3). Flag in the rationale. | — | F + scored |
| 17 | ~~Unit-capacity limit~~ | — | **Dropped (Phase 2):** every `remaining_capacity` row also has a dollar cap, which is the limit applied (A4 moot). | — | — |
| 18 | Allocation would exceed budget | Solver invariant | Impossible by construction. The validator double-checks. | Validator reject | Property test |
| 19 | All candidates violate the guardrail | No passing pairs | $0 allocated. Explain per scope. Propose a test aimed at the secondary metric. | — | S case_13 |
| 20 | No candidate has enough evidence | Min-outcome rule from RequestSpec unmet | Hold money. State the threshold and the gap. | — | Scored case_43 |
| 21 | Near-identical performance | CPO within rounding | Deterministic tie-break (secondary headroom, then ID). Say "statistically indistinguishable". | Propose a test | U |
| 22 | Market-dependent performance | Same ad ranks differently by scope | Per-scope decisions. Comparison across markets labelled whole-ad, not element. | — | S case_20 |
| 23 | Recent vs historical disagree | Multiple deliveries with diverging CPO | Pool only same-definition, same-window deliveries. Otherwise report both and use the most recent settled one. Flag. | — | F |
| 24 | Ineligible audience in an eligible city | Scope eligible=0 with the same region | Exclude. Explain "city name alone gives the wrong answer". | — | S case_02, 15 |
| 25 | Peer ad used as benchmark | `ad_source='peer'` | Ideas only. Benchmark only if goal, audience and window are comparable. Otherwise say why not. | — | S case_33 |
| 26 | Measurement definition conflicts with the request | `measurement_definition` ≠ brief/request | Status `unavailable` or flagged. Not counted as the qualifying outcome. | — | F + scored |
| 27 | Comparison doesn't isolate the claimed element | `changed_element` lists several changes | Credit the whole ad. Propose an isolating test. | — | S case_32 |
| 28 | Three-arm comparison | 3 arms | Report all arms. Pairwise vs control. | — | U (14 tests) |
| 29 | Test priced in request or limit reason | Prices or fees parsed | `estimated_cost_usd`, `available_for_test_usd`, `fits_budget`; `fits_deadline` only if a result-by date is given | — | S case_636/637 (these are sample case IDs in sample_marketing_requests.csv) |
| 30 | Zero budget | budget = 0 | No allocations. Still answer the creative or test ask. | — | S case_34 |
| 31 | Media missing or corrupt | ffprobe or PIL error | Card `unreadable`. No visual claims. | — | F |
| 32 | Same media referenced by several ads | Hash collision across ads | One card reused | — | U |
| 33 | Unknown case/campaign ID, invalid budget, duplicate request | Lookup miss / negative or non-numeric / duplicate ID | Row still emitted with $0 allocated and an explanatory rationale; duplicates processed independently | — | F |
| 35 | Reopened report series | Secondary series goes confirmed → pending → confirmed across `reported_on` | Latest visible row wins (A1), even when it is pending: status `pending`, `meets_limit: null`, ad deferred. The request text in the one real instance says "if the latest audit is pending, defer that ad". | — | U (generic test in test_snapshot.py) |
| 34 | LLM invalid structured output | Pydantic error | Re-ask with the error ×2 | Template fallback | I (fault injection) |
| 35 | Tool call fails | Exception | Structured error to the agent | Counts toward the turn budget | I |
| 36 | Model API unavailable | Retries exhausted | Case marked degraded. Deterministic plan + template narrative. | Resume later from cache | I |
| 37 | Agent reasoning loop | Turn budget (5) / repeated identical call | Force submit | — | I |
| 38 | Unsupported claim / invented number | Validator span and ID checks | Repair ×2 | Template fallback | I + evaluator L3 |
| 39 | Malformed CSV values | Serializer round-trip parse | Never written. Serializer is the only writer. | — | U |
