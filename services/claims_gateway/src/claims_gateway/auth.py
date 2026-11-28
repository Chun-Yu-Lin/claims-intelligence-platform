from enum import StrEnum


class Role(StrEnum):
    CORE_AGENT = "core_agent"
    COVERAGE_SPECIALIST = "coverage_specialist"
    REVIEWER = "reviewer"
    AUDITOR = "auditor"
    ADMIN = "admin"


R = Role
PERMISSIONS: dict[str, frozenset[Role]] = {
    "get_claim": frozenset({R.CORE_AGENT, R.COVERAGE_SPECIALIST, R.REVIEWER, R.AUDITOR, R.ADMIN}),
    "get_policy_clauses": frozenset({R.CORE_AGENT, R.COVERAGE_SPECIALIST, R.REVIEWER, R.ADMIN}),
    "search_policy": frozenset({R.CORE_AGENT, R.COVERAGE_SPECIALIST, R.ADMIN}),
    "record_recommendation": frozenset({R.CORE_AGENT}),
    "lease_agent_work": frozenset({R.CORE_AGENT}),
    "escalate": frozenset({R.CORE_AGENT}),
    "review_queue": frozenset({R.REVIEWER, R.AUDITOR, R.ADMIN}),
    "record_decision": frozenset({R.REVIEWER}),
}


class AuthError(Exception):
    """Missing or unknown credentials (HTTP 401)."""


class Forbidden(AuthError):
    """Known caller, action not permitted for its role (HTTP 403)."""


def parse_tokens(spec: str) -> dict[str, Role]:
    tokens: dict[str, Role] = {}
    for item in filter(None, (part.strip() for part in spec.split(","))):
        role, _, token = item.partition(":")
        tokens[token.strip()] = Role(role.strip())
    return tokens


def authorize(tokens: dict[str, Role], bearer: str | None, action: str) -> Role:
    if not bearer or bearer not in tokens:
        raise AuthError("missing or invalid bearer token")
    role = tokens[bearer]
    if role not in PERMISSIONS[action]:
        raise Forbidden(f"role {role} may not {action}")
    return role
