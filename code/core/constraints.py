"""Typed constraints: the only way request semantics can move money (CLAUDE.md rule 5).

Each constraint carries either a verbatim `span` copied from the request question
or `evidence` (source IDs inside the case snapshot), usually both. Nothing here is
trusted: `core.constraint_verifier.verify` checks every field against the request
text and the snapshot before the solver sees it.

Solver effects (optimisation/solver.py):

| kind                 | effect on money                                                     |
| -------------------- | ------------------------------------------------------------------- |
| min_outcomes         | removes pairs with fewer than `n` confirmed qualifying outcomes      |
| shared_cap           | Σ allocation over `ad_ids` ≤ amount of the statement in force       |
| whole_block          | only listed blocks are fundable, each at exactly its price; ≤ 1 if `at_most_one` |
| conditional_test     | none (evaluated for the test recommendation only)                   |
| creative_requirement | removes ads whose shipped creative does not verifiably meet the rule |
| reference_evidence   | none (names the benchmark and checks comparability)                 |
| value_terms          | replaces the per-outcome value in net_value (changes ranking)       |
| quality_floor        | removes pairs whose extra rate fails, is pending or unavailable     |
| source_precedence    | chooses which visible report counts (changes the facts)             |
| worst_case_rate      | a pending rate counts as passing only if its worst case passes      |
| projected_options    | only the stated fixed options are bookable, each at most once       |

Engine rules that are *not* constraints: a proposed or draft test never changes
today's allocation; A2 (limits in force at as_of) stays in the snapshot.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    span: Optional[str] = Field(None, description="Verbatim text copied from the request question")
    evidence: tuple[str, ...] = Field((), description="Source IDs in the case snapshot that state the rule")
    note: Optional[str] = None

    @model_validator(mode="after")
    def _grounded(self):
        if not (self.span and self.span.strip()) and not self.evidence:
            raise ValueError("a constraint needs a verbatim span or an evidence reference")
        return self


class MinOutcomes(_Base):
    kind: Literal["min_outcomes"] = "min_outcomes"
    n: int = Field(ge=1)


class SharedCap(_Base):
    kind: Literal["shared_cap"] = "shared_cap"
    ad_ids: tuple[str, ...] = Field(min_length=2)
    amount_usd: float = Field(ge=0)
    effective_on: Optional[date] = None


class Block(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    ad_id: str
    scope_id: str
    price_usd: float = Field(gt=0)
    evidence: Optional[str] = Field(None, description="limit_id (or other record) that states the price")


class WholeBlock(_Base):
    kind: Literal["whole_block"] = "whole_block"
    blocks: tuple[Block, ...] = Field(min_length=1)
    at_most_one: bool = True
    require_positive_net_value: bool = False


class ConditionalTest(_Base):
    kind: Literal["conditional_test"] = "conditional_test"
    ad_id: str
    condition: Literal["settled_zero"] = "settled_zero"


class CreativeCheck(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Literal["copy_contains", "copy_excludes", "cta_equals", "media_shows", "media_excludes"]
    value: str = Field(min_length=1)


class CreativeRequirement(_Base):
    kind: Literal["creative_requirement"] = "creative_requirement"
    ad_ids: tuple[str, ...] = Field((), description="Ads the rule governs; empty = every client ad in scope_ids")
    scope_ids: tuple[str, ...] = ()
    checks: tuple[CreativeCheck, ...] = Field(min_length=1)


class ReferenceEvidence(_Base):
    kind: Literal["reference_evidence"] = "reference_evidence"
    role: Literal["benchmark", "reference"] = "reference"
    source_id: str = Field(description="delivery or report the request names")


class ValueTerms(_Base):
    kind: Literal["value_terms"] = "value_terms"
    values_usd: dict[str, float] = Field(min_length=1, description="ad_id -> signed value per qualifying outcome")
    effective_on: Optional[date] = None
    subtract_request_incentive: bool = False


class QualityFloor(_Base):
    kind: Literal["quality_floor"] = "quality_floor"
    metric: str
    operator: Literal[">=", ">", "<=", "<"] = ">="
    limit_pct: float


class SourcePrecedence(_Base):
    kind: Literal["source_precedence"] = "source_precedence"
    prefer: str = Field(min_length=3, description="phrase that marks the preferred report's measurement_definition")
    over: Optional[str] = Field(None, description="phrase that marks the demoted source")


class WorstCaseRate(_Base):
    """A pending secondary report whose unresolved items are bounded: the rate counts as
    passing only when every unresolved item failing still meets the limit.
    known_failures / unresolved / denominator come from the request text (span)."""
    kind: Literal["worst_case_rate"] = "worst_case_rate"
    ad_id: str
    scope_id: str
    known_failures: int = Field(ge=0)
    unresolved: int = Field(ge=0)
    denominator: int = Field(gt=0)
    operator: Literal["<=", "<"] = "<="
    limit_pct: float


class Leg(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    ad_id: str
    scope_id: str
    spend_usd: float = Field(gt=0)
    outcomes: int = Field(ge=0)
    secondary_numerator: Optional[int] = Field(None, ge=0)
    secondary_denominator: Optional[int] = Field(None, gt=0)


class Option(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    label: str
    legs: tuple[Leg, ...] = Field(min_length=1)


class ProjectedOptions(_Base):
    """Fixed booking options with projected counts that cannot be prorated. Each option is
    bought at most once; overlapping options are never combined; the request guardrail is
    applied to the combined projected counts, and optionally to each funded leg."""
    kind: Literal["projected_options"] = "projected_options"
    options: tuple[Option, ...] = Field(min_length=1)
    overlaps: tuple[tuple[str, str], ...] = ()
    per_leg_limit_pct: Optional[float] = None


Constraint = Annotated[
    Union[MinOutcomes, SharedCap, WholeBlock, ConditionalTest, CreativeRequirement,
          ReferenceEvidence, ValueTerms, QualityFloor, SourcePrecedence, WorstCaseRate,
          ProjectedOptions],
    Field(discriminator="kind"),
]

KINDS = ("min_outcomes", "shared_cap", "whole_block", "conditional_test", "creative_requirement",
         "reference_evidence", "value_terms", "quality_floor", "source_precedence",
         "worst_case_rate", "projected_options")

# kinds that may change money in any direction other than removing or limiting it:
# value_terms re-ranks, source_precedence changes the facts, worst_case_rate can release a
# pending pair when its worst case passes, projected_options replaces history with signed projections.
RANKING_KINDS = frozenset({"value_terms", "source_precedence", "worst_case_rate", "projected_options"})
# kinds that never touch today's allocation
NO_MONEY_KINDS = frozenset({"conditional_test", "reference_evidence"})


class ConstraintSet(BaseModel):
    """What an extractor (Phase 4: LLM; Phase 3 tests: hand-written fixtures) produces."""
    model_config = ConfigDict(extra="forbid")
    constraints: list[Constraint] = Field(default_factory=list)
