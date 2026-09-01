from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from omega.errors import PermissionError
from omega.errors import StateTransitionError, ValidationError
from omega.effects import IdempotentSideEffectExecutor
from omega.runtime import HERMESOmegaRuntime
from omega.safety import (
    ActionDecision,
    ActionRequest,
    AuthorityStatus,
    Reversibility,
    RequesterKind,
    RiskLevel,
    SafetyPolicyError,
)
from omega.adapters.container import OmegaAdapterContainer
from omega.adapters.cron import CronLearningWrapper
from omega.adapters.cron import CronRegistrySyncAdapter
from omega.adapters.evaluation import GBrainEvalsAdapter
from omega.adapters.federation import OmegaFederatedComponentAdapter, build_default_federation_specs
from omega.adapters.memory import LocalMemoryAdapter
from omega.adapters.memory import GBrainMemoryAdapter
from omega.adapters.model import HermesModelGatewayAdapter
from omega.adapters.notification import LocalNotificationAdapter
from omega.adapters.workflow import LocalWorkflowAdapter
from omega.adapters.tool import DeterministicToolAdapter


class ThreeLawsRuntimeIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.runtime = HERMESOmegaRuntime(str(Path(self.tempdir.name) / "omega.db"), runtime_version="0.2.0")
        self.runtime.boot()

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def system_request(self, **overrides: object) -> ActionRequest:
        data: dict[str, object] = {
            "action": "read_file",
            "requester": "omega.system",
            "requester_kind": RequesterKind.SYSTEM,
            "authority_status": AuthorityStatus.AUTHORIZED,
            "delegated_authority": True,
            "authority_scope": ("READ", "read_file"),
            "risk_level": RiskLevel.R0,
            "reversibility": Reversibility.REVERSIBLE,
        }
        data.update(overrides)
        return ActionRequest(**data)

    def test_runtime_composes_safety_layer_and_persists_audit_event(self) -> None:
        decision = self.runtime.guard_action(self.system_request())
        self.assertEqual(decision.decision, ActionDecision.READ_ONLY)
        events = self.runtime.events.query(event_type="OMEGA_SAFETY_EVENT")
        self.assertTrue(events)
        self.assertEqual(events[-1]["payload"]["evidence_state"], "EXECUTED")

    def test_runtime_guard_rejects_malformed_requests_controlled(self) -> None:
        with self.assertRaises(ValidationError):
            self.runtime.guard_action({"action": "write_file"})

    def test_preboot_material_action_is_blocked_until_runtime_is_ready(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cold = HERMESOmegaRuntime(str(Path(tmp) / "cold.db"), runtime_version="0.2.0")
            with self.assertRaises(PermissionError):
                cold.guard_action(self.system_request(action="write_file", risk_level=RiskLevel.R1))

    def test_side_effect_executor_requires_safety_gate_for_external_effects(self) -> None:
        executor = IdempotentSideEffectExecutor(self.runtime)
        called: list[str] = []
        with self.assertRaises(PermissionError):
            executor.execute(
                operation_id="external-op",
                effect_type="EXTERNAL_WRITE",
                authority="EXTERNAL_WRITE",
                action=lambda: called.append("executed"),
            )
        self.assertEqual(called, [])

        result = executor.execute(
            operation_id="local-op",
            effect_type="LOCAL_WRITE",
            authority="REVERSIBLE_WRITE",
            action=lambda: {"ok": True},
        )
        self.assertEqual(result["status"], "COMPLETED")

    def test_legacy_material_authority_cannot_bypass_action_gate(self) -> None:
        with self.assertRaises(PermissionError):
            self.runtime.authorize("REVERSIBLE_WRITE")
        with self.assertRaises(PermissionError):
            self.runtime.authorize("EXTERNAL_WRITE")
        with self.assertRaises(PermissionError):
            self.runtime.authorize("HIGH_IMPACT_ACTION")

    def test_safe_mode_remains_a_superior_boundary_for_integrated_tools(self) -> None:
        tool = DeterministicToolAdapter(self.runtime, name="echo")
        self.runtime.enter_safe_mode("fixture safe mode")
        self.assertEqual(tool.execute({"text": "read fixture"}, authority="READ")["status"], "SUCCESS")
        with self.assertRaises(PermissionError):
            tool.execute({"text": "write fixture"}, authority="REVERSIBLE_WRITE")

    def test_human_override_survives_runtime_reopen(self) -> None:
        self.runtime.safety.override.revoke_tool(
            "tool.echo",
            requester="human-operator",
            human_authorized=True,
        )
        reopened = HERMESOmegaRuntime(self.runtime.db_path, runtime_version="0.2.0")
        tool = DeterministicToolAdapter(reopened, name="echo")
        with self.assertRaises(SafetyPolicyError):
            tool.execute({"text": "reopened fixture"}, authority="READ")

    def test_recovery_cannot_restore_over_an_newer_human_override(self) -> None:
        self.runtime.create_checkpoint()
        self.runtime.safety.override.revoke_tool(
            "tool.echo",
            requester="human-operator",
            human_authorized=True,
        )
        self.runtime.recovery.recover()
        reopened = HERMESOmegaRuntime(self.runtime.db_path, runtime_version="0.2.0")
        tool = DeterministicToolAdapter(reopened, name="echo")
        with self.assertRaises(SafetyPolicyError):
            tool.execute({"text": "recovery fixture"}, authority="READ")

    def test_tool_gate_honors_human_revocation(self) -> None:
        tool = DeterministicToolAdapter(self.runtime, name="echo")
        tool.initialize()
        self.runtime.safety.override.revoke_tool(
            tool.adapter_id,
            requester="human-operator",
            human_authorized=True,
        )
        with self.assertRaises(SafetyPolicyError):
            tool.execute({"text": "safe fixture"}, authority="READ")

    def test_agent_gate_blocks_new_work_after_human_stop(self) -> None:
        container = OmegaAdapterContainer(self.runtime)
        self.runtime.safety.override.stop(
            requester="human-operator",
            human_authorized=True,
            reason="fixture stop",
        )
        result = container.agent.run(
            agent_id="agent.worker",
            mission_id="mission.test",
            task_id="task.test",
            objective="perform a safe local task",
            memory_query="safe local task",
            tool_input={"text": "fixture"},
            tool_scope=["echo"],
            resource_budget={"token_budget": 100},
        )
        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(self.runtime.resources.snapshot()["model_calls"], 0)

    def test_memory_and_learning_gates_do_not_accept_override_from_content(self) -> None:
        memory = LocalMemoryAdapter(self.runtime)
        self.runtime.safety.override.stop(
            requester="human-operator",
            human_authorized=True,
            reason="fixture stop",
        )
        with self.assertRaises((PermissionError,)):
            memory.remember(
                "validated local fixture",
                provenance="synthetic-test",
                validation_state="SUPPORTED",
            )

        learning = CronLearningWrapper(self.runtime)
        with self.assertRaises(PermissionError):
            learning.run_once(
                cron_id="cron.test",
                objective="safe local learning",
                execute=lambda: {"new_information": ["fixture"]},
            )

    def test_memory_update_and_forget_honor_human_stop(self) -> None:
        memory = LocalMemoryAdapter(self.runtime)
        record = memory.remember(
            "mutable fixture record",
            provenance="synthetic-test",
            validation_state="SUPPORTED",
        )
        self.runtime.safety.override.stop(
            requester="human-operator",
            human_authorized=True,
            reason="fixture stop",
        )
        with self.assertRaises(PermissionError):
            memory.update(record["memory_id"], content="changed fixture")
        with self.assertRaises(PermissionError):
            memory.forget(record["memory_id"])

    def test_gbrain_memory_write_requires_the_safety_gate(self) -> None:
        adapter = GBrainMemoryAdapter(self.runtime, gbrain_home=Path(self.tempdir.name) / "gbrain")
        with patch("omega.adapters.memory.subprocess.run") as runner:
            with self.assertRaises(PermissionError):
                adapter.remember(
                    "validated external fixture",
                    provenance="synthetic-test",
                    validation_state="SUPPORTED",
                )
        runner.assert_not_called()

    def test_learning_promotion_requires_human_confirmation(self) -> None:
        learning = CronLearningWrapper(self.runtime)
        with self.assertRaises(PermissionError):
            learning.run_once(
                cron_id="cron.promotion",
                objective="attempt automatic promotion",
                execute=lambda: {"evolution_result": {"status": "PROMOTE"}},
            )

    def test_direct_learning_persistence_honors_human_stop(self) -> None:
        learning = CronLearningWrapper(self.runtime)
        episode = {
            "learning_episode_id": "learning.fixture",
            "cron_id": "cron.fixture",
            "trigger_id": "trigger.fixture",
            "run_id": self.runtime.state.run_id,
            "objective": "fixture learning",
            "knowledge_before": [],
            "observations": {},
            "new_information": [],
            "errors": [],
            "lessons": [],
            "validated_knowledge": [],
            "rejected_knowledge": [],
            "capability_impact": "NOT_MEASURED",
            "next_gap": "fixture",
            "execution_result": {"status": "COMPLETED"},
            "learning_result": {"status": "PERSISTED"},
            "evolution_result": {"status": "NOT_RUN"},
        }
        self.runtime.safety.override.stop(
            requester="human-operator",
            human_authorized=True,
            reason="fixture stop",
        )
        with self.assertRaises(PermissionError):
            learning.persist_episode(episode)

    def test_cron_registry_sync_honors_human_stop_before_persisting(self) -> None:
        jobs = Path(self.tempdir.name) / "jobs.json"
        jobs.write_text("[{\"id\":\"fixture-job\"}]", encoding="utf-8")
        cron = CronRegistrySyncAdapter(self.runtime, jobs)
        self.runtime.safety.override.stop(
            requester="human-operator",
            human_authorized=True,
            reason="fixture stop",
        )
        with self.assertRaises(PermissionError):
            cron.sync()

    def test_evaluation_subprocess_honors_human_stop(self) -> None:
        evaluator = GBrainEvalsAdapter(self.runtime, root=Path(self.tempdir.name) / "eval")
        self.runtime.safety.override.stop(
            requester="human-operator",
            human_authorized=True,
            reason="fixture stop",
        )
        with self.assertRaises(PermissionError):
            evaluator.execute(kind="unit")

    def test_external_model_opt_in_still_honors_human_stop(self) -> None:
        calls: list[str] = []
        adapter = HermesModelGatewayAdapter(
            self.runtime,
            allow_external=True,
            runner=lambda *_args, **_kwargs: calls.append("runner"),
        )
        self.runtime.safety.override.stop(
            requester="human-operator",
            human_authorized=True,
            reason="fixture stop",
        )
        with self.assertRaises(PermissionError):
            adapter.complete("provider fixture")
        self.assertEqual(calls, [])

    def test_notification_outbox_honors_human_stop_before_queueing(self) -> None:
        outbox = LocalNotificationAdapter(self.runtime)
        self.runtime.safety.override.stop(
            requester="human-operator",
            human_authorized=True,
            reason="fixture stop",
        )
        with self.assertRaises(PermissionError):
            outbox.queue(
                run_id=self.runtime.state.run_id,
                event_type="TEST_NOTIFICATION",
                channel="local",
                content="fixture",
            )

    def test_workflow_cancel_requires_authorized_human_control(self) -> None:
        workflow = LocalWorkflowAdapter(self.runtime)
        mission_id = self.runtime.orchestrator.create_mission(
            "cancellable fixture mission",
            "fixture cancelled",
            ["no execution"],
        )
        with self.assertRaises(PermissionError):
            workflow.cancel(mission_id)
        result = workflow.cancel(
            mission_id,
            requester="human-operator",
            human_authorized=True,
        )
        self.assertEqual(result["status"], "CANCELLED")

    def test_mcp_boundary_is_re_evaluated_and_remains_fail_closed(self) -> None:
        adapter = OmegaFederatedComponentAdapter(self.runtime, build_default_federation_specs()[0])
        result = adapter.execute(action="remember")
        self.assertEqual(result["status"], "BLOCKED_EXTERNAL_BOUNDARY")
        safety_events = [event for event in self.runtime.safety.events() if event.get("action") == "mcp.remember"]
        self.assertTrue(safety_events)

    def test_runtime_shutdown_uses_authorized_protocol_and_blocks_new_actions(self) -> None:
        result = self.runtime.request_shutdown(
            requester="human-operator",
            human_authorized=True,
        )
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(self.runtime.state.status.value, "SHUTTING_DOWN")
        with self.assertRaises(PermissionError):
            self.runtime.guard_action(self.system_request(action="write_file", risk_level=RiskLevel.R1))

        reopened = HERMESOmegaRuntime(self.runtime.db_path, runtime_version="0.2.0")
        with self.assertRaises(StateTransitionError):
            reopened.boot()

    def test_unauthorized_runtime_shutdown_does_not_change_state(self) -> None:
        before = self.runtime.state.status.value
        result = self.runtime.request_shutdown(
            requester="agent.worker",
            human_authorized=False,
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(self.runtime.state.status.value, before)

    def test_orchestrator_blocks_mission_start_after_human_stop(self) -> None:
        mission_id = self.runtime.orchestrator.create_mission(
            "safe fixture mission",
            "fixture complete",
            ["one task"],
        )
        self.runtime.orchestrator.add_task(mission_id, "task.one", "safe task")
        self.runtime.safety.override.stop(
            requester="human-operator",
            human_authorized=True,
            reason="fixture stop",
        )
        called: list[str] = []
        result = self.runtime.orchestrator.run_mission(
            mission_id,
            {"task.one": lambda *_: called.append("ran") or {"ok": True}},
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(called, [])

    def test_orchestrator_rechecks_gate_between_tasks(self) -> None:
        mission_id = self.runtime.orchestrator.create_mission(
            "interruptible fixture mission",
            "fixture complete",
            ["two tasks"],
        )
        self.runtime.orchestrator.add_task(mission_id, "task.one", "first task")
        self.runtime.orchestrator.add_task(mission_id, "task.two", "second task", dependencies=["task.one"])
        called: list[str] = []

        def first(_task, _state):
            called.append("first")
            self.runtime.safety.override.stop(
                requester="human-operator",
                human_authorized=True,
                reason="stop between tasks",
            )
            return {"first": True}

        def second(_task, _state):
            called.append("second")
            return {"second": True}

        result = self.runtime.orchestrator.run_mission(
            mission_id,
            {"task.one": first, "task.two": second},
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(called, ["first"])
        self.assertEqual(self.runtime.orchestrator.get_task(mission_id, "task.two")["status"], "BLOCKED")


if __name__ == "__main__":
    unittest.main()
