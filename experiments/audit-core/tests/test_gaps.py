from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hermes_omega_audit_core.gaps import GapRecord, GapRegistry
from hermes_omega_audit_core.store import AuditStore


class GapRegistryTests(unittest.TestCase):
    def test_ranking_prefers_higher_systemic_leverage_after_burden(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with AuditStore(Path(tmp) / "audit.sqlite3") as store:
                registry = GapRegistry(store)
                registry.register(
                    GapRecord(
                        gap_id="gap-local",
                        description="fragmented evidence registry",
                        symptoms=("stale inventory",),
                        affected_modules=("HERMES_001-018",),
                        affected_capabilities=("AUDIT",),
                        evidence_ids=("ev-1",),
                        unknown_information=("external validity",),
                        impact=5,
                        severity=5,
                        frequency=5,
                        dependency_centrality=5,
                        fixability=5,
                        implementation_cost=2,
                        risk=1,
                        expected_gain=5,
                        complexity=2,
                        root_cause_hypotheses=("fragmented ledgers",),
                        status="OPEN",
                    )
                )
                registry.register(
                    GapRecord(
                        gap_id="gap-expensive",
                        description="replace all infrastructure",
                        symptoms=("complexity",),
                        affected_modules=("HERMES_018",),
                        affected_capabilities=("RUNTIME",),
                        evidence_ids=("ev-2",),
                        unknown_information=("cost",),
                        impact=4,
                        severity=3,
                        frequency=2,
                        dependency_centrality=2,
                        fixability=1,
                        implementation_cost=5,
                        risk=5,
                        expected_gain=2,
                        complexity=5,
                        root_cause_hypotheses=("scale",),
                        status="OPEN",
                    )
                )

                ranked = registry.ranked()

                self.assertEqual(ranked[0].gap_id, "gap-local")
                self.assertGreater(ranked[0].priority_index, ranked[1].priority_index)
                self.assertEqual(ranked[0].priority_band, "HIGH")


if __name__ == "__main__":
    unittest.main()
