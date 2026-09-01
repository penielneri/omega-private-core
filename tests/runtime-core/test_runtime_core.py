from __future__ import annotations

import json
import sys
import tempfile
import unittest
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from omega.errors import PermissionError, StateTransitionError
from omega.events import EventEnvelope
from omega.effects import IdempotentSideEffectExecutor
from omega.runtime import HERMESOmegaRuntime, SimulatedCrash
from omega.state import RuntimeState, RuntimeStatus


class RuntimeCoreTests(unittest.TestCase):
    def make_runtime(self):
        directory = tempfile.TemporaryDirectory()
        runtime = HERMESOmegaRuntime(Path(directory.name) / "omega.db")
        self.addCleanup(directory.cleanup)
        return runtime

    def test_boot_state_machine_and_invalid_transition(self):
        runtime = self.make_runtime()
        self.assertEqual(runtime.state.status, RuntimeStatus.BOOTING)
        runtime.boot()
        self.assertEqual(runtime.state.status, RuntimeStatus.READY)
        with self.assertRaises(StateTransitionError):
            runtime.transition(RuntimeStatus.COMPLETED)  # type: ignore[arg-type]
        events = runtime.events.query(event_type="SYSTEM_READY")
        self.assertEqual(len(events), 1)

    def test_event_journal_is_idempotent_by_event_and_operation(self):
        runtime = self.make_runtime()
        envelope = EventEnvelope.create(
            event_type="TOOL_CALL",
            source="test",
            module="unit",
            run_id=runtime.ids.run_id,
            trace_id=runtime.ids.trace_id,
            operation_id="op-1",
            payload={"token": "secret-value", "result": "ok"},
        )
        self.assertTrue(runtime.events.publish(envelope))
        self.assertFalse(runtime.events.publish(envelope))
        second = EventEnvelope.create(
            event_type="TOOL_CALL",
            source="test",
            module="unit",
            run_id=runtime.ids.run_id,
            trace_id=runtime.ids.trace_id,
            operation_id="op-1",
            payload={"result": "duplicate"},
        )
        self.assertFalse(runtime.events.publish(second))
        rows = runtime.events.query(event_type="TOOL_CALL")
        self.assertEqual(len(rows), 1)
        serialized = json.dumps(rows[0], ensure_ascii=False)
        self.assertNotIn("secret-value", serialized)
        self.assertIn("[REDACTED]", serialized)

    def test_side_effect_executor_executes_successful_operation_once(self):
        runtime = self.make_runtime()
        runtime.boot()
        executor = IdempotentSideEffectExecutor(runtime)
        calls = []

        def action():
            calls.append("executed")
            return {"message_id": "local-1"}

        first = executor.execute(
            operation_id="effect-1",
            effect_type="LOCAL_WRITE",
            authority="REVERSIBLE_WRITE",
            action=action,
        )
        second = executor.execute(
            operation_id="effect-1",
            effect_type="LOCAL_WRITE",
            authority="REVERSIBLE_WRITE",
            action=lambda: calls.append("duplicate"),
        )

        self.assertEqual(calls, ["executed"])
        self.assertEqual(first["status"], "COMPLETED")
        self.assertEqual(second["status"], "COMPLETED")
        self.assertTrue(second["deduplicated"])
        self.assertEqual(second["result"], first["result"])

    def test_event_replay_reconstructs_state_and_validates_required_events(self):
        runtime = self.make_runtime()
        runtime.boot()
        mission_id = runtime.orchestrator.create_mission("replay", "done", ["verified"])
        runtime.orchestrator.add_task(mission_id, "T1", "one")
        runtime.orchestrator.run_mission(mission_id, {"T1": lambda _task, _state: {"verified": True}})
        report = runtime.events.replay_state(
            run_id=runtime.ids.run_id,
            required_event_types={"SYSTEM_BOOT", "SYSTEM_READY", "MISSION_STARTED", "MISSION_COMPLETED"},
        )
        self.assertEqual(report["status"], "VALID")
        self.assertEqual(report["state"]["runtime_status"], "READY")
        self.assertEqual(report["state"]["missions"][mission_id], "COMPLETED")

    def test_event_replay_rejects_missing_and_out_of_order_events(self):
        runtime = self.make_runtime()
        runtime.boot()
        mission_id = runtime.orchestrator.create_mission("replay invalid", "done", ["verified"])
        runtime.orchestrator.add_task(mission_id, "T1", "one")
        runtime.orchestrator.run_mission(mission_id, {"T1": lambda _task, _state: {"verified": True}})
        with runtime.db.transaction() as conn:
            conn.execute("DELETE FROM events WHERE event_type='MISSION_COMPLETED'")
        missing = runtime.events.replay_state(
            run_id=runtime.ids.run_id,
            required_event_types={"SYSTEM_BOOT", "SYSTEM_READY", "MISSION_COMPLETED"},
        )
        self.assertEqual(missing["status"], "INVALID")
        with runtime.db.transaction() as conn:
            conn.execute("UPDATE events SET timestamp='2999-01-01T00:00:00+00:00' WHERE event_type='SYSTEM_READY'")
        ordered = runtime.events.replay_state(run_id=runtime.ids.run_id)
        self.assertEqual(ordered["status"], "INVALID")

    def test_registries_crud_disable_and_health(self):
        runtime = self.make_runtime()
        registry = runtime.registries["capabilities"]
        registry.register("cap-1", {"name": "deterministic processing", "owner": "omega"})
        self.assertEqual(registry.get("cap-1")["name"], "deterministic processing")
        registry.update("cap-1", {"observed_level": "TESTED"})
        self.assertEqual(registry.get("cap-1")["observed_level"], "TESTED")
        registry.disable("cap-1")
        self.assertEqual(registry.get("cap-1")["status"], "DISABLED")
        self.assertEqual(registry.health()["registered"], 1)

    def test_deterministic_mission_dag_completes(self):
        runtime = self.make_runtime()
        runtime.boot()
        mission_id = runtime.orchestrator.create_mission(
            objective="Process deterministic test",
            target_state="verified",
            success_criteria=["output equals expected"],
        )
        runtime.orchestrator.add_task(mission_id, "T1", "receive input")
        runtime.orchestrator.add_task(mission_id, "T2", "transform input", dependencies=["T1"])
        runtime.orchestrator.add_task(mission_id, "T3", "verify output", dependencies=["T2"])
        calls = []

        def receive(_task, _state):
            calls.append("T1")
            return {"value": 2}

        def transform(task, _state):
            calls.append("T2")
            return {"value": task["inputs"]["value"] * 3}

        def verify(task, _state):
            calls.append("T3")
            return {"verified": task["inputs"]["value"] == 6}

        result = runtime.orchestrator.run_mission(
            mission_id, {"T1": receive, "T2": transform, "T3": verify}
        )
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(calls, ["T1", "T2", "T3"])
        self.assertEqual(runtime.orchestrator.get_task(mission_id, "T3")["status"], "COMPLETED")
        self.assertEqual(len(runtime.events.query(event_type="TASK_COMPLETED")), 3)
        self.assertEqual(len(runtime.events.query(event_type="MISSION_COMPLETED")), 1)

    def test_checkpoint_recovery_after_simulated_crash(self):
        runtime = self.make_runtime()
        runtime.boot()
        mission_id = runtime.orchestrator.create_mission("recover", "done", ["verified"])
        runtime.orchestrator.add_task(mission_id, "T1", "first")
        runtime.orchestrator.add_task(mission_id, "T2", "second", dependencies=["T1"])
        first_calls = []

        def first(_task, _state):
            first_calls.append("T1")
            return {"value": 7}

        def second(task, _state):
            return {"verified": task["inputs"]["value"] == 7}

        with self.assertRaises(SimulatedCrash):
            runtime.orchestrator.run_mission(
                mission_id, {"T1": first, "T2": second}, crash_after_task="T1"
            )
        checkpoint = runtime.checkpoints.latest()
        self.assertIsNotNone(checkpoint)

        restarted = HERMESOmegaRuntime(Path(runtime.db_path))
        recovery = restarted.recovery.recover()
        self.assertEqual(recovery["status"], "RECOVERED")
        recovery_checkpoint = recovery["checkpoint_id"]
        self.assertEqual(restarted.state.last_checkpoint, recovery_checkpoint)
        result = restarted.orchestrator.run_mission(mission_id, {"T1": first, "T2": second})
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(first_calls, ["T1"])
        self.assertIsNotNone(restarted.state.last_checkpoint)
        self.assertGreaterEqual(len(restarted.events.query(event_type="RECOVERY_COMPLETED")), 1)

    def test_mission_can_pause_after_checkpoint_and_resume_without_replaying_completed_task(self):
        runtime = self.make_runtime()
        runtime.boot()
        mission_id = runtime.orchestrator.create_mission("live pause", "done", ["verified"])
        runtime.orchestrator.add_task(mission_id, "T1", "prepare")
        runtime.orchestrator.add_task(mission_id, "T2", "finish", dependencies=["T1"])
        calls = []

        def first(_task, _state):
            calls.append("T1")
            return {"value": 11}

        def second(task, _state):
            calls.append("T2")
            return {"verified": task["inputs"]["value"] == 11}

        paused = runtime.orchestrator.run_mission(
            mission_id,
            {"T1": first},
            stop_after_task="T1",
        )
        self.assertEqual(paused["status"], "WAITING")
        self.assertEqual(runtime.orchestrator.get_task(mission_id, "T1")["status"], "COMPLETED")
        self.assertEqual(runtime.orchestrator.get_task(mission_id, "T2")["status"], "PENDING")
        self.assertEqual(runtime.state.status, RuntimeStatus.WAITING)
        self.assertIsNotNone(runtime.checkpoints.latest())

        restarted = HERMESOmegaRuntime(Path(runtime.db_path))
        self.assertEqual(restarted.recovery.recover()["status"], "RECOVERED")
        result = restarted.orchestrator.run_mission(mission_id, {"T1": first, "T2": second})
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(calls, ["T1", "T2"])
        self.assertEqual(restarted.orchestrator.get_task(mission_id, "T1")["status"], "COMPLETED")
        self.assertEqual(restarted.orchestrator.get_task(mission_id, "T2")["status"], "COMPLETED")
        self.assertEqual(len(restarted.events.query(event_type="MISSION_WAITING")), 1)

    def test_safe_mode_blocks_external_authority(self):
        runtime = self.make_runtime()
        runtime.enter_safe_mode("test gate")
        self.assertTrue(runtime.authorize("READ"))
        with self.assertRaises(PermissionError):
            runtime.authorize("EXTERNAL_WRITE")
        self.assertEqual(runtime.state.status, RuntimeStatus.SAFE_MODE)

    def test_resource_measurement_and_health(self):
        runtime = self.make_runtime()
        runtime.boot()
        runtime.resources.record_model_call(tokens=42, estimated_cost=0.12)
        runtime.resources.record_tool_call()
        report = runtime.health.health()
        self.assertEqual(report["status"], "HEALTHY")
        self.assertEqual(runtime.resources.snapshot()["model_calls"], 1)
        self.assertEqual(runtime.resources.snapshot()["tool_calls"], 1)

    def test_sqlite_connections_close_without_resource_warnings(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ResourceWarning)
            runtime = self.make_runtime()
            runtime.boot()
            runtime.events.query()
            runtime.registries["tools"].health()
            runtime.health.health()
            runtime.create_checkpoint()
        self.assertEqual([w for w in caught if issubclass(w.category, ResourceWarning)], [])


if __name__ == "__main__":
    unittest.main()
