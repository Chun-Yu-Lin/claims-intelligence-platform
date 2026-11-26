import pytest

from claims_core.domain.enums import ClaimStatus as S
from claims_core.domain.lifecycle import (
    ALLOWED_TRANSITIONS,
    IllegalTransition,
    assert_transition,
    is_terminal,
)

HAPPY_PATHS = [
    [S.RECEIVED, S.EXTRACTED, S.CHECKED, S.AGENT_REVIEWED, S.STRAIGHT_THROUGH, S.CLOSED_TRIAGE],
    [
        S.RECEIVED,
        S.EXTRACTED,
        S.CHECKED,
        S.AGENT_REVIEWED,
        S.STRAIGHT_THROUGH,
        S.QA_SAMPLED,
        S.CLOSED_TRIAGE,
    ],
    [S.RECEIVED, S.EXTRACTED, S.CHECKED, S.AGENT_REVIEWED, S.IN_REVIEW, S.DECIDED, S.CLOSED_TRIAGE],
    [S.CHECKED, S.IN_REVIEW],  # agent tool failure escalates without a recommendation
    [S.IN_REVIEW, S.NEEDS_INFO, S.RECEIVED],
]


@pytest.mark.parametrize("path", HAPPY_PATHS)
def test_happy_paths_are_allowed(path):
    for current, target in zip(path, path[1:], strict=False):
        assert_transition(current, target)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (S.RECEIVED, S.CHECKED),  # cannot skip extraction
        (S.CHECKED, S.STRAIGHT_THROUGH),  # straight-through only after agent review
        (S.IN_REVIEW, S.CLOSED_TRIAGE),  # a human decision is required first
        (S.CLOSED_TRIAGE, S.RECEIVED),  # terminal
        (S.IN_REVIEW, S.FAILED),  # human-waiting states do not fail
    ],
)
def test_illegal_transitions_raise(current, target):
    with pytest.raises(IllegalTransition, match=f"{current} -> {target}"):
        assert_transition(current, target)


@pytest.mark.parametrize("stage", [S.RECEIVED, S.EXTRACTED, S.CHECKED])
def test_automated_stages_can_fail_and_retry_to_the_same_stage(stage):
    assert_transition(stage, S.FAILED)
    assert_transition(S.FAILED, stage, failed_from=stage)


def test_failed_cannot_retry_to_a_different_stage():
    with pytest.raises(IllegalTransition, match="must return to EXTRACTED"):
        assert_transition(S.FAILED, S.RECEIVED, failed_from=S.EXTRACTED)


def test_failed_requires_failed_from():
    with pytest.raises(IllegalTransition, match="failed_from is required"):
        assert_transition(S.FAILED, S.RECEIVED)


def test_every_status_has_an_entry_and_only_closed_is_terminal():
    assert set(ALLOWED_TRANSITIONS) == set(S)
    assert [s for s in S if is_terminal(s)] == [S.CLOSED_TRIAGE]
