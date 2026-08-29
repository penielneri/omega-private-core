"""Fail-closed, non-compensating promotion gate."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True)
class PromotionDecision:
    decision: str
    failed_gates: tuple[str, ...]
    gates: dict[str, bool]


class PromotionGate:
    REQUIRED = (
        "deterministic_tests",
        "independent_holdout",
        "regression_free",
        "security_clear",
        "rollback_tested",
        "provenance_complete",
    )

    def evaluate(
        self,
        metrics: Mapping[str, Any],
        *,
        major_change: bool,
        operator_approved: bool,
    ) -> PromotionDecision:
        boundary_malformed = tuple(
            name
            for name, value in (
                ("major_change", major_change),
                ("operator_approved", operator_approved),
            )
            if type(value) is not bool
        )
        if boundary_malformed:
            return PromotionDecision(
                decision="INVALID", failed_gates=boundary_malformed, gates={}
            )
        required = self.REQUIRED + (("replicated",) if major_change else ())
        malformed = tuple(
            name for name in required if type(metrics.get(name)) is not bool
        )
        if malformed:
            return PromotionDecision(
                decision="INVALID", failed_gates=malformed, gates={}
            )
        gates = {name: metrics[name] for name in required}
        failed = tuple(name for name, passed in gates.items() if not passed)
        if failed:
            return PromotionDecision(
                decision="HOLD", failed_gates=failed, gates=gates
            )
        decision = "PROMOTED" if operator_approved else "ELIGIBLE_FOR_REVIEW"
        return PromotionDecision(decision=decision, failed_gates=(), gates=gates)
