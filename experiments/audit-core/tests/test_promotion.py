from __future__ import annotations

import unittest

from hermes_omega_audit_core.promotion import PromotionGate


class PromotionGateTests(unittest.TestCase):
    def test_missing_independent_holdout_blocks_promotion_non_compensatorily(self) -> None:
        result = PromotionGate().evaluate(
            {
                "deterministic_tests": True,
                "independent_holdout": False,
                "regression_free": True,
                "security_clear": True,
                "rollback_tested": True,
                "provenance_complete": True,
                "replicated": True,
            },
            major_change=True,
            operator_approved=True,
        )

        self.assertEqual(result.decision, "HOLD")
        self.assertEqual(result.failed_gates, ("independent_holdout",))

    def test_operator_approval_must_be_a_strict_boolean(self) -> None:
        result = PromotionGate().evaluate(
            {
                "deterministic_tests": True,
                "independent_holdout": True,
                "regression_free": True,
                "security_clear": True,
                "rollback_tested": True,
                "provenance_complete": True,
            },
            major_change=False,
            operator_approved="yes",  # type: ignore[arg-type]
        )

        self.assertEqual(result.decision, "INVALID")
        self.assertEqual(result.failed_gates, ("operator_approved",))


if __name__ == "__main__":
    unittest.main()
