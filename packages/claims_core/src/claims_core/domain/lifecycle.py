"""Claim lifecycle rules (spec §3.2). Plain functions with no database, file or network access."""

from claims_core.domain.enums import ClaimStatus as S

RETRYABLE_FROM: frozenset[S] = frozenset({S.RECEIVED, S.EXTRACTED, S.CHECKED})

ALLOWED_TRANSITIONS: dict[S, frozenset[S]] = {
    S.RECEIVED: frozenset({S.EXTRACTED, S.FAILED}),
    S.EXTRACTED: frozenset({S.CHECKED, S.FAILED}),
    S.CHECKED: frozenset({S.AGENT_REVIEWED, S.IN_REVIEW, S.FAILED}),
    S.AGENT_REVIEWED: frozenset({S.STRAIGHT_THROUGH, S.IN_REVIEW}),
    S.STRAIGHT_THROUGH: frozenset({S.QA_SAMPLED, S.CLOSED_TRIAGE}),
    S.QA_SAMPLED: frozenset({S.CLOSED_TRIAGE}),
    S.IN_REVIEW: frozenset({S.DECIDED, S.NEEDS_INFO}),
    S.NEEDS_INFO: frozenset({S.RECEIVED}),
    S.DECIDED: frozenset({S.CLOSED_TRIAGE}),
    S.FAILED: RETRYABLE_FROM,
    S.CLOSED_TRIAGE: frozenset(),
}


class IllegalTransition(ValueError):
    """Raised when a status change is not allowed by the lifecycle."""


def is_terminal(status: S) -> bool:
    return not ALLOWED_TRANSITIONS[status]


def assert_transition(current: S, target: S, *, failed_from: S | None = None) -> None:
    if target not in ALLOWED_TRANSITIONS[current]:
        raise IllegalTransition(f"illegal transition {current} -> {target}")
    if current == S.FAILED:
        if failed_from is None:
            raise IllegalTransition(
                f"illegal transition {current} -> {target}: failed_from is required"
            )
        if target != failed_from:
            raise IllegalTransition(
                f"illegal transition {current} -> {target}: must return to {failed_from}"
            )
