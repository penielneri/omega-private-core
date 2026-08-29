from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

OMEGA_SRC = Path("omega/runtime-core/src")
PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(OMEGA_SRC))
sys.path.insert(0, str(PLUGIN_ROOT))

from live_runtime import LiveMissionController, LivePolicy  # noqa: E402


class LiveMissionControllerTests(unittest.TestCase):
    def make_controller(self, root: str, *, memory_count: int = 1) -> LiveMissionController:
        return LiveMissionController(
            state_root=Path(root),
            omega_root=OMEGA_SRC.parent,
            memory_probe=lambda _query: {
                "status": "SUCCESS",
                "count": memory_count,
                "context_digest": "a" * 64,
                "source": "openviking-loopback",
            },
        )

    def test_live_envelope_completes_with_real_omega_runtime_and_trace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            controller = self.make_controller(tmp)
            prepared = controller.prepare(
                session_id="session-live-1",
                turn_id="turn-live-1",
                user_message="OMEGA-LIVE-003: normal",
                model="local-test",
                platform="cli",
            )
            self.assertEqual(prepared["status"], "WAITING")
            self.assertEqual(prepared["memory"]["count"], 1)
            completed = controller.complete(
                session_id="session-live-1",
                turn_id="turn-live-1",
                assistant_response="host model response",
                model="local-test",
                platform="cli",
            )
            self.assertEqual(completed["status"], "COMPLETED")
            self.assertEqual(completed["verification"], "PASS")
            self.assertEqual(completed["notification_state"], "QUEUED")
            events = controller.runtime.events.query(run_id=prepared["run_id"])
            event_types = [event["event_type"] for event in events]
            self.assertIn("MISSION_STARTED", event_types)
            self.assertIn("MISSION_WAITING", event_types)
            self.assertIn("MISSION_COMPLETED", event_types)
            self.assertIn("HERMES_RESULT_OBSERVED", event_types)
            self.assertTrue(events)
            self.assertEqual({event["trace_id"] for event in events}, {prepared["trace_id"]})
            serialized = json.dumps(events, ensure_ascii=False)
            self.assertNotIn("host model response", serialized)
            controller.close()

    def test_restart_resume_does_not_replay_context_task(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            first = self.make_controller(tmp)
            prepared = first.prepare(
                session_id="session-restart",
                turn_id="turn-restart",
                user_message="OMEGA-LIVE-003: restart",
                model="local-test",
                platform="cli",
            )
            first.close()
            restarted = self.make_controller(tmp)
            completed = restarted.complete(
                session_id="session-restart",
                turn_id="turn-restart",
                assistant_response="resumed host response",
                model="local-test",
                platform="cli",
            )
            self.assertEqual(completed["status"], "COMPLETED")
            tasks = restarted.runtime.orchestrator.snapshot(prepared["mission_id"])["tasks"]
            self.assertEqual([task["status"] for task in tasks], ["COMPLETED"] * 4)
            context_starts = [
                event for event in restarted.runtime.events.query(run_id=prepared["run_id"])
                if event["event_type"] == "TASK_STARTED" and event["task_id"] == "task.context"
            ]
            self.assertEqual(len(context_starts), 1)
            restarted.close()

    def test_model_failure_uses_local_fallback_and_completes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            controller = self.make_controller(tmp)
            prepared = controller.prepare(
                session_id="session-model-fail",
                turn_id="turn-model-fail",
                user_message="OMEGA-LIVE-003: MODEL_FAIL",
                model="unavailable-model",
                platform="cli",
            )
            fallback = controller.model_failed(
                session_id="session-model-fail",
                turn_id="turn-model-fail",
                model="unavailable-model",
                platform="cli",
                reason="deliberate_canary_failure",
                status_code=503,
            )
            self.assertEqual(fallback["status"], "COMPLETED")
            self.assertTrue(fallback["fallback_used"])
            self.assertEqual(fallback["verification"], "PASS")
            serialized = json.dumps(controller.runtime.events.query(run_id=prepared["run_id"]), ensure_ascii=False)
            self.assertNotIn("deliberate_canary_failure", serialized)
            controller.close()

    def test_canary_marker_is_detected_in_bounded_cron_prefix_window(self) -> None:
        policy = LivePolicy(enabled=True, canary_only=True)
        self.assertTrue(policy.accepts("x" * 600 + "OMEGA-LIVE-003: cron check"))
        self.assertFalse(policy.accepts("x" * 4096 + "OMEGA-LIVE-003: outside window"))
        self.assertFalse(policy.accepts("unrelated message"))

    def test_live_capacity_is_persistently_bounded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            controller = self.make_controller(tmp)
            self.assertTrue(controller.capacity_available(1))
            controller.prepare(
                session_id="session-capacity",
                turn_id="turn-capacity",
                user_message="OMEGA-LIVE-003: capacity",
                model="local-test",
                platform="cli",
            )
            self.assertFalse(controller.capacity_available(1))
            controller.close()

    def test_finalize_waiting_uses_fallback_for_unobserved_model_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            controller = self.make_controller(tmp)
            prepared = controller.prepare(
                session_id="session-finalize",
                turn_id="turn-finalize",
                user_message="OMEGA-LIVE-003: finalize",
                model="unavailable-model",
                platform="cli",
            )
            finalized = controller.finalize_waiting(session_id="session-finalize")
            self.assertEqual(len(finalized), 1)
            self.assertEqual(finalized[0]["status"], "COMPLETED")
            self.assertTrue(finalized[0]["fallback_used"])
            mission = controller.runtime.orchestrator.snapshot(prepared["mission_id"])["mission"]
            self.assertEqual(mission["status"], "COMPLETED")
            controller.close()

    def test_tool_failure_isolated_and_mission_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            controller = self.make_controller(tmp)
            prepared = controller.prepare(
                session_id="session-tool-fail",
                turn_id="turn-tool-fail",
                user_message="OMEGA-LIVE-003: TOOL_FAIL",
                model="local-test",
                platform="cli",
            )
            result = controller.complete(
                session_id="session-tool-fail",
                turn_id="turn-tool-fail",
                assistant_response="host response before tool failure",
                model="local-test",
                platform="cli",
            )
            self.assertEqual(result["status"], "FAILED")
            self.assertTrue(result["tool_failure_isolated"])
            mission = controller.runtime.orchestrator.snapshot(prepared["mission_id"])["mission"]
            self.assertEqual(mission["status"], "FAILED")
            controller.close()

    def test_same_process_recovers_after_isolated_tool_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            controller = self.make_controller(tmp)
            failure_prepared = controller.prepare(
                session_id="session-failure-then-next",
                turn_id="turn-tool-failure",
                user_message="OMEGA-LIVE-003: TOOL_FAIL",
                model="local-test",
                platform="cli",
            )
            failure = controller.complete(
                session_id="session-failure-then-next",
                turn_id="turn-tool-failure",
                assistant_response="response before deliberate tool failure",
                model="local-test",
                platform="cli",
            )
            self.assertEqual(failure["status"], "FAILED")
            self.assertTrue(failure["tool_failure_isolated"])

            prepared = controller.prepare(
                session_id="session-failure-then-next",
                turn_id="turn-after-tool-failure",
                user_message="OMEGA-LIVE-003: next mission",
                model="local-test",
                platform="cli",
            )
            self.assertEqual(prepared["status"], "WAITING")
            completed = controller.complete(
                session_id="session-failure-then-next",
                turn_id="turn-after-tool-failure",
                assistant_response="next mission response",
                model="local-test",
                platform="cli",
            )
            self.assertEqual(completed["status"], "COMPLETED")
            recovery_events = [
                event for event in controller.runtime.events.query()
                if event["event_type"] == "RECOVERY_COMPLETED"
            ]
            self.assertGreaterEqual(len(recovery_events), 1)
            self.assertNotEqual(failure_prepared["mission_id"], prepared["mission_id"])
            controller.close()


if __name__ == "__main__":
    unittest.main()
