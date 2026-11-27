"""Deterministic sense checks. Each returns pass/flag with a human-readable reason."""

import re
from collections.abc import Mapping
from datetime import date
from typing import Any

from claims_core.domain.models import CheckResult

CHECK_LOSS_IN_TERM = "rule.loss_within_policy_term"
CHECK_POLICY_MATCH = "rule.policy_number_consistent"


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _loss_within_term(claim_id: str, fields: Mapping[str, Any]) -> CheckResult:
    keys = ("fnol.date_of_loss", "declarations.term_start", "declarations.term_end")
    loss, start, end = (_date(fields.get(k)) for k in keys)
    if loss is None or start is None or end is None:
        missing = [k for k, v in zip(keys, (loss, start, end), strict=True) if v is None]
        return CheckResult(
            claim_id=claim_id,
            check_id=CHECK_LOSS_IN_TERM,
            passed=False,
            reason=f"missing or invalid: {', '.join(missing)}",
            fields=keys,
        )
    if start <= loss <= end:
        return CheckResult(
            claim_id=claim_id,
            check_id=CHECK_LOSS_IN_TERM,
            passed=True,
            reason=f"loss {loss} within term {start}..{end}",
            fields=keys,
        )
    return CheckResult(
        claim_id=claim_id,
        check_id=CHECK_LOSS_IN_TERM,
        passed=False,
        reason=f"loss {loss} outside policy term {start}..{end}",
        fields=keys,
    )


def _canonical_policy_number(value: Any) -> str | None:
    return re.sub(r"[\s-]", "", value).upper() if isinstance(value, str) and value else None


def _policy_number_consistent(claim_id: str, fields: Mapping[str, Any]) -> CheckResult:
    keys = ("fnol.policy_number", "declarations.policy_number")
    fnol, decl = (_canonical_policy_number(fields.get(k)) for k in keys)
    if fnol is None or decl is None:
        return CheckResult(
            claim_id=claim_id,
            check_id=CHECK_POLICY_MATCH,
            passed=False,
            reason="missing policy number on FNOL or declarations",
            fields=keys,
        )
    passed = fnol == decl
    reason = "policy numbers match" if passed else f"FNOL {fnol} != declarations {decl}"
    return CheckResult(
        claim_id=claim_id, check_id=CHECK_POLICY_MATCH, passed=passed, reason=reason, fields=keys
    )


def run_rule_checks(claim_id: str, fields: Mapping[str, Any]) -> list[CheckResult]:
    return [_loss_within_term(claim_id, fields), _policy_number_consistent(claim_id, fields)]
