"""Deterministic straight-through gates (spec §1.3). The LLM proposes; this code decides."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from claims_core.domain.enums import CoveragePosition, Route
from claims_core.domain.models import AgentRecommendation, CheckResult, ExtractedField
from claims_core.trust.schemas import GATE_CRITICAL_KEYS, NULLABLE_KEYS

AMOUNT_FIELDS = (
    "mitigation_invoice.total_amount",
    "plumber_invoice.total_amount",
    "repair_estimate.total_amount",
)


AGREEMENT_TOLERANCE = 1e-6  # so min_agreement=2/3 accepts an agreement of exactly 2/3


@dataclass(frozen=True)
class GateConfig:
    min_agreement: float = 1.0  # chosen on dev: evals/reports/phase2b-thresholds-dev.md
    max_amount: float = 10_000.0
    risk_gate_enabled: bool = False


@dataclass(frozen=True)
class GateResult:
    name: str
    passed: bool
    detail: str


def claimed_amount(fields: Mapping[str, ExtractedField]) -> float | None:
    """Mitigation + plumber + repair-estimate totals; None if any is missing or not a number."""
    total = 0.0
    for key in AMOUNT_FIELDS:
        value = fields[key].value if key in fields else None
        if not isinstance(value, int | float) or isinstance(value, bool):
            return None
        total += value
    return round(total, 2)


def _weak(key: str, fields: Mapping[str, ExtractedField], config: GateConfig) -> bool:
    field = fields.get(key)
    if field is None:
        return True
    if field.value is None and key not in NULLABLE_KEYS:
        return True
    return field.agreement + AGREEMENT_TOLERANCE < config.min_agreement


def evaluate_gates(
    rec: AgentRecommendation,
    fields: Mapping[str, ExtractedField],
    checks: Sequence[CheckResult],
    config: GateConfig,
) -> list[GateResult]:
    weak = [k for k in GATE_CRITICAL_KEYS if _weak(k, fields, config)]
    flagged = [c.check_id for c in checks if not c.passed]
    amount = claimed_amount(fields)
    amount_ok = amount is not None and amount <= config.max_amount

    results = [
        GateResult(
            "critical_fields_confident",
            not weak,
            "all critical fields agreed" if not weak else f"weak: {', '.join(weak)}",
        ),
        GateResult(
            "no_check_flags",
            not flagged,
            "no flags" if not flagged else f"flagged: {', '.join(flagged)}",
        ),
        GateResult(
            "coverage_covered",
            rec.coverage_position == CoveragePosition.COVERED,
            f"coverage {rec.coverage_position}",
        ),
        GateResult("route_fast_track", rec.route == Route.FAST_TRACK, f"route {rec.route}"),
        GateResult(
            "amount_under_threshold",
            amount_ok,
            f"claimed amount {amount} vs max {config.max_amount}",
        ),
    ]
    if config.risk_gate_enabled:
        results.append(GateResult("risk_score_below_threshold", False, "no risk score available"))
    else:
        results.append(
            GateResult(
                "risk_score_below_threshold", True, "disabled until Phase 5 (no fraud model yet)"
            )
        )
    return results


def is_straight_through(results: Sequence[GateResult]) -> bool:
    return all(r.passed for r in results)
