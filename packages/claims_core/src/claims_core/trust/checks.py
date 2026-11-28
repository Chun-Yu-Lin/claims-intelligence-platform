"""Deterministic sense checks. Each returns pass/flag with a human-readable reason."""

import re
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from claims_core.domain.models import CheckResult

CHECK_LOSS_IN_TERM = "rule.loss_within_policy_term"
CHECK_POLICY_MATCH = "rule.policy_number_consistent"
CHECK_DATES_IN_ORDER = "rule.dates_in_order"
CHECK_ESTIMATE_ARITHMETIC = "rule.estimate_arithmetic"
CHECK_ESTIMATE_SUPPORTED = "rule.estimate_supported"
CHECK_PHOTOS_MATCH = "rule.photos_match_fnol"

ESTIMATE_SUPPORT_RATIO = 2.3  # chosen on dev: evals/reports/phase2b-thresholds-dev.md
ARITHMETIC_TOLERANCE = 1.0
LATER_THAN_LOSS = (
    "fnol.reported_date",
    "plumber_invoice.service_date",
    "mitigation_invoice.start_date",
    "adjuster_notes.inspection_date",
)
AMOUNT_KEYS = (
    "repair_estimate.total_amount",
    "mitigation_invoice.total_amount",
    "plumber_invoice.total_amount",
)
ESTIMATE_KEYS = (
    "repair_estimate.line_items",
    "repair_estimate.subtotal",
    "repair_estimate.tax",
    "repair_estimate.total_amount",
)
PHOTO_ROOM = re.compile(r"^(photo_\d+)\.room$")


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def _result(
    claim_id: str, check_id: str, passed: bool, reason: str, fields: Sequence[str]
) -> CheckResult:
    return CheckResult(
        claim_id=claim_id, check_id=check_id, passed=passed, reason=reason, fields=tuple(fields)
    )


def _loss_within_term(claim_id: str, fields: Mapping[str, Any]) -> CheckResult:
    keys = ("fnol.date_of_loss", "declarations.term_start", "declarations.term_end")
    loss, start, end = (_date(fields.get(k)) for k in keys)
    if loss is None or start is None or end is None:
        missing = [k for k, v in zip(keys, (loss, start, end), strict=True) if v is None]
        return _result(
            claim_id, CHECK_LOSS_IN_TERM, False, f"missing or invalid: {', '.join(missing)}", keys
        )
    if start <= loss <= end:
        return _result(
            claim_id, CHECK_LOSS_IN_TERM, True, f"loss {loss} within term {start}..{end}", keys
        )
    return _result(
        claim_id, CHECK_LOSS_IN_TERM, False, f"loss {loss} outside policy term {start}..{end}", keys
    )


def _canonical_policy_number(value: Any) -> str | None:
    return re.sub(r"[\s-]", "", value).upper() if isinstance(value, str) and value else None


def _policy_number_consistent(claim_id: str, fields: Mapping[str, Any]) -> CheckResult:
    keys = ("fnol.policy_number", "declarations.policy_number")
    fnol, decl = (_canonical_policy_number(fields.get(k)) for k in keys)
    if fnol is None or decl is None:
        return _result(
            claim_id,
            CHECK_POLICY_MATCH,
            False,
            "missing policy number on FNOL or declarations",
            keys,
        )
    passed = fnol == decl
    reason = "policy numbers match" if passed else f"FNOL {fnol} != declarations {decl}"
    return _result(claim_id, CHECK_POLICY_MATCH, passed, reason, keys)


def _dates_in_order(claim_id: str, fields: Mapping[str, Any]) -> CheckResult:
    keys = ("fnol.date_of_loss", *LATER_THAN_LOSS)
    values = {k: _date(fields.get(k)) for k in keys}
    missing = [k for k, v in values.items() if v is None]
    if missing:
        return _result(
            claim_id, CHECK_DATES_IN_ORDER, False, f"missing or invalid: {', '.join(missing)}", keys
        )
    loss = values["fnol.date_of_loss"]
    early = [k for k in LATER_THAN_LOSS if values[k] < loss]
    if early:
        return _result(
            claim_id,
            CHECK_DATES_IN_ORDER,
            False,
            f"before the loss date {loss}: {', '.join(early)}",
            keys,
        )
    return _result(claim_id, CHECK_DATES_IN_ORDER, True, "all dates on or after the loss", keys)


