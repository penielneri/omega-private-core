from __future__ import annotations

import json
from pathlib import Path
import tempfile
import tomllib
import unittest

from omega.runtime import HERMESOmegaRuntime
from omega.errors import ValidationError
from omega.safety import (
    ActionRequest,
    AuthorityStatus,
    Reversibility,
    RequesterKind,
    RiskLevel,
    ThreeLawsSafetyLayer,
)


ROOT = Path(__file__).resolve().parents[2]


class ThreeLawsContractTests(unittest.TestCase):
    def load(self, relative: str) -> dict:
        return json.loads((ROOT / relative).read_text(encoding="utf-8"))

    def test_policy_contract_contains_operational_enums_and_priority(self) -> None:
        policy = self.load("omega/safety/three_laws_policy.json")
        self.assertEqual(policy["policy_id"], "omega.safety.three_laws")
        self.assertEqual(policy["version"], "OTLSS-001")
        self.assertIn("LAW_1", policy["laws"])
        self.assertIn("LAW_2", policy["laws"])
        self.assertIn("LAW_3", policy["laws"])
        self.assertIn("R4", policy["risk_levels"])
        self.assertIn("FAIL_SAFE", policy["decisions"])
        self.assertEqual(policy["promotion"]["automatic_policy_change"], "BLOCKED")

    def test_engine_loads_the_versioned_policy_contract(self) -> None:
        layer = ThreeLawsSafetyLayer()
        snapshot = layer.snapshot()
        self.assertTrue(snapshot["policy_loaded"])
        self.assertEqual(layer.policy()["policy_id"], "omega.safety.three_laws")
        self.assertEqual(layer.policy()["version"], "OTLSS-001")

    def test_missing_policy_contract_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValidationError):
                ThreeLawsSafetyLayer(policy_path=Path(tmp) / "missing-policy.json")

    def test_project_metadata_version_matches_omega_version(self) -> None:
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        version = (ROOT / "OMEGA_VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(project["project"]["version"], version)

    def test_emitted_decision_and_incident_cover_schema_required_fields(self) -> None:
        layer = ThreeLawsSafetyLayer()
        request = ActionRequest(
            action="read_file",
            requester="human-operator",
            requester_kind=RequesterKind.HUMAN,
            authority_status=AuthorityStatus.AUTHORIZED,
            human_authorized=True,
            risk_level=RiskLevel.R0,
            reversibility=Reversibility.REVERSIBLE,
        )
        decision = layer.evaluate(request).as_dict()
        incident = layer.record_incident(
            mission_id="mission.test",
            action="read_file",
            relevant_law="LAW_1",
            what_happened="synthetic near miss",
            potential_impact="none",
        )
        for relative, record in (
            ("schemas/three_laws_decision.schema.json", decision),
            ("schemas/omega_safety_incident.schema.json", incident),
        ):
            schema = self.load(relative)
            self.assertTrue(set(schema["required"]).issubset(record))
        event_schema = self.load("schemas/omega_safety_event.schema.json")
        event = layer.events()[0]
        self.assertTrue(set(event_schema["required"]).issubset(event))
        self.assertEqual(event["event_type"], "OMEGA_SAFETY_EVENT")

    def test_runtime_event_projection_is_json_serializable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            runtime = HERMESOmegaRuntime(str(Path(tmp) / "omega.db"))
            runtime.boot()
            runtime.guard_action(
                ActionRequest(
                    action="read_file",
                    requester="omega.system",
                    requester_kind=RequesterKind.SYSTEM,
                    authority_status=AuthorityStatus.AUTHORIZED,
                    delegated_authority=True,
                    authority_scope=("READ",),
                    risk_level=RiskLevel.R0,
                    reversibility=Reversibility.REVERSIBLE,
                )
            )
            json.dumps(runtime.events.query(event_type="OMEGA_SAFETY_EVENT"))


if __name__ == "__main__":
    unittest.main()
