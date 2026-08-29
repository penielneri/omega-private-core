#!/usr/bin/env python3
"""Create a closed SHA-256 manifest for the Agent Reach Omega slice."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "artifacts" / "agent_reach_integration" / "HERMES_AGENT_REACH_INTEGRATION_MANIFEST.sha256.json"
FILES = (
    "artifacts/agent_reach_integration/HERMES_AGENT_REACH_ACTIVE_INTEGRATION.json",
    "artifacts/agent_reach_integration/HERMES_AGENT_REACH_FINAL_VALIDATION.json",
    "artifacts/agent_reach_integration/HERMES_AGENT_REACH_LIVE_SMOKE.json",
    "artifacts/agent_reach_integration/HERMES_AGENT_REACH_SEMANTIC_FIDELITY.json",
    "artifacts/agent_reach_integration/HERMES_AGENT_REACH_UPSTREAM_RESEARCH_001.json",
    "artifacts/agent_reach_integration/HERMES_AGENT_REACH_UPSTREAM_TEST_RESULT.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_EXTERNAL_SMOKE_INVALID_001.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_FEDERATION_AUDIT_001.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_FEDERATION_INVENTORY_001.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_FEDERATION_INVENTORY_INVALID_001.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_FEDERATION_TDD_RED_001.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_PLUGIN_TEST_ENV_INVALID_001.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_FINAL_INTEGRITY_CHECK_INVALID_001.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_MCP_MANIFEST_STALE_001.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_PLUGIN_BRIDGE_LIVE.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_SEMANTIC_REPORT_INVALID_001.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_SEMANTIC_HOLDOUT_001.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_SEMANTIC_HOLDOUT_INVALID_001.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_SEMANTIC_HOLDOUT_INVALID_002.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_SEMANTIC_HOLDOUT_PREFLIGHT_INVALID_001.json",
    "artifacts/agent_reach_integration/HERMES_OMEGA_SEMANTIC_HOLDOUT_WRONG_ROOT_001.json",
    "integrations/agent_reach_mcp/RELEASE-MANIFEST.json",
    "integrations/agent_reach_mcp/omega_federation_catalog.json",
    "integrations/agent_reach_mcp/semantic_holdout.py",
    "integrations/agent_reach_mcp/semantic_holdout_inputs_v1.json",
    "integrations/agent_reach_mcp/tests/test_semantic_holdout.py",
    "scripts/agent_reach_integration_smoke.py",
    "scripts/create_agent_reach_manifest.py",
    "scripts/create_omega_federation_catalog.py",
    "scripts/omega_federation_inventory.py",
    "scripts/omega_plugin_bridge_live_smoke.py",
    "src/omega/adapters/__init__.py",
    "src/omega/adapters/agent_reach.py",
    "src/omega/adapters/container.py",
    "src/omega/adapters/federation.py",
    "src/omega/adapters/plugin_bridge.py",
    "tests/test_adapters.py",
    "tests/test_agent_reach_adapter.py",
    "tests/test_federation.py",
)


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def main() -> int:
    entries = []
    for relative in sorted(FILES):
        path = ROOT / relative
        if not path.is_file():
            raise SystemExit(f"manifest input missing: {relative}")
        entries.append(
            {
                "path": relative,
                "bytes": path.stat().st_size,
                "sha256": digest(path),
            }
        )

    manifest = {
        "manifest_version": "1",
        "status": "CLOSED_LOCAL_SLICE",
        "scope": "Canonical Omega federated integration: runtime adapters, native MCP/plugin boundary catalogue, active Agent Reach release and evidence",
        "source": {
            "url": "https://github.com/Panniantong/agent-reach",
            "version": "1.5.0",
            "commit": "06c202b03400a7d31886bf4399213706da1a0324",
            "license": "MIT",
        },
        "entries": entries,
        "excluded": [
            "this manifest itself",
            "docs/agent-reach-integration.md and docs/omega-component-boundary.md (narrative reports)",
            "plugin source is covered by its own plugin release manifest",
            "generated Python caches and temporary SQLite sidecars",
        ],
        "non_claims": [
            "The manifest proves file integrity, not semantic correctness or production readiness.",
            "The upstream source remains external and unmodified.",
        ],
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "manifest": str(OUTPUT), "entries": len(entries)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
