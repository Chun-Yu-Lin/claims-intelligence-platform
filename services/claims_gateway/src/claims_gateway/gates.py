"""Deterministic straight-through gates (spec §1.3). The LLM proposes; this code decides."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from claims_core.domain.enums import CoveragePosition, Route
from claims_core.domain.models import AgentRecommendation, CheckResult, ExtractedField
from claims_core.trust.schemas import ALL_CRITICAL_KEYS

AMOUNT_FIELD = "plumber_invoice.total_amount"


@dataclass(frozen=True)
class GateConfig:
    min_agreement: float = 1.0
    max_amount: float = 10_000.0
    risk_gate_enabled: bool = False


@dataclass(frozen=True)
class GateResult:
    name: str
    passed: bool
    detail: str


def evaluate_gates(
    rec: AgentRecommendation,
    fields: Mapping[str, ExtractedField],
    checks: Sequence[CheckResult],
    config: GateConfig,
) -> list[GateResult]:
    weak = [
        k
        for k in ALL_CRITICAL_KEYS
        if k not in fields or fields[k].value is None or fields[k].agreement < config.min_agreement
    ]
    flagged = [c.check_id for c in checks if not c.passed]
    amount = fields[AMOUNT_FIELD].value if AMOUNT_FIELD in fields else None
    amount_ok = isinstance(amount, int | float) and amount <= config.max_amount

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
            "amount_under_threshold", amount_ok, f"amount {amount} vs max {config.max_amount}"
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
