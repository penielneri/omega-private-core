from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hermes_omega_audit_core.registries import CapabilityRegistry, ModuleRecord
from hermes_omega_audit_core.rollback import RollbackManager
from hermes_omega_audit_core.store import AuditStore


class RollbackManagerTests(unittest.TestCase):
    def test_restore_reinstates_exact_capability_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with AuditStore(Path(tmp) / "audit.sqlite3") as store:
                registry = CapabilityRegistry(store)
                registry.upsert(
                    ModuleRecord(
                        module_id="HERMES_001",
                        name="Kernel",
                        version="v1",
                        status="TESTED",
                        integration_scope="LOCAL",
                        reason="baseline",
                        run_id="run-001",
                        row_digest="a" * 64,
                    )
                )
                rollback = RollbackManager(store)
                snapshot = rollback.snapshot(run_id="run-001")
                registry.upsert(
                    ModuleRecord(
                        module_id="HERMES_001",
                        name="Kernel",
                        version="v2",
                        status="DEGRADED",
                        integration_scope="LOCAL",
                        reason="regression",
                        run_id="run-002",
                        row_digest="b" * 64,
                    )
                )

                result = rollback.restore(snapshot.snapshot_id, expected_run_id="run-001")

                restored = registry.get("HERMES_001")
                self.assertTrue(result.restored)
                self.assertEqual(restored.version, "v1")
                self.assertEqual(restored.status, "TESTED")
                self.assertEqual(result.restored_digest, snapshot.payload_digest)

    def test_restore_rejects_snapshot_id_not_bound_to_payload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with AuditStore(Path(tmp) / "audit.sqlite3") as store:
                registry = CapabilityRegistry(store)
                registry.upsert(
                    ModuleRecord(
                        module_id="HERMES_001",
                        name="Kernel",
                        version="v1",
                        status="TESTED",
                        integration_scope="LOCAL",
                        reason="baseline",
                        run_id="run-001",
                        row_digest="a" * 64,
                    )
                )
                rollback = RollbackManager(store)
                original = rollback.snapshot(run_id="run-001")
                row = store.connection.execute(
                    "SELECT payload_json, payload_digest FROM registry_snapshots WHERE snapshot_id = ?",
                    (original.snapshot_id,),
                ).fetchone()
                forged_id = "f" * 64
                with store.connection:
                    store.connection.execute(
                        "INSERT INTO registry_snapshots (snapshot_id, run_id, payload_json, payload_digest) VALUES (?, ?, ?, ?)",
                        (forged_id, "run-001", row["payload_json"], row["payload_digest"]),
                    )

                with self.assertRaises(ValueError):
                    rollback.restore(forged_id, expected_run_id="run-001")


if __name__ == "__main__":
    unittest.main()
