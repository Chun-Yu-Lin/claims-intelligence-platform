from datetime import date
from typing import Any

from pydantic import BaseModel, Field

from claims_core.domain.enums import ClaimStatus, CoveragePosition, ReviewAction, Route
from claims_core.domain.models import Policy


class FieldView(BaseModel):
    field_name: str
    value: Any
    agreement: float
    version: int


class CheckView(BaseModel):
    check_id: str
    passed: bool
    reason: str


class GateView(BaseModel):
    name: str
    passed: bool
    detail: str


class RecommendationView(BaseModel):
    route: Route
    coverage_position: CoveragePosition
    cited_clauses: list[str]
    rationale: str
    model: str
    prompt_version: str
    gate_results: list[GateView]


class DecisionView(BaseModel):
    reviewer: str
    action: ReviewAction
    final_route: Route
    final_coverage: CoveragePosition
    reason: str


class ClaimView(BaseModel):
    claim_id: str
    policy_number: str
    reported_date: date
    cat_event_code: str | None
    status: ClaimStatus
    policy: Policy | None
    fields: list[FieldView]
    checks: list[CheckView]
    recommendation: RecommendationView | None
    decision: DecisionView | None


class QueueItem(BaseModel):
    claim_id: str
    status: ClaimStatus
    reported_date: date
    route: Route | None
    coverage_position: CoveragePosition | None


class RecommendationInput(BaseModel):
    route: Route
    coverage_position: CoveragePosition
    cited_clauses: list[str]
    rationale: str = Field(min_length=1)


class RecommendationOutcome(BaseModel):
    claim_id: str
    status: ClaimStatus
    straight_through: bool
    gate_results: list[GateView]


class DecisionInput(BaseModel):
    action: ReviewAction
    final_route: Route
    final_coverage: CoveragePosition
    reason: str = Field(min_length=3)


class EscalateInput(BaseModel):
    reason: str = Field(min_length=1)


class StatusOut(BaseModel):
    claim_id: str
    status: ClaimStatus


class LeaseOut(BaseModel):
    claim_id: str | None