def _estimate_arithmetic(claim_id: str, fields: Mapping[str, Any]) -> CheckResult:
    items = fields.get(ESTIMATE_KEYS[0])
    subtotal, tax, total = (_num(fields.get(k)) for k in ESTIMATE_KEYS[1:])
    amounts = (
        [_num(i.get("amount")) if isinstance(i, Mapping) else None for i in items]
        if isinstance(items, list)
        else []
    )
    if not amounts or None in amounts or None in (subtotal, tax, total):
        return _result(
            claim_id,
            CHECK_ESTIMATE_ARITHMETIC,
            False,
            "missing or invalid line items, subtotal, tax or total",
            ESTIMATE_KEYS,
        )
    line_sum = round(sum(amounts), 2)
    problems = []
    if abs(line_sum - subtotal) > ARITHMETIC_TOLERANCE:
        problems.append(f"line items sum to {line_sum:.2f} but subtotal is {subtotal:.2f}")
    if abs(subtotal + tax - total) > ARITHMETIC_TOLERANCE:
        problems.append(f"subtotal {subtotal:.2f} + tax {tax:.2f} != total {total:.2f}")
    reason = "; ".join(problems) or "line items, subtotal, tax and total add up"
    return _result(claim_id, CHECK_ESTIMATE_ARITHMETIC, not problems, reason, ESTIMATE_KEYS)


def _estimate_supported(claim_id: str, fields: Mapping[str, Any]) -> CheckResult:
    estimate, mitigation, plumber = (_num(fields.get(k)) for k in AMOUNT_KEYS)
    if estimate is None or mitigation is None or plumber is None:
        return _result(
            claim_id,
            CHECK_ESTIMATE_SUPPORTED,
            False,
            "missing estimate, mitigation or plumber total",
            AMOUNT_KEYS,
        )
    base = mitigation + plumber
    if base <= 0:
        return _result(
            claim_id,
            CHECK_ESTIMATE_SUPPORTED,
            False,
            "no mitigation or plumber amount to compare against",
            AMOUNT_KEYS,
        )
    ratio = estimate / base
    reason = (
        f"estimate {estimate:.2f} is {ratio:.1f}x mitigation + plumber {base:.2f} "
        f"(max {ESTIMATE_SUPPORT_RATIO:.1f}x)"
    )
    return _result(
        claim_id, CHECK_ESTIMATE_SUPPORTED, ratio <= ESTIMATE_SUPPORT_RATIO, reason, AMOUNT_KEYS
    )


def _clean(value: Any) -> str | None:
    return " ".join(value.split()).casefold() if isinstance(value, str) and value.strip() else None


def _photos_match_fnol(claim_id: str, fields: Mapping[str, Any]) -> CheckResult:
    photo_keys = sorted(k for k in fields if PHOTO_ROOM.match(k))
    keys = ("fnol.affected_rooms", *photo_keys)
    if not photo_keys:
        return _result(claim_id, CHECK_PHOTOS_MATCH, True, "no photos to compare", keys)
    rooms = fields.get("fnol.affected_rooms")
    known = {r for r in (_clean(x) for x in rooms) if r} if isinstance(rooms, list) else set()
    if not known:
        return _result(claim_id, CHECK_PHOTOS_MATCH, False, "missing FNOL affected rooms", keys)
    mismatched = []
    for key in photo_keys:
        room = _clean(fields.get(key))
        if room is None or not any(room == r or room in r or r in room for r in known):
            mismatched.append(f"{PHOTO_ROOM.match(key).group(1)} shows {fields.get(key)}")
    if mismatched:
        reason = f"not among FNOL rooms {sorted(known)}: {'; '.join(mismatched)}"
        return _result(claim_id, CHECK_PHOTOS_MATCH, False, reason, keys)
    return _result(claim_id, CHECK_PHOTOS_MATCH, True, "every photo room is an FNOL room", keys)


def run_rule_checks(claim_id: str, fields: Mapping[str, Any]) -> list[CheckResult]:
    return [
        _loss_within_term(claim_id, fields),
        _policy_number_consistent(claim_id, fields),
        _dates_in_order(claim_id, fields),
        _estimate_arithmetic(claim_id, fields),
        _estimate_supported(claim_id, fields),
        _photos_match_fnol(claim_id, fields),
    ]
