from __future__ import annotations

import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from omega.adapters.memory import LocalMemoryAdapter
from omega.runtime import HERMESOmegaRuntime


class Evolution20260831Tests(unittest.TestCase):
    def test_health_reports_executed_probe_states(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            runtime = HERMESOmegaRuntime(Path(tmp) / "omega.db")
            runtime.boot()
            report = runtime.health.health()

        allowed = {"HEALTHY", "DEGRADED", "UNAVAILABLE", "RECOVERING", "UNKNOWN"}
        self.assertTrue(report["executed"])
        self.assertTrue(report["probes"])
        self.assertTrue(all(probe["executed"] for probe in report["probes"].values()))
        self.assertTrue(all(probe["status"] in allowed for probe in report["probes"].values()))
        self.assertNotIn("FAILED", {report["status"]} | {probe["status"] for probe in report["probes"].values()})

    def test_duplicate_local_memory_write_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            runtime = HERMESOmegaRuntime(Path(tmp) / "omega.db")
            runtime.boot()
            memory = LocalMemoryAdapter(runtime)
            first = memory.remember(
                "durable memory can be recovered",
                provenance="test:dedupe",
                validation_state="SUPPORTED",
            )
            second = memory.remember(
                "durable memory can be recovered",
                provenance="test:dedupe",
                validation_state="SUPPORTED",
            )
            with closing(runtime.db.connect()) as connection:
                count = connection.execute(
                    "SELECT COUNT(*) FROM memory_records WHERE status='ACTIVE'"
                ).fetchone()[0]

        self.assertEqual(second["memory_id"], first["memory_id"])
        self.assertEqual(count, 1)

    def test_health_event_probe_rejects_incomplete_event_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            runtime = HERMESOmegaRuntime(Path(tmp) / "omega.db")
            runtime.boot()
            with closing(runtime.db.connect()) as connection:
                connection.execute("DROP TABLE events")
                connection.execute("CREATE TABLE events (event_id TEXT)")
                connection.commit()
            report = runtime.health.health()

        self.assertNotEqual(report["probes"]["event_bus"]["status"], "HEALTHY")

    def test_duplicate_writes_are_idempotent_across_runtime_connections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "omega.db"
            first_runtime = HERMESOmegaRuntime(path)
            first_runtime.boot()
            second_runtime = HERMESOmegaRuntime(path)
            second_runtime.boot()
            first_memory = LocalMemoryAdapter(first_runtime)
            second_memory = LocalMemoryAdapter(second_runtime)

            first = first_memory.remember(
                "cross-connection durable fact",
                provenance="test:cross-connection",
                validation_state="SUPPORTED",
            )
            second = second_memory.remember(
                "cross-connection durable fact",
                provenance="test:cross-connection",
                validation_state="SUPPORTED",
            )
            with closing(first_runtime.db.connect()) as connection:
                count = connection.execute(
                    "SELECT COUNT(*) FROM memory_records WHERE status='ACTIVE'"
                ).fetchone()[0]

        self.assertEqual(second["memory_id"], first["memory_id"])
        self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
