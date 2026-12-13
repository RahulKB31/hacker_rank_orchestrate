# PROJECT_UNDERSTANDING.md

HackerRank Orchestrate · December 2026 · "Are the Campaigns Working?"
Status: planning, for review. No implementation code yet.
Every number below comes from profiling the cloned repository (`dataset/` read-only). The profiling scripts are in `docs/investigation/`.

---

## 1. The challenge in one paragraph

For each of **500 scored marketing requests**, the agent decides which client ads to fund, in which eligible scopes (market × audience × placement), and how much to spend. It works from the evidence visible at the request's `as_of` cutoff. The client has one **primary objective** to optimise and one **secondary metric with a hard limit**. Budget that the evidence cannot back is left unallocated. The plan comes with the metrics behind it, creative keep/edit/make recommendations, analysed or proposed A/B comparisons, citations to source records, and a short rationale. A separate **evaluator** must review every scored case from evidence retrieval to decision, and must report token usage and cost.

## 2. Repository findings

| Path | What it is | Notes |
| --- | --- | --- |
| `problem_statement.md` | Full contract | Output columns, JSON rules, evaluation questions, usage report requirements |
| `README.md` | Quick start, dataset table, packaging | Output goes to `output.csv` at the **repo root**, not `dataset/` |
| `AGENTS.md` | Rules for the *coding* agent | Append-only `log.txt` with a fixed per-turn format; use `as_of` as the cutoff |
| `SUBMISSION.md` | Packaging | `code.zip` (code, prompts, deps, README, **scored agent traces**, `evaluation/evaluation.md`, `evaluation/usage_report.md`); `output.csv`; `chat_transcript.zip` = `log.txt` + `agent-trace.zip`. **Never hand-edit `output.csv`.** |
| `agent_trace_instructions.md` | How to export coding-agent sessions | Per-tool folders inside `agent-trace/` |
| `code/main.py`, `code/evaluation/main.py`, `evaluation.md`, `usage_report.md` | Starter files | **All empty.** This is a greenfield build. |
| `dataset/` | 8 SQLite DBs, 2 request CSVs, sample output, 30 briefs, media | See §3 |

There is no starter API, no dependency manifest and no pinned model. The model, framework and UI are our choice.

## 3. Dataset understanding

### 3.1 Entity model

```mermaid
erDiagram
    REQUEST ||--o{ CASE_SCOPE : "case_id"
    REQUEST }o--|| BRIEF : "campaign_id"
    CASE_SCOPE ||--o{ DELIVERY : "scope_id"
    DELIVERY }o--|| AD : "ad_id"
    AD }o--o{ MEDIA_FILE : "media_path (newline-separated list)"
    DELIVERY ||--o{ OUTCOME_REPORT : "delivery_id (funnel + outcome, restated over time)"
    DELIVERY ||--o{ SECONDARY_REPORT : "delivery_id (num/den, restated)"
    DELIVERY ||--o{ VIDEO_SEGMENT : "delivery_id"
    DELIVERY ||--o{ AB_ARM : "delivery_id"
    CASE_SCOPE ||--o{ AD_LIMIT : "scope_id + ad_id"
```

Join path for one case: `request.case_id → case_scopes → delivery_report (scope_id) → ads (ad_id) → outcome / secondary / video / ab rows (delivery_id)`, plus `ad_limits (scope_id, ad_id)` and the brief (`campaign_id`). Every delivery maps to a known scope. No delivery's ad comes from a different campaign than its case.

### 3.2 Tables

