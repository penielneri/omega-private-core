from __future__ import annotations

import json
import unittest
from pathlib import Path

from hermes_omega_audit_core.classification import derive_status


class EvidenceStatusTests(unittest.TestCase):
    def test_passed_reproducible_test_is_tested_but_not_validated(self) -> None:
        evidence = {
            "declared": True,
            "implementation_artifacts": [
                {"path": "module.py", "digest_verified": True}
            ],
            "executed_tests": [
                {
                    "state": "PASS",
                    "reproducible": True,
                    "artifact_digest_verified": True,
                }
            ],
            "simulation_artifacts": [],
            "blocked_reasons": [],
        }

        result = derive_status(evidence)

        self.assertEqual(result.status, "TESTED")
        self.assertIn("validation_gates_incomplete", result.reason)

    def test_frozen_public_cases_match_private_oracle(self) -> None:
        root = Path(__file__).resolve().parents[1]
        public = json.loads(
            (root / "benchmarks/holdout/public_cases.json").read_text()
        )
        predictions = {
            case["id"]: derive_status(case).status for case in public["cases"]
        }
        oracle = json.loads(
            (root / "benchmarks/holdout/private_oracle.json").read_text()
        )

        self.assertEqual(predictions, oracle["expectations"])

    def test_malformed_nested_evidence_fails_with_validation_error(self) -> None:
        malformed_cases = [
            {
                "declared": True,
                "implementation_artifacts": [None],
                "executed_tests": [],
                "simulation_artifacts": [],
                "blocked_reasons": [],
            },
            {
                "declared": True,
                "implementation_artifacts": [
                    {"path": "module.py", "digest_verified": True}
                ],
                "executed_tests": ["PASS"],
                "simulation_artifacts": [],
                "blocked_reasons": [],
            },
        ]
        for evidence in malformed_cases:
            with self.subTest(evidence=evidence):
                with self.assertRaises(ValueError):
                    derive_status(evidence)


if __name__ == "__main__":
    unittest.main()
