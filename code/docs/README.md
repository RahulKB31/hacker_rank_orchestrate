# Planning documents: CampaignIQ (HackerRank Orchestrate, December 2026)

Status: **planning, awaiting approval.** No solution code yet.

| Read in this order | Purpose |
| --- | --- |
| [PROJECT_UNDERSTANDING.md](PROJECT_UNDERSTANDING.md) | Challenge interpretation, repo and dataset findings, constraints, assumptions A1–A7 |
| [ARCHITECTURE_REVIEW.md](ARCHITECTURE_REVIEW.md) | Self-critique of v1, alternatives, **revised v2 architecture (authoritative)** |
| [ARCHITECTURE_DIAGRAMS.md](ARCHITECTURE_DIAGRAMS.md) | All v2 diagrams (high-level, components, sequence, data flow, tools, decisions, errors, evaluation, ER) |
| [TECHNICAL_ARCHITECTURE.md](TECHNICAL_ARCHITECTURE.md) | v1 detail: component internals, tool list, model routing (v2 overrides noted at top) |
| [TECHNOLOGY_COMPARISON.md](TECHNOLOGY_COMPARISON.md) | Stack decisions with reasons |
| [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) | 11 phases with tasks, acceptance criteria, estimates |
| [PRIORITY_MATRIX.md](PRIORITY_MATRIX.md) | Impact × effort, MVP vs advanced, build order |
| [RISK_REGISTER.md](RISK_REGISTER.md) | 14 ranked risks with evidence and mitigations |
| [EVALUATION_STRATEGY.md](EVALUATION_STRATEGY.md) | Evaluator layers, judge rubric, metamorphic tests, verdict rules, reports |
| [EDGE_CASE_MATRIX.md](EDGE_CASE_MATRIX.md) | 39 edge cases: detection, behaviour, recovery, test |
| [UI_UX_DESIGN.md](UI_UX_DESIGN.md) | Frontend pages and API contract (v2 trims to 5 CampaignIQ screens) |
| [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md) | Directory layout and module contracts |
| [CLAUDE_CODE_PROMPTS.md](CLAUDE_CODE_PROMPTS.md) | Phase-by-phase prompts for Claude Code (with CLAUDE.md at repo root) |
| `investigation/` | Read-only profiling and probe scripts behind every number in these docs |

Reproduce the investigation numbers (from the repo root):

```bash
python3 -I code/docs/investigation/profile2.py dataset
python3 -I code/docs/investigation/profile3.py dataset
python3 -I code/docs/investigation/probe_alloc.py dataset      # 37/37 sample allocations
python3 -I code/docs/investigation/review_checks.py dataset    # scored-vs-sample template gap
```
