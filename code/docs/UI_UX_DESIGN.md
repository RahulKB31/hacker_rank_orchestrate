# UI_UX_DESIGN.md

> **v2:** product name **CampaignIQ**. Scope trimmed to 5 screens (Portfolio · Case workspace · Evidence & creatives · Experiments · Evaluation & observability); see ARCHITECTURE_REVIEW.md §12. React (Vite + Tailwind + Recharts) served by FastAPI if at least 8h remain after the CSV and evaluator; otherwise Streamlit. The page specs below still describe the content of each view.

## Position

The UI does not affect `output.csv` scoring, but it helps a lot in the AI interview and the demo. It is built **after** a valid CSV and the evaluator exist. It reads the same API and traces as the evaluator, so it can never show something the agent didn't do.

**Framework: Streamlit multipage + custom theme + Plotly.** React would give marginally more control at roughly three times the build time. The views here are data tables, charts, media and traces, which Streamlit handles natively. A FastAPI backend serves both the UI and the CLI.

## Information architecture

```mermaid
flowchart TB
  NAV[Sidebar: run selector · case search · live/offline mode]
  NAV --> P1[1 Overview]
  NAV --> P2[2 Run a request]
  NAV --> P3[3 Plan]
  NAV --> P4[4 Evidence explorer]
  NAV --> P5[5 Creative viewer]
  NAV --> P6[6 Decision explainer]
  NAV --> P7[7 Evaluation]
  NAV --> P8[8 Traces & usage]
  P3 --- P4 --- P5 --- P6
```

Pages 3–6 share one `case_id` state, so clicking any ad or scope jumps to its evidence.

## Pages

> v1 page list. v2 maps these 8 into 5 screens: Portfolio = 1 · Case workspace = 2 + 3 + 6 · Evidence & creatives = 4 + 5 · Experiments = the comparison parts of 6 · Evaluation & observability = 7 + 8.

| Page | Layout | Components | Data source |
| --- | --- | --- | --- |
| 1 Overview | KPI row (clients 30, campaigns, requests 500, total historical spend, % budget allocated, guardrail pass rate) → objective mix donut → per-campaign health table (funded %, held $, failing guardrails) | `st.metric`, Plotly, AgGrid-style dataframe | Warehouse + run results |
| 2 Run a request | Pick a request or paste a custom one (form for CSV fields + question) → **Run** → live step list (parse → snapshot → solver → agent turns → validator) with timings | `st.status` streaming from `/plan` SSE | API |
| 3 Plan | Budget waterfall (budget → each allocation → unallocated) · allocation table with binding-cap badges · decision-metric cards (primary, secondary vs limit gauge, status chip) | Plotly waterfall, gauges | Plan JSON |
| 4 Evidence explorer | Scope × ad matrix (CPO heatmap, ✗ for guardrail fail, ⏳ for pending) · funnel per delivery (impr → click → start → outcome) · timeline of report publication vs `as_of` and deadline (shows *why* a pending result can't count) | Heatmap, funnel, Gantt-style timeline | Facts + snapshot |
| 5 Creative viewer | Side-by-side variants: image or video player, copy and CTA, media-card fields; video timeline with segment drop-off and CTA-click bars aligned to frames; click a timestamp to seek | `st.video(start_time)`, Plotly bars | Media cards + segments |
| 6 Decision explainer | One card per candidate: Funded / Rejected (reason) / Held (pending until date) / Cap-bound; "What would change this" list from `what_if`; analysed and proposed comparisons rendered as arm tables | Expanders, tables | Solver ledger + plan |
| 7 Evaluation | Pass/warn/fail donut, per-layer bars, filterable case table, gold-sample diff view, metamorphic results, latency histogram | Plotly, dataframe | `evaluation/*.json` |
| 8 Traces & usage | Per-case step tree (tool calls, args, results, model responses, tokens, errors, repairs); usage by model; cost | JSON viewer, tables | Trace JSONL + usage log |

## Visual language

Neutral background, one accent colour, status colours used only for status (pass, fail, pending, unavailable), monospace for IDs, and every ID clickable to its evidence. The palette and chart conventions will follow a validated, colour-blind-safe set.

## Frontend–backend interaction

`GET /requests`, `GET /cases/{id}` (plan + facts + trace), `POST /plan` (runs one request, streams steps over SSE), `POST /run` (batch, returns a job ID), `GET /eval/latest`, `GET /media/{path}`. The UI holds no business logic.
