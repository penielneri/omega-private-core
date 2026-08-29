from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path

from hermes_omega_audit_core.classification import derive_status
from hermes_omega_audit_core.events import Event, EventJournal
from hermes_omega_audit_core.manifest import build_manifest, verify_manifest
from hermes_omega_audit_core.promotion import PromotionGate
from hermes_omega_audit_core.registries import CapabilityRegistry, ModuleRecord
from hermes_omega_audit_core.rollback import RollbackManager
from hermes_omega_audit_core.store import AuditStore
from hermes_omega_audit_core.workspace import WorkspaceStore


class AdversarialInvariantTests(unittest.TestCase):
    def test_classifier_never_validates_with_any_missing_gate(self) -> None:
        required = (
            "deterministic_tests",
            "independent_holdout",
            "regression_free",
            "security_clear",
            "rollback_tested",
            "provenance_complete",
            "replicated",
        )
        base = {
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
        for missing in required:
            gates = {name: True for name in required if name != missing}
            decision = derive_status({**base, "validation_gates": gates})
            self.assertNotEqual(decision.status, "VALIDATED", missing)

    def test_promotion_rejects_truthy_strings_instead_of_coercing(self) -> None:
        decision = PromotionGate().evaluate(
            {
                "deterministic_tests": "true",
                "independent_holdout": True,
                "regression_free": True,
                "security_clear": True,
                "rollback_tested": True,
                "provenance_complete": True,
            },
            major_change=False,
            operator_approved=True,
        )
        self.assertEqual(decision.decision, "INVALID")
        self.assertEqual(decision.failed_gates, ("deterministic_tests",))

    def test_manifest_rejects_path_traversal_and_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "safe.txt").write_text("safe\n")
            traversal = verify_manifest(root, {"../escape": "a" * 64})
            self.assertIn("../escape", traversal.invalid)
            (root / "link").symlink_to(root / "safe.txt")
            with self.assertRaises(ValueError):
                build_manifest(root)

    def test_workspace_rejects_path_escape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                WorkspaceStore(tmp).write_json("../escape.json", {"bad": True})

    def test_rollback_rejects_foreign_run_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with AuditStore(Path(tmp) / "audit.sqlite3") as store:
                CapabilityRegistry(store).upsert(
                    ModuleRecord(
                        module_id="HERMES_001",
                        name="Kernel",
                        version="v1",
                        status="TESTED",
                        integration_scope="LOCAL",
                        reason="test",
                        run_id="run-a",
                        row_digest="a" * 64,
                    )
                )
                rollback = RollbackManager(store)
                snapshot = rollback.snapshot(run_id="run-a")
                with self.assertRaises(PermissionError):
                    rollback.restore(snapshot.snapshot_id, expected_run_id="run-b")

    def test_out_of_order_parent_reference_is_preserved_in_sequence_replay(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with AuditStore(Path(tmp) / "audit.sqlite3") as store:
                journal = EventJournal(store)
                child = Event(
                    event_id="child",
                    event_type="TOOL_RESULT",
                    run_id="run",
                    trace_id="trace",
                    parent_event_id="parent",
                    source="test",
                    timestamp="2026-08-22T00:00:01Z",
                    payload={},
                )
                parent = Event(
                    event_id="parent",
                    event_type="TOOL_CALLED",
                    run_id="run",
                    trace_id="trace",
                    source="test",
                    timestamp="2026-08-22T00:00:00Z",
                    payload={},
                )
                journal.append(child)
                journal.append(parent)
                replay = journal.replay()
                self.assertEqual([event.event_id for event in replay], ["child", "parent"])
                self.assertEqual(replay[0].parent_event_id, "parent")

    def test_narrative_validation_claim_without_code_is_only_simulated(self) -> None:
        decision = derive_status(
            {
                "declared": True,
                "implementation_artifacts": [],
                "executed_tests": [],
                "simulation_artifacts": [
                    {"path": "report-claims-validated.md", "digest_verified": True}
                ],
                "blocked_reasons": [],
                "validation_gates": {
                    "deterministic_tests": True,
                    "independent_holdout": True,
                    "regression_free": True,
                    "security_clear": True,
                    "rollback_tested": True,
                    "provenance_complete": True,
                    "replicated": True,
                },
            }
        )
        self.assertEqual(decision.status, "SIMULATED")

    def test_duplicate_event_property_has_one_durable_row(self) -> None:
        random.seed(20260822)
        with tempfile.TemporaryDirectory() as tmp:
            with AuditStore(Path(tmp) / "audit.sqlite3") as store:
                journal = EventJournal(store)
                event_ids = [f"evt-{random.randrange(7)}" for _ in range(100)]
                accepted = 0
                for index, event_id in enumerate(event_ids):
                    accepted += journal.append(
                        Event(
                            event_id=event_id,
                            event_type="TOOL_CALLED",
                            run_id="run",
                            trace_id="trace",
                            source="property-test",
                            timestamp="2026-08-22T00:00:00Z",
                            operation_id=event_id,
                            payload={"attempt": index},
                        )
                    )
                self.assertEqual(accepted, len(set(event_ids)))
                self.assertEqual(len(journal.replay()), len(set(event_ids)))

    def test_operation_id_is_unique_across_distinct_event_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with AuditStore(Path(tmp) / "audit.sqlite3") as store:
                journal = EventJournal(store)
                first = Event(
                    event_id="evt-a",
                    event_type="TOOL_CALLED",
                    run_id="run",
                    trace_id="trace",
                    source="test",
                    timestamp="2026-08-22T00:00:00Z",
                    operation_id="op-001",
                    payload={},
                )
                second = Event(
                    event_id="evt-b",
                    event_type="TOOL_CALLED",
                    run_id="run",
                    trace_id="trace",
                    source="test",
                    timestamp="2026-08-22T00:00:01Z",
                    operation_id="op-001",
                    payload={},
                )

                self.assertTrue(journal.append(first))
                self.assertFalse(journal.append(second))
                self.assertEqual(len(journal.replay()), 1)


if __name__ == "__main__":
    unittest.main()