| Source | Rows | Grain | Key facts and traps |
| --- | --- | --- | --- |
| `marketing_requests.csv` | 500 | case | Objectives: `cost_per_outcome` 418, `net_value` 52, `max_confirmed_outcomes` 30. Operators: `<=` 490, `>=` 10. Budgets $120–$215. `outcome_value_usd` set on 36 rows, `incentive_cost_usd` on 10. 33 distinct secondary metrics. `as_of` from 2026-01-13 to 2026-12-20. **171 question texts appear twice** with different case IDs and different scopes. |
| `sample_marketing_requests.csv` + `sample_output.csv` | 37 + 37 | case | Worked plans. Use them for development and evaluation only, never as lookups. |
| `campaign_briefs/*.md` | 30 | campaign | ~3,500 words in total. Goal, audience, qualifying-outcome definition, attribution windows, total budget and testing allowance. |
| `case_scopes.sqlite` | 1,239 | scope | 45 peer scopes (`case_id` NULL). Of client scopes: 646 eligible with a cap, **80 eligible with no cap (NULL)**, 468 ineligible. Scopes per case: 1–4. Same city can appear as both an eligible and an ineligible audience (sample case_02). |
| `ads.sqlite` | 221 | ad variant | 207 campaign + 14 peer. 8 have no media, 3 have no copy. **`media_path` can hold several newline-separated paths** (carousels). A naive `exists()` check reports these as "missing". |
| `media/` | 88 files, 23 MB | file | 39 brand folders: 30 clients and 9 peers. JPGs and MP4s, largest 3 MB. **Videos have audio tracks.** |
| `delivery_report.sqlite` | 2,155 | delivery | Impressions, clicks, interactions, video_starts, spend. No zero-spend or zero-click rows. 1–5 deliveries per scope. |
| `outcome_reports.sqlite` | 4,571 | delivery × event × reported_on | `stage` = funnel or outcome. **167 restated (delivery, event) series.** 62 pending rows (`count` NULL, `settles_on` set). 522 rows carry a `measurement_definition` that can differ from the brief (for example a 48-hour window). |
| `secondary_reports.sqlite` | 2,193 | delivery × metric × reported_on | Numerator/denominator/window. 77 pending, 76 restated, 61 distinct metric names. |
| `ad_limits.sqlite` | 792 | scope × ad × reported_on | **194 superseded (scope, ad) pairs** (provisional → signed → revised). 21 zero-dollar caps. 18 carry `remaining_capacity` (units). **68 rows have `effective_on` later than `reported_on`**: announced before they apply. Free-text `reason` holds test-slot dates and per-arm media floors. |
| `ab_tests.sqlite` | 210 | comparison × arm × delivery | 98 comparisons: 84 with two arms, 14 with three. Free-text `assignment_method`, `changed_element`, `held_fixed`. 96 scored cases touch at least one test. |
| `video_segment_metrics.sqlite` | 594 | delivery × time window | 270 video deliveries. Playbacks at start/end and CTA clicks per window, in ms from the start of the original video. |

### 3.3 Cutoff and leakage traps in the scored set

Measured over the deliveries reachable from the 500 scored cases:

- **54** outcome reports and **11** secondary reports on client deliveries, plus **44** secondary reports on peer deliveries (20 cases), are published after `as_of`. They must be invisible. No peer outcome report is late.
- **116** ad-limit rows are reported after `as_of` (limits exist only for client scopes).
- **42** deliveries have no row for the request's success event, only funnel events such as clicks, installs or form submits. This is the "more clicks ≠ better" trap.
- **30** secondary rows measure a different metric than the request's limit metric.

### 3.4 Metric semantics the agent must respect

| Confusion | Correct treatment |
| --- | --- |
| Clicks or installs vs. conversions | Only the request's `success_event` (stage `outcome`) counts as a qualifying result. Funnel events are diagnostics. |
| Attributed vs. fulfilled or retained | The request text and the brief define the event, e.g. "kept through the return window". A report whose `measurement_definition` conflicts with that definition is flagged, not silently used. |
| Spend vs. cost per result | Primary value = Σ spend / Σ confirmed outcomes over the same deliveries. Never divide a scope's spend by another scope's outcomes. |
| Return or guardrail rate | numerator / denominator from the latest report visible at cutoff. Pending → `meets_limit: null`. A zero denominator → `unavailable`. |
| Exactly at the limit | The operator decides: `<=` passes at equality. Sample case_25 tests this. |
| Historical vs. pending | Pending data cannot back today's money. It can appear as "revisit if X clears by date Y". |
| Ad-level vs. creative-level | Credit a creative element only when an A/B comparison isolates that element. Otherwise compare whole ads. |
| Peer ads | Ideas only. A benchmark only when goal, audience and measurement window are comparable. Sample case_33 shows why usually not. |

### 3.5 What the worked samples teach

- **Allocation is a capped greedy fill.** Rank (ad, scope) candidates that have confirmed outcomes **and** a confirmed secondary pass, then fill `min(ad limit, remaining scope cap, remaining budget)`. Scope caps are shared across ads (case_16, case_26). A throwaway probe implementing only this rule matches **37/37 sample allocations exactly**. Details in §6.
- `unallocated_budget_usd` = budget − Σ allocations. Proposed test costs are not deducted.
- `decision_metrics_json` lists every (ad, scope) that affected the decision, including failing and pending ones. Samples add `spend_usd` and `qualifying_outcomes`.
- `evidence_refs_json` cites the case, the scopes (caps), the outcome and secondary reports, the deliveries, the limits, the tests and the video segments. Each citation comes with a short human note.
- Rationales are two or three plain sentences that name the winner, the failing temptation and the reason money is held.
- Request text carries case-specific rules: signed per-ad contribution terms, "require at least 9 confirmed outcomes", "use delivery_1963 as the reference extract", per-arm test prices, result-by dates. **This is where an LLM is needed.**

