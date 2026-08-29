from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hermes_omega_audit_core.experiments import ExperimentRecord, ExperimentRegistry
from hermes_omega_audit_core.store import AuditStore


class ExperimentRegistryTests(unittest.TestCase):
    def test_preregistered_primary_metric_is_immutable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with AuditStore(Path(tmp) / "audit.sqlite3") as store:
                registry = ExperimentRegistry(store)
                record = ExperimentRecord(
                    experiment_id="exp-001",
                    gap_id="gap-001",
                    root_cause_hypothesis="fragmented evidence",
                    baseline_version="v1",
                    change_hypothesis="transactional registry improves coverage",
                    primary_metric="inventory_recall",
                    secondary_metrics=("latency",),
                    guardrails=("no_parent_write",),
                    test_data=("fixtures.json",),
                    holdout_policy="private oracle",
                    expected_effect="positive",
                    failure_threshold="recall < 1.0",
                    rollback_plan="delete overlay",
                )
                registry.preregister(record)

                changed = ExperimentRecord(
                    **{**record.to_dict(), "primary_metric": "easier_metric"}
                )
                with self.assertRaises(ValueError):
                    registry.preregister(changed)

                self.assertEqual(registry.get("exp-001").primary_metric, "inventory_recall")


if __name__ == "__main__":
    unittest.main()
