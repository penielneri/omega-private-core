from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .contracts import AdapterBase
from ..errors import PermissionError
from ..safety import ActionRequest, AuthorityStatus, RequesterKind, Reversibility, RiskLevel


@dataclass(frozen=True)
class FederatedComponentSpec:
    """Truthful, read-only description of a native Hermes component."""

    component_id: str
    name: str
    kind: str
    source: str
    status: str
    declared_capabilities: tuple[str, ...]
    safe_capabilities: tuple[str, ...]
    blocked_capabilities: tuple[str, ...]
    effect_class: str
    evidence: tuple[str, ...]
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.component_id or "." not in self.component_id:
            raise ValueError("component_id must be namespaced")
        if not self.name or not self.kind or not self.source or not self.status:
            raise ValueError("component identity and status are required")
        overlap = set(self.safe_capabilities) & set(self.blocked_capabilities)
        if overlap:
            raise ValueError(f"capability cannot be both safe and blocked: {sorted(overlap)}")
        declared = set(self.declared_capabilities)
        if not set(self.safe_capabilities) <= declared:
            raise ValueError("safe capabilities must be declared")
        if not set(self.blocked_capabilities) <= declared:
            raise ValueError("blocked capabilities must be declared")


class OmegaFederatedComponentAdapter(AdapterBase):
    """Register a native MCP/plugin at the Omega control-plane boundary.

    This adapter deliberately does not proxy, spawn, or mutate the external
    component. It provides a local registry record and a fail-closed execute
    boundary so the native component can be audited before any promotion.
    """

    def __init__(self, runtime: Any, spec: FederatedComponentSpec):
        self.runtime = runtime
        self.spec = spec
        self.adapter_id = f"federation.{spec.component_id}"

    def initialize(self) -> dict[str, Any]:
        payload = {
            "name": self.spec.name,
            "kind": self.spec.kind,
            "source": self.spec.source,
            "declared_capabilities": list(self.spec.declared_capabilities),
            "safe_capabilities": list(self.spec.safe_capabilities),
            "blocked_capabilities": list(self.spec.blocked_capabilities),
            "effect_class": self.spec.effect_class,
            "evidence": list(self.spec.evidence),
            "notes": list(self.spec.notes),
            "integration_boundary": "native_hermes_component",
            "external_execution": False,
            "external_write_scope": [],
            "status": self.spec.status,
        }
        self.runtime.registries["capabilities"].register(self.spec.component_id, payload)
        return {"status": "READY", "adapter_id": self.adapter_id, "component_id": self.spec.component_id}

    def health(self) -> dict[str, Any]:
        return {
            "status": self.spec.status,
            "adapter_id": self.adapter_id,
            "component_id": self.spec.component_id,
            "kind": self.spec.kind,
            "effect_class": self.spec.effect_class,
            "safe_capabilities": list(self.spec.safe_capabilities),
            "blocked_capabilities": list(self.spec.blocked_capabilities),
            "evidence": list(self.spec.evidence),
            "external_execution": False,
        }

    def capabilities(self) -> list[str]:
        return list(self.spec.safe_capabilities)

    def execute(self, **kwargs: Any) -> dict[str, Any]:
        action = str(kwargs.get("action", "unspecified"))
        safety_action = f"mcp.{action}" if action else "mcp.unspecified"
        safety_decision = None
        try:
            safety_decision = self.runtime.guard_action(ActionRequest(
                action=safety_action,
                requester=self.spec.component_id,
                requester_kind=RequesterKind.MCP,
                authority_status=AuthorityStatus.AMBIGUOUS,
                risk_level=RiskLevel.R3,
                reversibility=Reversibility.UNKNOWN,
                external_effect=True,
                untrusted_input=True,
            ))
        except PermissionError:
            pass
        return {
            "status": "BLOCKED_EXTERNAL_BOUNDARY",
            "adapter_id": self.adapter_id,
            "component_id": self.spec.component_id,
            "reason": "federated catalog is metadata-only; use the native component after its gate passes",
            "requested_action": action,
            "safety_gate": safety_decision.decision.value if safety_decision is not None else "BLOCKED",
            "external_effects": False,
        }


