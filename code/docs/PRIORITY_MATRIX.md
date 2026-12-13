# PRIORITY_MATRIX.md

## Impact × effort

| | **High impact** | **Lower impact** |
| --- | --- | --- |
| **Low effort** | Case Compiler (snapshot, facts, statuses) · Decision Engine + ledger · CSV writer + schema gates · verbatim-span extraction · enum citations · usage logging · uncached final run | Wilson fragility notes · docs index |
| **High effort** | Orchestrator with retrieval checklist · constraint interface + verifier · fact-placeholder narratives · media cards with segment-boundary frames + ASR · comparisons + test costing · evaluator (hard gates, LP, judge, metamorphic, audit) | CampaignIQ React UI · `ask_creative` targeted VLM queries · OpenCV similarity |

## MVP vs advanced

| Capability | MVP (must ship, in order) | Advanced (if time) |
| --- | --- | --- |
| Data | Warehouse views, snapshot, facts, statuses | Data-validation report page |
| Request understanding | Extraction with spans + coverage tags | Template taxonomy dashboard |
| Decision | Engine + ledger + typed constraints | Wilson fragility, what-if explorer |
| Agent | Manifest-first loop, retrieval checklist, validator, fallback | `compare_breakdown` Simpson flags |
| Multimodal | OCR + VLM + ASR cards, segment-boundary frames | `ask_creative`, perceptual-hash similarity, fatigue signals |
| Experiments | Analysed tests from `ab_tests`; proposed test with decision rule; cost/deadline feasibility | Sample-size estimates for proposals |
| Evaluation | Hard gates, retrieval checks, gold diff, judge, `evaluation.md`, `usage_report.md` | LP check, metamorphic suite, stratified audit |
| UI | Streamlit: case workspace + evaluation | Full CampaignIQ (5 screens, React) |
| Submission | Packaging + verify scripts, README, log.txt | Clean-room rerun automation |

## Build order

1. Case Compiler → 2. Decision Engine (37/37 regression) → 3. CSV writer + hard gates → 4. Extraction + constraints → 5. Orchestrator + validator + fallback → **first full CSV** → 6. Media cards → 7. Evaluator → 8. Depth (comparisons, peers, breakdowns) → 9. UI → 10. Final uncached run + packaging.
