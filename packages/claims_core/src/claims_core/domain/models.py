from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from claims_core.domain.enums import (
    ActorKind,
    ClaimStatus,
    CoveragePosition,
    DocType,
    ReviewAction,
    Route,
)

# Who did something, as "<kind>:<id>": "system:trust-worker", "agent:core", "human:reviewer-1".
# Stored as a plain string (easy to log and put in a TEXT column); the allowed kinds come
# from ActorKind, so the enum is the single source of truth.
_ACTOR_KINDS = "|".join(kind.value for kind in ActorKind)
Actor = Annotated[str, StringConstraints(pattern=rf"^({_ACTOR_KINDS}):[A-Za-z0-9_.@-]+$")]


def actor_kind(actor: str) -> ActorKind:
    """Return the kind of a validated Actor string, e.g. ActorKind.HUMAN."""
    return ActorKind(actor.split(":", 1)[0])


class DomainModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Policy(DomainModel):
    policy_number: str
    insured_name: str
    property_address: str
    term_start: date
    term_end: date
    form: str = "HO-3"
    coverage_a_limit: Decimal = Field(gt=0)
    deductible: Decimal = Field(ge=0)
    endorsements: tuple[str, ...] = ()
    water_backup_sublimit: Decimal | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _term_order(self) -> Self:
        if self.term_end <= self.term_start:
            raise ValueError("term_end must be after term_start")
        return self


class Claim(DomainModel):
    claim_id: str
    policy_number: str
    reported_date: date
    cat_event_code: str | None = None
    status: ClaimStatus
    attempts: int = Field(default=0, ge=0)


class Document(DomainModel):
    document_id: UUID = Field(default_factory=uuid4)
    claim_id: str
    doc_type: DocType
    uri: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    page_count: int = Field(ge=1)


class ExtractionRun(DomainModel):
    run_id: UUID = Field(default_factory=uuid4)
    document_id: UUID
    model: str
    prompt_version: str
    run_index: int = Field(ge=1)
    output: dict[str, Any] | None
    error: str | None = None
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cost_usd: Decimal = Field(default=Decimal("0"), ge=0)
    latency_ms: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _output_xor_error(self) -> Self:
        if (self.output is None) == (self.error is None):
            raise ValueError("exactly one of output or error must be set")
        return self


class ExtractedField(DomainModel):
    claim_id: str
    # "<doc_key>.<field>"; doc_key is the doc type, or photo_<n> for photos
    field_name: str = Field(pattern=r"^[a-z_]+[0-9]*\.[a-z_]+$")
    value: Any
    agreement: float = Field(ge=0.0, le=1.0)
    run_ids: tuple[UUID, ...] = ()
    version: int = Field(default=1, ge=1)
    created_by: Actor


class CheckResult(DomainModel):
    claim_id: str
    check_id: str
    passed: bool
    reason: str
    fields: tuple[str, ...] = ()


class AgentRecommendation(DomainModel):
    recommendation_id: UUID = Field(default_factory=uuid4)
    claim_id: str
    route: Route
    coverage_position: CoveragePosition
    cited_clauses: tuple[str, ...]
    rationale: str = Field(min_length=1)
    model: str
    prompt_version: str

    @model_validator(mode="after")
    def _must_cite(self) -> Self:
        if self.coverage_position != CoveragePosition.NEEDS_INFO and not self.cited_clauses:
            raise ValueError("a coverage position must cite at least one clause")
        return self


class ReviewDecision(DomainModel):
    decision_id: UUID = Field(default_factory=uuid4)
    claim_id: str
    reviewer: Actor
    action: ReviewAction
    final_route: Route
    final_coverage: CoveragePosition
    reason: str = Field(min_length=3)


class ClaimStatusEvent(DomainModel):
    claim_id: str
    from_status: ClaimStatus | None
    to_status: ClaimStatus
    actor: Actor
    reason: str = ""
    created_at: datetime
