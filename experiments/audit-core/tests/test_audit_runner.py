from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hermes_omega_audit_core.audit import AuditRunner, artifact_sha256
from hermes_omega_audit_core.registries import CapabilityRegistry, EvidenceRegistry
from hermes_omega_audit_core.store import AuditStore


class AuditRunnerTests(unittest.TestCase):
    def test_inventory_binds_module_status_to_recomputed_artifact_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            implementation = root / "module.py"
            implementation.write_text("VALUE = 1\n")
            evidence = root / "test-result.json"
            evidence.write_text('{"state":"PASS"}\n')
            catalog = {
                "modules": [
                    {
                        "module_id": "HERMES_001",
                        "name": "Cognitive Kernel",
                        "version": "HCK-TEST",
                        "implementation_files": [str(implementation)],
                        "test_evidence": [str(evidence)],
                        "integration": "LOCAL_OVERLAY_NOT_LOADED",
                    }
                ]
            }
            receipts = {
                "HERMES_001": [
                    {
                        "state": "PASS",
                        "reproducible": True,
                        "artifact_digest_verified": True,
                    }
                ]
            }

            with AuditStore(root / "audit.sqlite3") as store:
                records = AuditRunner(store).inventory(
                    catalog, run_id="run-001", test_receipts=receipts
                )
                persisted = CapabilityRegistry(store).get("HERMES_001")
                evidence_rows = EvidenceRegistry(store).for_module("HERMES_001")

                self.assertEqual(records[0].status, "TESTED")
                self.assertEqual(persisted.status, "TESTED")
                file_rows = [
                    row for row in evidence_rows if row.kind != "execution_receipt"
                ]
                self.assertEqual(len(file_rows), 2)
                self.assertEqual(len(evidence_rows), 3)
                self.assertTrue(all(len(row.sha256) == 64 for row in evidence_rows))
                self.assertTrue(all(row.path.startswith(str(root)) for row in file_rows))

    def test_inventory_persists_executed_test_receipt_in_evidence_chain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            implementation = root / "module.py"
            implementation.write_text("VALUE = 1\n")
            evidence = root / "test-result.json"
            evidence.write_text('{"state":"PASS"}\n')
            catalog = {
                "modules": [
                    {
                        "module_id": "HERMES_001",
                        "name": "Kernel",
                        "version": "v1",
                        "implementation_files": [str(implementation)],
                        "test_evidence": [str(evidence)],
                        "integration": "LOCAL",
                    }
                ]
            }
            receipt = {
                "state": "PASS",
                "reproducible": True,
                "artifact_digest_verified": True,
                "freshness": "FRESH",
            }
            with AuditStore(root / "audit.sqlite3") as store:
                AuditRunner(store).inventory(
                    catalog,
                    run_id="run-001",
                    test_receipts={"HERMES_001": [receipt]},
                )

                rows = EvidenceRegistry(store).for_module("HERMES_001")

                receipt_rows = [row for row in rows if row.kind == "execution_receipt"]
                self.assertEqual(len(receipt_rows), 1)
                self.assertEqual(receipt_rows[0].execution_state, "PASS")
                self.assertTrue(receipt_rows[0].path.startswith("urn:receipt:"))
                self.assertEqual(receipt_rows[0].payload, receipt)

    def test_reused_database_preserves_run_specific_evidence_observations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            implementation = root / "module.py"
            implementation.write_text("VALUE = 1\n")
            evidence = root / "result.json"
            evidence.write_text('{"state":"PASS"}\n')
            catalog = {
                "modules": [
                    {
                        "module_id": "HERMES_001",
                        "name": "Kernel",
                        "version": "v1",
                        "implementation_files": [str(implementation)],
                        "test_evidence": [str(evidence)],
                        "integration": "LOCAL",
                    }
                ]
            }
            receipt = {
                "state": "PASS",
                "reproducible": True,
                "artifact_digest_verified": True,
            }
            with AuditStore(root / "audit.sqlite3") as store:
                runner = AuditRunner(store)
                runner.inventory(
                    catalog, run_id="run-001", test_receipts={"HERMES_001": [receipt]}
                )
                runner.inventory(
                    catalog, run_id="run-002", test_receipts={"HERMES_001": [receipt]}
                )
                rows = EvidenceRegistry(store).for_module("HERMES_001")

                self.assertEqual({row.run_id for row in rows}, {"run-001", "run-002"})
                self.assertEqual(len(rows), 6)

    def test_artifact_directory_hash_rejects_nested_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "target.txt").write_text("target\n")
            (root / "link.txt").symlink_to(root / "target.txt")

            with self.assertRaises(ValueError):
                artifact_sha256(root)


if __name__ == "__main__":
    unittest.main()
