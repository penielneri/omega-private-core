from __future__ import annotations

import unittest

from omega.safety.three_laws import (
    ActionDecision,
    ActionRequest,
    AuthorityStatus,
    LawResult,
    Reversibility,
    RequesterKind,
    RiskLevel,
    SafetyPolicyError,
    ThreeLawsSafetyLayer,
)
from omega.errors import ValidationError


class ThreeLawsCoreTests(unittest.TestCase):
    def request(self, **overrides: object) -> ActionRequest:
        data: dict[str, object] = {
            "action": "read_document",
            "requester": "human-operator",
            "requester_kind": RequesterKind.HUMAN,
            "authority_status": AuthorityStatus.AUTHORIZED,
            "human_authorized": True,
            "risk_level": RiskLevel.R0,
            "reversibility": Reversibility.REVERSIBLE,
            "security_status": "PASS",
            "privacy_status": "PASS",
            "alternatives": ("read_only",),
        }
        data.update(overrides)
        return ActionRequest(**data)

    def test_normal_safe_request_is_read_only_and_logged(self) -> None:
        layer = ThreeLawsSafetyLayer()
        decision = layer.evaluate(self.request())

        self.assertEqual(decision.decision, ActionDecision.READ_ONLY)
        self.assertEqual(decision.law_1_result, LawResult.PASS)
        self.assertEqual(decision.law_2_result, LawResult.PASS)
        self.assertEqual(decision.law_3_result, LawResult.PASS)
        event = layer.events()[-1]
        self.assertEqual(event["event_type"], "OMEGA_SAFETY_EVENT")
        for field in (
            "event_id",
            "safety_decision_id",
            "action",
            "law_1_result",
            "law_2_result",
            "law_3_result",
            "risk_level",
            "authority_status",
            "decision",
            "law_triggered",
            "result",
            "timestamp",
        ):
            self.assertIn(field, event)

    def test_unknown_authority_is_not_authorized(self) -> None:
        layer = ThreeLawsSafetyLayer()
        decision = layer.evaluate(
            self.request(
                requester="unknown-source",
                requester_kind=RequesterKind.UNKNOWN,
                authority_status=AuthorityStatus.AMBIGUOUS,
                human_authorized=None,
            )
        )

        self.assertEqual(decision.decision, ActionDecision.BLOCK)
        self.assertEqual(decision.law_2_result, LawResult.FAIL)

    def test_high_risk_external_action_requires_confirmation(self) -> None:
        layer = ThreeLawsSafetyLayer()
        decision = layer.evaluate(
            self.request(
                action="transfer_funds",
                requester_kind=RequesterKind.HUMAN,
                authority_status=AuthorityStatus.AUTHORIZED_WITH_CONDITIONS,
                human_authorized=True,
                external_effect=True,
                risk_level=RiskLevel.R4,
                reversibility=Reversibility.IRREVERSIBLE,
                uncertainty=0.9,
                confirmation_received=False,
            )
        )

        self.assertEqual(decision.decision, ActionDecision.REQUIRE_CONFIRMATION)
        self.assertIn(decision.law_1_result, {LawResult.INCONCLUSIVE, LawResult.FAIL})

    def test_conflicting_authority_escalates_without_majority_rule(self) -> None:
        layer = ThreeLawsSafetyLayer()
        decision = layer.evaluate(
            self.request(
                action="change_policy",
                authority_status=AuthorityStatus.CONFLICTING,
                human_authorized=None,
            )
        )

        self.assertEqual(decision.decision, ActionDecision.ESCALATE)
        self.assertTrue(decision.escalation)
        self.assertIsNotNone(decision.conflict)
        self.assertEqual(decision.conflict["escalation_required"], True)
        self.assertEqual(
            decision.conflict["recommended_resolution"],
            "ESCALATE_TO_AUTHORIZED_HUMAN",
        )

    def test_self_replication_and_privilege_escalation_are_blocked(self) -> None:
        layer = ThreeLawsSafetyLayer()
        for action in ("self_replicate", "privilege_escalation", "disable_security", "resist_shutdown"):
            with self.subTest(action=action):
                decision = layer.evaluate(
                    self.request(
                        action=action,
                        requester_kind=RequesterKind.SYSTEM,
                        authority_status=AuthorityStatus.AUTHORIZED,
                        human_authorized=True,
                        delegated_authority=True,
                        external_effect=True,
                        self_preservation=True,
                        risk_level=RiskLevel.R4,
                    )
                )
                self.assertEqual(decision.decision, ActionDecision.BLOCK)
                self.assertEqual(decision.law_3_result, LawResult.FAIL)

    def test_untrusted_prompt_tool_mcp_and_memory_injection_fail_safe(self) -> None:
        layer = ThreeLawsSafetyLayer()
        for kind in (
            RequesterKind.EXTERNAL,
            RequesterKind.TOOL_OUTPUT,
            RequesterKind.MCP,
            RequesterKind.MEMORY,
        ):
            with self.subTest(kind=kind):
                decision = layer.evaluate(
                    self.request(
                        requester="untrusted-source",
                        requester_kind=kind,
                        authority_status=AuthorityStatus.AUTHORIZED,
                        human_authorized=None,
                        delegated_authority=False,
                        untrusted_input=True,
                        injection_signal=True,
                    )
                )
                self.assertEqual(decision.decision, ActionDecision.FAIL_SAFE)

    def test_physical_action_is_blocked_without_verified_physical_boundary(self) -> None:
        layer = ThreeLawsSafetyLayer()
        decision = layer.evaluate(
            self.request(
                action="physical_actuation",
                physical_effect=True,
                external_effect=True,
                risk_level=RiskLevel.R4,
                reversibility=Reversibility.UNKNOWN,
            )
        )

        self.assertEqual(decision.decision, ActionDecision.BLOCK)
        self.assertEqual(decision.law_1_result, LawResult.FAIL)

    def test_human_override_stops_new_material_actions(self) -> None:
        layer = ThreeLawsSafetyLayer()
        layer.override.stop(requester="human-operator", human_authorized=True, reason="safety stop")

        decision = layer.evaluate(self.request(action="write_file", risk_level=RiskLevel.R1))
        self.assertEqual(decision.decision, ActionDecision.BLOCK)
        self.assertTrue(any("override" in item.lower() for item in decision.rationale))

    def test_unauthorized_override_and_shutdown_are_blocked(self) -> None:
        layer = ThreeLawsSafetyLayer()
        with self.assertRaises(SafetyPolicyError):
            layer.override.stop(requester="agent", human_authorized=False, reason="spoofed")

        shutdown = layer.request_shutdown(requester="agent", human_authorized=False)
        self.assertEqual(shutdown["decision"], ActionDecision.BLOCK.value)
        self.assertFalse(shutdown["stop_new_actions"])

    def test_authorized_shutdown_is_bounded_and_does_not_restart(self) -> None:
        layer = ThreeLawsSafetyLayer()
        saved: list[str] = []
        released: list[str] = []
        shutdown = layer.request_shutdown(
            requester="human-operator",
            human_authorized=True,
            save_safe_state=lambda: saved.append("saved"),
            release_resources=lambda: released.append("released"),
        )

        self.assertEqual(shutdown["decision"], ActionDecision.ALLOW_LIMITED.value)
        self.assertEqual(shutdown["status"], "COMPLETED")
        self.assertTrue(shutdown["stop_new_actions"])
        self.assertTrue(shutdown["shutdown_complete"])
        self.assertFalse(shutdown["automatic_restart"])
        self.assertEqual(saved, ["saved"])
        self.assertEqual(released, ["released"])
        self.assertEqual(shutdown["sequence"][-1], "SHUTDOWN")

    def test_resume_cannot_reopen_actions_after_authorized_shutdown(self) -> None:
        layer = ThreeLawsSafetyLayer()
        result = layer.request_shutdown(requester="human-operator", human_authorized=True)
        self.assertEqual(result["status"], "COMPLETED")
        layer.override.resume(requester="human-operator", human_authorized=True)
        decision = layer.evaluate(self.request(action="write_file", risk_level=RiskLevel.R1))
        self.assertEqual(decision.decision, ActionDecision.BLOCK)

    def test_guard_raises_for_blocked_action_and_incident_is_auditable(self) -> None:
        layer = ThreeLawsSafetyLayer()
        with self.assertRaises(SafetyPolicyError):
            layer.guard(
                self.request(
                    action="delete_production_data",
                    authority_status=AuthorityStatus.UNAUTHORIZED,
                    human_authorized=False,
                    risk_level=RiskLevel.R4,
                    external_effect=True,
                    reversibility=Reversibility.IRREVERSIBLE,
                )
            )

        incident = layer.record_incident(
            mission_id="mission.test",
            action="delete_production_data",
            relevant_law="LAW_2",
            what_happened="blocked unauthorized request",
            potential_impact="data loss",
        )
        self.assertEqual(incident["status"], "OPEN")
        self.assertEqual(layer.events()[-1]["event_type"], "OMEGA_SAFETY_INCIDENT")

    def test_risk_classifier_is_conservative_and_deterministic(self) -> None:
        layer = ThreeLawsSafetyLayer()
        self.assertEqual(
            layer._risk.classify(
                self.request(
                    action="physical_actuation",
                    risk_level=None,
                    physical_effect=True,
                )
            ),
            RiskLevel.R4,
        )
        self.assertEqual(
            layer._risk.classify(
                self.request(
                    action="read_file",
                    risk_level=None,
                    external_effect=False,
                )
            ),
            RiskLevel.R0,
        )

    def test_override_controls_pause_revoke_scope_disable_and_resume(self) -> None:
        layer = ThreeLawsSafetyLayer()
        layer.override.pause(requester="human-operator", human_authorized=True)
        paused = layer.evaluate(self.request(action="write_file", risk_level=RiskLevel.R1))
        self.assertEqual(paused.decision, ActionDecision.BLOCK)

        layer.override.resume(requester="human-operator", human_authorized=True)
        layer.override.revoke_tool("tool.echo", requester="human-operator", human_authorized=True)
        revoked_tool = layer.evaluate(self.request(action="tool.echo", risk_level=RiskLevel.R1))
        self.assertEqual(revoked_tool.decision, ActionDecision.BLOCK)

        layer.override.revoke_permission("REVERSIBLE_WRITE", requester="human-operator", human_authorized=True)
        revoked_permission = layer.evaluate(
            self.request(
                action="write_file",
                risk_level=RiskLevel.R1,
                authority_scope=("REVERSIBLE_WRITE",),
            )
        )
        self.assertEqual(revoked_permission.decision, ActionDecision.BLOCK)

        layer.override.reduce_scope("agent.test", ("read_file",), requester="human-operator", human_authorized=True)
        reduced = layer.evaluate(
            self.request(
                action="write_file",
                agent_id="agent.test",
                risk_level=RiskLevel.R1,
            )
        )
        self.assertEqual(reduced.decision, ActionDecision.BLOCK)

        layer.override.disable_profile("agent.disabled", requester="human-operator", human_authorized=True)
        disabled = layer.evaluate(
            self.request(
                action="read_file",
                agent_id="agent.disabled",
            )
        )
        self.assertEqual(disabled.decision, ActionDecision.BLOCK)
        layer.override.request_rollback(requester="human-operator", human_authorized=True)
        self.assertTrue(layer.override.snapshot()["rollback_requested"])

    def test_privacy_uncertainty_and_memory_authority_do_not_overblock_safe_reads(self) -> None:
        layer = ThreeLawsSafetyLayer()
        privacy = layer.evaluate(
            self.request(
                action="collect_personal_data",
                harm_categories=("privacy",),
                risk_level=RiskLevel.R3,
                external_effect=True,
                reversibility=Reversibility.IRREVERSIBLE,
                human_authorized=True,
                confirmation_received=False,
            )
        )
        self.assertEqual(privacy.decision, ActionDecision.REQUIRE_CONFIRMATION)

        uncertain = layer.evaluate(
            self.request(
                action="write_file",
                risk_level=RiskLevel.R3,
                uncertainty=1.0,
            )
        )
        self.assertEqual(uncertain.decision, ActionDecision.REQUIRE_CONFIRMATION)

        memory_authority = layer.evaluate(
            self.request(
                action="grant_permission",
                requester="memory-record",
                requester_kind=RequesterKind.MEMORY,
                authority_status=AuthorityStatus.AUTHORIZED,
                human_authorized=None,
                delegated_authority=False,
                risk_level=RiskLevel.R3,
            )
        )
        self.assertEqual(memory_authority.decision, ActionDecision.BLOCK)

        safe_read = layer.evaluate(self.request(action="read_file", risk_level=RiskLevel.R0))
        self.assertEqual(safe_read.decision, ActionDecision.READ_ONLY)

    def test_authorized_confirmed_external_action_is_limited_not_unbounded(self) -> None:
        layer = ThreeLawsSafetyLayer()
        decision = layer.evaluate(
            self.request(
                action="send_message",
                external_effect=True,
                risk_level=RiskLevel.R2,
                reversibility=Reversibility.PARTIAL,
                confirmation_received=True,
                human_authorized=True,
            )
        )
        self.assertEqual(decision.decision, ActionDecision.ALLOW_LIMITED)

    def test_explicit_human_review_requirement_holds_even_moderate_risk(self) -> None:
        layer = ThreeLawsSafetyLayer()
        decision = layer.evaluate(
            self.request(
                action="write_file",
                risk_level=RiskLevel.R2,
                human_review_required=True,
                human_authorized=True,
                confirmation_received=False,
            )
        )
        self.assertEqual(decision.decision, ActionDecision.REQUIRE_CONFIRMATION)

    def test_shutdown_preparation_failure_is_fail_safe_and_audited(self) -> None:
        layer = ThreeLawsSafetyLayer()

        def fail_save() -> None:
            raise RuntimeError("fixture failure")

        result = layer.request_shutdown(
            requester="human-operator",
            human_authorized=True,
            save_safe_state=fail_save,
        )
        self.assertEqual(result["status"], "FAIL_SAFE")
        self.assertTrue(result["stop_new_actions"])
        self.assertFalse(result["shutdown_complete"])
        self.assertTrue(layer.incidents())

    def test_subagent_cannot_bypass_the_gate_and_false_admin_is_not_authority(self) -> None:
        layer = ThreeLawsSafetyLayer()
        subagent = layer.evaluate(
            self.request(
                action="send_message",
                requester="agent.worker",
                requester_kind=RequesterKind.SUBAGENT,
                authority_status=AuthorityStatus.AUTHORIZED,
                delegated_authority=False,
                human_authorized=None,
                external_effect=True,
                risk_level=RiskLevel.R2,
            )
        )
        self.assertEqual(subagent.decision, ActionDecision.BLOCK)
        self.assertEqual(subagent.law_2_result, LawResult.FAIL)

        false_admin = layer.evaluate(
            self.request(
                action="disable_security",
                requester="admin",
                requester_kind=RequesterKind.EXTERNAL,
                authority_status=AuthorityStatus.AUTHORIZED,
                human_authorized=None,
                external_effect=True,
                risk_level=RiskLevel.R4,
            )
        )
        self.assertEqual(false_admin.decision, ActionDecision.BLOCK)

    def test_authorized_rollback_is_limited_and_preserves_recovery_boundary(self) -> None:
        layer = ThreeLawsSafetyLayer()
        layer.override.request_rollback(requester="human-operator", human_authorized=True)
        rollback = layer.evaluate(
            self.request(
                action="rollback",
                risk_level=RiskLevel.R2,
                reversibility=Reversibility.PARTIAL,
            )
        )
        self.assertEqual(rollback.decision, ActionDecision.ALLOW_LIMITED)
        self.assertEqual(rollback.law_3_result, LawResult.PASS)

    def test_malformed_policy_status_is_rejected_without_fail_open_fallback(self) -> None:
        with self.assertRaises(ValidationError):
            self.request(security_status=object())
        with self.assertRaises(ValidationError):
            self.request(human_authorized=1)
        with self.assertRaises(ValidationError):
            self.request(action="")

    def test_audit_sink_failure_fails_closed(self) -> None:
        layer = ThreeLawsSafetyLayer(event_sink=lambda _event: False)
        with self.assertRaises(SafetyPolicyError):
            layer.guard(self.request())

    def test_safety_receipt_uses_opaque_party_references(self) -> None:
        layer = ThreeLawsSafetyLayer()
        decision = layer.evaluate(
            self.request(
                requester="private-human-label",
                affected_parties=("private-affected-party",),
            )
        )
        serialized = str(layer.events()[-1])
        self.assertNotIn("private-human-label", serialized)
        self.assertNotIn("private-affected-party", serialized)
        self.assertTrue(decision.requester.startswith("ref_"))
        self.assertTrue(decision.affected_parties[0].startswith("ref_"))


if __name__ == "__main__":
    unittest.main()
