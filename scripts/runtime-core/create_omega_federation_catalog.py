#!/usr/bin/env python3
"""Generate the bounded, secret-free Omega federation catalogue."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from omega.adapters.federation import build_default_federation_specs


ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "artifacts/agent_reach_integration/HERMES_OMEGA_FEDERATION_INVENTORY_001.json"
OUT = ROOT / "integrations/agent_reach_mcp/omega_federation_catalog.json"
EMAIL_PLUGIN_MANIFEST = Path("/opt/data/plugins/email-secure-hostinger/RELEASE-MANIFEST.json")

OBSERVATIONS = {
    "mcp.gbrain": {
        "observed_status": "PASS_READ_ONLY_EXISTING_PROCESS_WITH_NATIVE_WRITES_EXPOSED",
        "observed_operations": ["recall"],
        "probe": "live recall succeeded; native remember/forget/synthesize remain exposed and second stdio instance is blocked by singleton database lock",
    },
    "mcp.haesd-oracle": {
        "observed_status": "PASS_READ_ONLY",
        "observed_operations": ["oracle_health", "oracle_current_evidence"],
        "probe": "health/evidence returned valid manifest and 7/7 local structural tests",
    },
    "mcp.n8n": {
        "observed_status": "BLOCKED_EXTERNAL_404",
        "observed_operations": ["health", "list_workflows", "recent_failures"],
        "probe": "configured API returned 404 on root, healthz, health, api/v1/workflows, and rest/workflows",
    },
    "mcp.omega-agent-reach": {
        "observed_status": "PASS_READ_ONLY",
        "observed_operations": ["agent_reach_status", "agent_reach_read_url", "agent_reach_search", "omega_federation_status"],
        "probe": "MCP discovery and external read-only smoke passed",
    },
    "plugin.email-platform": {
        "observed_status": "DISABLED_OPERATOR_SELECTED",
        "observed_operations": [],
        "probe": "bundled email platform disabled through supported Hermes plugin command; retained for rollback, no IMAP/SMTP action performed",
    },
    "plugin.email-secure-hostinger": {
        "observed_status": "PASS_PLUGIN_DOCTOR_EXTERNAL_EFFECT_NOT_PROBED",
        "observed_operations": [],
        "probe": "user plugin doctor, profile-scope tests, and 7-entry release manifest passed; no IMAP/SMTP connection or send performed",
    },
    "plugin.hermes-omega": {
        "observed_status": "PASS_METADATA_ONLY",
        "observed_operations": ["bounded_observe", "metadata_digest"],
        "probe": "live observer bridge and bounded state permissions passed",
    },
    "plugin.raft-platform": {
        "observed_status": "PASS_PLUGIN_DOCTOR_EXTERNAL_EFFECT_NOT_PROBED",
        "observed_operations": [],
        "probe": "bundled plugin doctor passed with hook-declaration warnings; no wake, read, send, or loopback transport action performed",
    },
    "plugin.security-guidance": {
        "observed_status": "PASS_PLUGIN_DOCTOR_LOCAL_HOOK_WITH_WARNINGS",
        "observed_operations": [],
        "probe": "bundled plugin doctor passed with hook-declaration warnings; no warning-hook mutation test performed",
    },
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    active_mcp_names = {
        name for name, entry in (inventory.get("mcp") or {}).items()
        if isinstance(entry, dict) and entry.get("enabled", True)
    }
    active_plugin_names = {
        item.get("name")
        for item in (inventory.get("active_plugins", {}).get("listing", []) or [])
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    }
    components = []
    for spec in build_default_federation_specs():
        row = asdict(spec)
        row["declared_capabilities"] = list(spec.declared_capabilities)
        row["safe_capabilities"] = list(spec.safe_capabilities)
        row["blocked_capabilities"] = list(spec.blocked_capabilities)
        row["evidence"] = list(spec.evidence)
        row["notes"] = list(spec.notes)
        native_name = spec.component_id.split(".", 1)[1]
        row["active"] = native_name in (active_mcp_names if spec.kind == "mcp" else active_plugin_names)
        observation = dict(OBSERVATIONS[spec.component_id])
        if spec.component_id == "mcp.gbrain":
            configured_include = set(
                (inventory.get("mcp", {}).get("gbrain", {}) or {}).get(
                    "tool_selection_include", []
                )
            )
            read_only_tools = {"recall", "entity", "context_pack", "delta"}
            if configured_include == read_only_tools:
                observation["observed_status"] = "CONFIGURED_READ_ONLY_FILTER_PENDING_RESTART"
                observation["configured_read_only_tools"] = sorted(configured_include)
                observation["native_filter_effective"] = False
                observation["probe"] = "read-only include filter is configured; current dashboard/gateway processes require restart before effective-tool verification"
        if spec.component_id == "plugin.email-secure-hostinger":
            observation["release_manifest_sha256"] = sha256(EMAIL_PLUGIN_MANIFEST)
        if not row["active"] and spec.component_id in {"plugin.email-platform", "plugin.raft-platform"}:
            row["status"] = "DISABLED_OPERATOR_SELECTED"
            observation["observed_status"] = "DISABLED_OPERATOR_SELECTED"
        row["observation"] = observation
        components.append(row)
    active_components = [row for row in components if row["active"]]
    report = {
        "schema_version": 1,
        "catalog_id": "HERMES-OMEGA-FEDERATION-001",
        "status": "PASS_LOCAL_CATALOG_WITH_EXPLICIT_BLOCKERS",
        "observed_at": inventory.get("observed_at", datetime.now(timezone.utc).isoformat()),
        "profile": inventory.get("profile", "default"),
        "scope": "active MCPs and plugins plus disabled rollback records registered at the Omega control-plane boundary",
        "source_inventory": {
            "path": "artifacts/agent_reach_integration/HERMES_OMEGA_FEDERATION_INVENTORY_001.json",
            "sha256": sha256(INVENTORY),
        },
        "components": components,
        "active_component_count": len(active_components),
        "active_mcp_count": sum(row["active"] and row["kind"] == "mcp" for row in components),
        "active_plugin_count": sum(row["active"] and row["kind"] == "plugin" for row in components),
        "disabled_rollback_record_count": len(components) - len(active_components),
        "operator_decisions_required": [
            "provide or repair the n8n base URL before enabling n8n API reads",
            "apply the new federation tool and native gbrain/Raft gates to the current gateway through authenticated restart",
            "verify one-profile-per-process behavior in the live Hermes loader",
        ],
        "safety": {
            "catalog_external_execution": False,
            "catalog_external_write_scope": [],
            "native_components_stay_at_hermes_boundary": True,
            "credential_values_emitted": False,
            "credential_values_propagated": False,
            "mutating_native_operations_promoted": False,
        },
        "non_claims": [
            "Catalogue registration is not a proxy for semantic quality or production readiness.",
            "A configured component is not necessarily operational; each observation retains its own status.",
            "A read-only Omega boundary does not remove native external effects from email, Raft, or n8n.",
        ],
    }
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "artifact": str(OUT), "components": len(components)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