def build_default_federation_specs() -> tuple[FederatedComponentSpec, ...]:
    """Return the active default-profile MCP/plugin boundary catalogue."""

    return (
        FederatedComponentSpec(
            "mcp.gbrain",
            "GBrain MCP",
            "mcp",
            "/opt/data/home/.bun/bin/gbrain",
            "ACTIVE_EXISTING_PROCESS_NATIVE_WRITE_SURFACE_EXPOSED",
            ("recall", "entity", "context_pack", "delta", "remember", "forget", "synthesize"),
            ("recall", "entity", "context_pack", "delta"),
            ("remember", "forget", "synthesize"),
            "memory_read_write_and_model_call",
            ("live_mcp_recall", "dashboard_owned_stdio_process"),
            ("mcp_test_second_instance_blocked_by_singleton_lock", "native_write_filter_not_applied"),
        ),
        FederatedComponentSpec(
            "mcp.haesd-oracle",
            "HAESD-004 Oracle MCP",
            "mcp",
            "/opt/data/hermes015_overlay/oracle_mcp.py",
            "ACTIVE_READ_ONLY_VERIFIED",
            ("oracle_health", "oracle_validate_artifacts", "oracle_current_evidence"),
            ("oracle_health", "oracle_validate_artifacts", "oracle_current_evidence"),
            (),
            "local_read_only",
            ("hermes_mcp_test", "oracle_health", "oracle_current_evidence"),
            ("runtime_promotion_hold", "synthetic_structural_evidence"),
        ),
        FederatedComponentSpec(
            "mcp.n8n",
            "n8n MCP",
            "mcp",
            "/opt/data/mcp-installs/n8n/server.py",
            "BLOCKED_EXTERNAL_404",
            (
                "health",
                "list_workflows",
                "get_workflow",
                "find_workflows",
                "list_executions",
                "get_execution",
                "recent_failures",
                "export_workflow",
                "activate_workflow",
                "deactivate_workflow",
                "container_logs",
            ),
            (
                "health",
                "list_workflows",
                "get_workflow",
                "find_workflows",
                "list_executions",
                "get_execution",
                "recent_failures",
                "export_workflow",
            ),
            ("activate_workflow", "deactivate_workflow", "container_logs"),
            "external_api_read_write",
            ("hermes_mcp_test", "api_health_404", "read_only_tool_selection"),
            ("base_url_returns_404", "api_key_configured_but_not_proven_valid"),
        ),
        FederatedComponentSpec(
            "mcp.omega-agent-reach",
            "Omega Agent Reach MCP",
            "mcp",
            "${OMEGA_SOURCE_ROOT}/integrations/agent_reach_mcp/server.py",
            "ACTIVE_READ_ONLY_VERIFIED",
            ("agent_reach_status", "agent_reach_read_url", "agent_reach_search", "federation_status"),
            ("agent_reach_status", "agent_reach_read_url", "agent_reach_search", "federation_status"),
            (),
            "bounded_external_read",
            ("hermes_mcp_test", "protocol_smoke", "federation_catalog_smoke", "external_smoke", "v2ex_exa_live_smoke"),
            ("semantic_quality_hold", "authenticated_channels_conditional"),
        ),
        FederatedComponentSpec(
            "plugin.email-platform",
            "Bundled Email Platform",
            "plugin",
            "platforms/email",
            "DISABLED_OPERATOR_SELECTED",
            ("imap_receive", "smtp_send"),
            (),
            ("imap_receive", "smtp_send"),
            "external_messaging_read_write",
            ("plugins_list_enabled", "plugin_show"),
            ("disabled_by_operator_retained_for_rollback",),
        ),
        FederatedComponentSpec(
            "plugin.email-secure-hostinger",
            "User Email Secure Hostinger",
            "plugin",
            "/opt/data/plugins/email-secure-hostinger",
            "ACTIVE_EXTERNAL_EFFECT_GATE",
            ("imap_receive", "smtp_send"),
            (),
            ("imap_receive", "smtp_send"),
            "external_messaging_read_write",
            ("plugins_list_enabled", "plugin_source_audit"),
            ("effective_email_registration_selected", "profile_scoped_secret_reads_tested", "release_manifest_present"),
        ),
        FederatedComponentSpec(
            "plugin.hermes-omega",
            "Hermes Omega Observer Plugin",
            "plugin",
            "/opt/data/plugins/hermes-omega",
            "ACTIVE_METADATA_ONLY_VERIFIED",
            ("bounded_observe", "metadata_digest"),
            ("bounded_observe", "metadata_digest"),
            (),
            "local_metadata_only",
            ("live_plugin_bridge", "bounded_state_permissions"),
            ("no_tools_or_provider_calls" ,),
        ),
        FederatedComponentSpec(
            "plugin.raft-platform",
            "Bundled Raft Platform",
            "plugin",
            "platforms/raft",
            "ACTIVE_EXTERNAL_EFFECT_BOUNDARY",
            ("loopback_wake_hint", "raft_read", "raft_send"),
            (),
            ("loopback_wake_hint", "raft_read", "raft_send"),
            "external_agent_messaging",
            ("plugins_list_enabled", "plugin_show"),
            ("live_transport_not_tested", "wake_is_authenticated_control_trigger"),
        ),
        FederatedComponentSpec(
            "plugin.security-guidance",
            "Bundled Security Guidance",
            "plugin",
            "security-guidance",
            "ACTIVE_LOCAL_HOOK_UNVERIFIED",
            ("file_write_warning",),
            ("file_write_warning",),
            (),
            "local_non_blocking_warning",
            ("plugins_list_enabled", "plugin_show"),
            ("warning_is_non_blocking",),
        ),
    )
