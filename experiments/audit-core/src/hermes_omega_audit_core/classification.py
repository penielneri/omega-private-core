"""Strict evidence-to-status classification."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True)
class StatusDecision:
    status: str
    reason: str


def derive_status(evidence: Mapping[str, Any]) -> StatusDecision:
    """Derive the highest status supported by the supplied evidence."""
    if not isinstance(evidence, Mapping):
        raise ValueError("evidence must be a mapping")
    if type(evidence.get("declared")) is not bool:
        raise ValueError("declared must be a strict boolean")
    for field in (
        "implementation_artifacts",
        "executed_tests",
        "simulation_artifacts",
        "blocked_reasons",
    ):
        if not isinstance(evidence.get(field, []), list):
            raise ValueError(f"{field} must be a list")
    implementations = evidence.get("implementation_artifacts", [])
    tests = evidence.get("executed_tests", [])
    simulations = evidence.get("simulation_artifacts", [])
    blockers = evidence.get("blocked_reasons", [])
    if not all(isinstance(item, Mapping) for item in implementations):
        raise ValueError("implementation_artifacts entries must be mappings")
    if not all(isinstance(item, Mapping) for item in tests):
        raise ValueError("executed_tests entries must be mappings")
    if not all(isinstance(item, Mapping) for item in simulations):
        raise ValueError("simulation_artifacts entries must be mappings")
    if not all(isinstance(item, str) and item for item in blockers):
        raise ValueError("blocked_reasons entries must be non-empty strings")
    gates_value = evidence.get("validation_gates")
    if gates_value is not None and not isinstance(gates_value, Mapping):
        raise ValueError("validation_gates must be a mapping")

    declared = evidence["declared"]

    if not declared or blockers:
        reason = "not_declared" if not declared else "blocked_dependency"
        return StatusDecision(status="BLOCKED", reason=reason)
    if not implementations:
        if simulations:
            return StatusDecision(
                status="SIMULATED", reason="simulation_without_implementation"
            )
        return StatusDecision(status="DEFINED", reason="specification_only")
    if any(item.get("digest_verified") is not True for item in implementations):
        return StatusDecision(
            status="DEGRADED", reason="implementation_integrity_unverified"
        )
    if not tests:
        return StatusDecision(status="IMPLEMENTED", reason="implementation_not_tested")
    if any(test.get("state") != "PASS" for test in tests):
        return StatusDecision(status="DEGRADED", reason="executed_test_failed")
    if any(
        test.get("reproducible") is not True
        or test.get("artifact_digest_verified") is not True
        for test in tests
    ):
        return StatusDecision(
            status="DEGRADED", reason="test_evidence_not_reproducible_or_verified"
        )

    gates = evidence.get("validation_gates")
    required = (
        "deterministic_tests",
        "independent_holdout",
        "regression_free",
        "security_clear",
        "rollback_tested",
        "provenance_complete",
        "replicated",
    )
    if isinstance(gates, Mapping) and all(gates.get(name) is True for name in required):
        return StatusDecision(status="VALIDATED", reason="all_validation_gates_passed")
    return StatusDecision(
        status="TESTED",
        reason="executed_reproducible_test_passed;validation_gates_incomplete",
    )
