"""Intent taxonomy for request questions. ANALYSIS ONLY.

Used to write code/reports/template_taxonomy.md and uncapped_scopes.md, and later
to stratify evaluation (the 25-case audit). It must never be imported by the agent,
the decision engine or prompts: CLAUDE.md rule 3 forbids template-specific branches
in the solution. The agent learns rules from the request text via extraction.

Rules are ordered; the first match wins. Each intent names the rule that moves money.
"""
from __future__ import annotations

import re

# (intent, short label, what decides the money, pattern over the lower-cased question)
INTENTS: list[tuple[str, str, str, str]] = [
    ("benchmark_reference", "Benchmark / reference extract",
     "Peer or past report is a benchmark only if goal, audience, window match; named reference delivery scopes the review",
     r"engagement target|past campaign report|reference extract"),
    ("new_creative_brief", "New creative brief",
     "No allocation change; brief grounded in existing and peer creative",
     r"brief for one new|new still-image ad"),
    ("min_evidence_gate", "Minimum confirmed outcomes gate",
     "An option needs at least N confirmed outcomes before it is funded",
     r"at least \d+ confirmed outcomes"),
    ("contribution_booking", "Net contribution, one full booking",
     "Signed per-unit contribution minus credits and media; at most one whole booking; hold if none positive",
     r"(full-budget alternatives|one more \$\d+ block|full placement|booking|reservation|reserv).*contribution|contribution.*(full-budget alternatives|booking|reservation|full placement|pay back)"),
    ("block_projection", "Indivisible block, projected outcomes",
     "One whole signed block; projected outcomes = floor(block / historical spend x outcomes); no partial blocks",
     r"book at most one complete block|no partial blocks|full-budget alternatives"),
    ("audited_quality_floor", "Audited quality floor",
     "An audited rate (from the request text) must clear a floor before ranking by cost",
     r"audited rate must be at least|source audit|audit.*before (booking|comparing)"),
    ("shared_cap_rollout", "Shared cap across ads + draft test",
     "A text-stated shared cap over several ads (latest effective one) bounds the rollout; test awaiting approval does not move money",
     r"shared cap covers"),
    ("rollout_then_priced_test", "Rollout first, then priced test slot",
     "Fund rollout up to caps; test cost (per-arm prices, fees) vs remaining balance; deadline feasibility",
     r"separate test slot|price the test|price the london|both arms can (report|settle)|result deadline|readout after funding|test inventory|signed (new york )?placement quote"),
    ("split_with_draft_test", "Split across two markets + draft test",
     "Per-market caps and current clearances; the awaiting-approval test must not change today's spend",
     r"how should we split \$\d+ across"),
    ("operating_cutoff_capacity", "Capacity before the next operating cutoff",
     "Only limits effective by the decision window apply; announced next releases do not",
     r"next operating cutoff"),
    ("conditional_followup_test", "Conditional follow-up test",
     "Named ad gets a follow-up test only if its cohort settled at zero; funding follows evidence",
     r"only if the current cohort has a settled count of zero"),
    ("funnel_vs_outcome", "Funnel metric vs qualifying outcome",
     "Rank on qualifying outcomes, never on taps, starts or gross orders",
     r"final result disagree"),
    ("creative_gated_placement", "Creative must match a placement rule",
     "The shipped creative (art, copy, CTA, clip, address) must satisfy the signed placement or inventory note",
     r"placement review|placement approval|placement note|handoff|sign-?off|clearance|trafficking note|inventory (note|requirement|reservation)|production (note|rule|clearance)|signed (creative|render|conditions)|availability note|actual (art|footage|clip|shoe|product image)|visible in the asset|approved context|live brief|current brief|inventory-approved|what is actually visible|portion (that actually ran|viewers saw)|served (cut|playback)|what played"),
    ("element_credit_claim", "Claimed credit for one creative element",
     "Element credit only when a comparison isolates it; fund on whole-ad outcomes",
     r"credits (one|a single) creative|performance deck|a/b report|credit(ed)? to the (new|translation)|caption lift|carried forward|reconstruct the|readout|telugu|completed comparison|finished a/b|observed lift|strong .* challenger"),
    ("reconciliation", "Dashboard vs signed reconciliation",
     "Use the latest signed reconciliation at cutoff, not the newer dashboard; bound unresolved cases",
     r"reconciliation|unresolved"),
    ("rollout_efficiency", "Next spend by efficiency",
     "Capped greedy on the objective with per-scope guardrails; explain which breakdown matters",
     r"where would the next spend|which creative earns the next|can we commit the last|where should the next|three fixed booking"),
]
_COMPILED = [(i, label, money, re.compile(p)) for i, label, money, p in INTENTS]
UNCLASSIFIED = "unclassified"


def classify(question: str) -> str:
    q = question.lower()
    for intent, _, _, pat in _COMPILED:
        if pat.search(q):
            return intent
    return UNCLASSIFIED


def opening(question: str, n: int = 6) -> str:
    return " ".join(question.lower().split()[:n])
