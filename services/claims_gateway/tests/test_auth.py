import pytest

from claims_gateway.auth import AuthError, Forbidden, Role, authorize, parse_tokens

TOKENS = parse_tokens("core_agent:agent-tok, reviewer:rev-tok")


def test_parse_tokens():
    assert TOKENS == {"agent-tok": Role.CORE_AGENT, "rev-tok": Role.REVIEWER}


def test_authorize_by_action():
    assert authorize(TOKENS, "agent-tok", "record_recommendation") == Role.CORE_AGENT
    assert authorize(TOKENS, "rev-tok", "record_decision") == Role.REVIEWER
    with pytest.raises(Forbidden):
        authorize(TOKENS, "rev-tok", "record_recommendation")  # least privilege
    with pytest.raises(Forbidden):
        authorize(TOKENS, "agent-tok", "record_decision")
    with pytest.raises(AuthError):
        authorize(TOKENS, None, "get_claim")
    with pytest.raises(AuthError):
        authorize(TOKENS, "wrong", "get_claim")
