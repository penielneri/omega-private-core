from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hermes_omega_audit_core.registries import (
    CapabilityRegistry,
    EvidenceRecord,
    EvidenceRegistry,
    ModuleRecord,
)
from hermes_omega_audit_core.store import AuditStore


class RegistryBoundaryTests(unittest.TestCase):
    def test_evidence_registry_rejects_non_hex_digest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with AuditStore(Path(tmp) / "audit.sqlite3") as store:
                CapabilityRegistry(store).upsert(
                    ModuleRecord(
                        module_id="HERMES_001",
                        name="Kernel",
                        version="v1",
                        status="IMPLEMENTED",
                        integration_scope="LOCAL",
                        reason="test",
                        run_id="run",
                        row_digest="a" * 64,
                    )
                )
                with self.assertRaises(ValueError):
                    EvidenceRegistry(store).add(
                        EvidenceRecord(
                            evidence_id="evidence-001",
                            module_id="HERMES_001",
                            kind="implementation",
                            path="module.py",
                            sha256="z" * 64,
                            execution_state="OBSERVED",
                            run_id="run",
                        )
                    )


if __name__ == "__main__":
    unittest.main()
