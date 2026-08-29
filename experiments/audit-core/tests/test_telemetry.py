from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hermes_omega_audit_core.store import AuditStore
from hermes_omega_audit_core.telemetry import TelemetryLayer, TelemetryRecord


class TelemetryTests(unittest.TestCase):
    def test_telemetry_preserves_trace_version_cost_and_evidence_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with AuditStore(Path(tmp) / "audit.sqlite3") as store:
                telemetry = TelemetryLayer(store)
                telemetry.record(
                    TelemetryRecord(
                        run_id="run-001",
                        trace_id="trace-001",
                        span_id="span-001",
                        event_id="event-001",
                        module_id="HERMES_018",
                        agent_id="audit-runner",
                        prompt_id=None,
                        model_id=None,
                        tool_id=None,
                        memory_ids=(),
                        input_version="catalog-v1",
                        output_version="registry-v1",
                        duration_ms=12.5,
                        status="PASS",
                        error=None,
                        tokens=0,
                        model_calls=0,
                        tool_calls=0,
                        evidence_ids=("evidence-001",),
                    )
                )

                row = telemetry.for_run("run-001")[0]

                self.assertEqual(row.trace_id, "trace-001")
                self.assertEqual(row.duration_ms, 12.5)
                self.assertEqual(row.evidence_ids, ("evidence-001",))
                self.assertEqual(row.model_calls, 0)


if __name__ == "__main__":
    unittest.main()