## 4. Constraints

**Hard (from the contract)**
1. Exact header and order: `case_id,allocations_json,unallocated_budget_usd,decision_metrics_json,creative_recommendations_json,comparisons_json,evidence_refs_json,rationale`.
2. Exactly 500 records, one per scored `case_id`. UTF-8, LF line endings, compact single-line JSON. `[]` for empty, `null` for pending, `0` for a measured zero.
3. Read the CSVs **and the local media**. Run through the solution's own API or entry point. No hand edits.
4. No hardcoded labels or file-specific answers. A purely deterministic or regex solution is penalised.
5. The evaluator gives one verdict per scored case, plus a usage report with tokens and costs from the final run.
6. `code.zip` includes the scored agent traces. `chat_transcript.zip` includes `log.txt` and `agent-trace.zip`.
7. No secrets in any artifact.

**Practical**
- 24-hour hackathon. A 30-minute AI interview follows submission.
- The workspace I am running in has 2 CPU cores and no GPU. Your own machine may differ. Media work must be cached and done once.

## 5. Assumptions and open questions to confirm in Phase 2

| # | Assumption | How we will verify it |
| --- | --- | --- |
| A1 | Visible = `reported_on <= as_of`. Latest visible restatement wins. | Already consistent with 37/37 samples. Keep as a regression test. |
| A2 | An ad limit applies when `reported_on <= as_of` **and** `effective_on <= as_of`. Future-effective limits are mentioned, not applied. | **Kept (Phase 2).** Cannot be tested on gold: all 68 future-effective rows are in scored cases (0 samples), are visible at `as_of`, and take effect after the decision deadline. The request texts ("before the next operating cutoff") support applying only limits in force at `as_of`. The snapshot keeps these rows in `limits_announced`, citable but never applied. |
| A3 | `max_spend_usd` NULL on an eligible scope = no scope cap. Budget and ad limits bind. | **Approved (Phase 2).** Nothing in the 73 scored cases or their briefs implies a hidden cap. Plans state when the budget is the only binding limit and add a linear-returns caveat when an allocation exceeds 2× the pair's past spend. |
| ~~A4~~ | **Dropped (Phase 2): moot.** All 18 rows with `remaining_capacity` also carry `max_spend_usd`; 17 are 0 units with a $0 cap, and gold allocates exactly the dollar cap. Units never need converting; the dollar cap is the only limit applied. | See reports/data_validation.md §A4. |
| A5 | `net_value` ranks by (outcomes × value − incentive − spend) / spend, with per-ad values taken from the request text when present. | Sample case_12 ranks per dollar. Scored requests give per-ad signed terms. |
| A6 | `max_confirmed_outcomes` ranks by confirmed outcomes, tie-broken by CPO. | Sample case_03. |
| A8 | A delivery whose `delivery_date > as_of` is invisible, even if a report row about it exists. The snapshot applies this together with `reported_on <= as_of`. | **Kept as the conservative rule (Phase 2).** Hides 14 deliveries, all in 4 sample cases; gold cites none, and turning A8 off still gives 37/37, so it is never decisive. Covered by the leakage tests. |
| A7 | Several deliveries of the same ad in the same scope are pooled when they share event and window definitions. | Test with the 3–5-delivery scopes. |

## 6. Feasibility probe result

`docs/investigation/probe_alloc.py` (~80 lines, throwaway) applies A1, A2, A5 and A6 plus the greedy fill. It reproduces **every** sample allocation and unallocated amount. Three consequences:

1. Arithmetic, cutoffs and caps should be **deterministic, tested code**. An LLM must never be the source of a dollar figure.
2. Quality differences between submissions will come from **(a)** parsing request-specific rules correctly, **(b)** creative and comparison reasoning with exact timestamps and copy lines, **(c)** complete and correct citations and statuses, and **(d)** honest rationales. That is where the agent's LLM work goes.
3. **Caveat found in review:** none of the 500 scored requests shares an opening with the samples (138 distinct openings). 40 require minimum outcome counts, 57 name a reference delivery, 46 name an ad in a conditional rule, and 73 have an eligible uncapped scope. The probe funds 499/500 scored cases because it ignores those text rules. 37/37 shows the core arithmetic is right, **not** that allocation is solved. See ARCHITECTURE_REVIEW.md §0.
4. The 37 samples alone over-represent the easy cases. The 171 duplicate-text pairs in the scored set give a free metamorphic test: same question, different data, so decisions should differ exactly where the data differs.
