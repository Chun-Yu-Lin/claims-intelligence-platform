from enum import StrEnum


class ActorKind(StrEnum):
    """Who can act on a claim. Prefix of every Actor string."""

    SYSTEM = "system"
    AGENT = "agent"
    HUMAN = "human"


class ClaimStatus(StrEnum):
    RECEIVED = "RECEIVED"
    EXTRACTED = "EXTRACTED"
    CHECKED = "CHECKED"
    AGENT_REVIEWED = "AGENT_REVIEWED"
    STRAIGHT_THROUGH = "STRAIGHT_THROUGH"
    QA_SAMPLED = "QA_SAMPLED"
    IN_REVIEW = "IN_REVIEW"
    NEEDS_INFO = "NEEDS_INFO"
    DECIDED = "DECIDED"
    CLOSED_TRIAGE = "CLOSED_TRIAGE"
    FAILED = "FAILED"


class DocType(StrEnum):
    FNOL = "fnol"
    DECLARATIONS = "declarations"
    PLUMBER_INVOICE = "plumber_invoice"
    MITIGATION_INVOICE = "mitigation_invoice"
    REPAIR_ESTIMATE = "repair_estimate"
    ADJUSTER_NOTES = "adjuster_notes"
    PHOTO = "photo"


class Route(StrEnum):
    FAST_TRACK = "FAST_TRACK"
    DESK = "DESK"
    FIELD = "FIELD"
    SIU = "SIU"


class CoveragePosition(StrEnum):
    COVERED = "COVERED"
    PARTIAL = "PARTIAL"
    NOT_COVERED = "NOT_COVERED"
    NEEDS_INFO = "NEEDS_INFO"


class ReviewAction(StrEnum):
    APPROVE = "APPROVE"
    OVERRIDE = "OVERRIDE"
