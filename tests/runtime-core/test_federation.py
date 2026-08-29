from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from omega.adapters.federation import (  # noqa: E402
    FederatedComponentSpec,
    OmegaFederatedComponentAdapter,
    build_default_federation_specs,
)
from omega.runtime import HERMESOmegaRuntime  # noqa: E402


class FederationAdapterTests(unittest.TestCase):
    def make_runtime(self):
        directory = tempfile.TemporaryDirectory()
        runtime = HERMESOmegaRuntime(str(Path(directory.name) / "omega.db"))
        runtime.boot()
        self.addCleanup(directory.cleanup)
        return runtime

    def test_default_specs_cover_active_mcp_and_plugins(self):
        ids = {spec.component_id for spec in build_default_federation_specs()}
        self.assertEqual(
            ids,
            {
                "mcp.gbrain",
                "mcp.haesd-oracle",
                "mcp.n8n",
                "mcp.omega-agent-reach",
                "plugin.email-platform",
                "plugin.email-secure-hostinger",
                "plugin.hermes-omega",
                "plugin.raft-platform",
                "plugin.security-guidance",
            },
        )

    def test_federated_adapter_registers_metadata_and_blocks_external_execute(self):
        runtime = self.make_runtime()
        spec = FederatedComponentSpec(
            component_id="mcp.test",
            name="Test MCP",
            kind="mcp",
            source="test",
            status="ACTIVE_READ_ONLY_VERIFIED",
            declared_capabilities=("read", "status", "write"),
            safe_capabilities=("status",),
            blocked_capabilities=("write",),
            effect_class="read_only",
            evidence=("fixture",),
        )
        adapter = OmegaFederatedComponentAdapter(runtime, spec)
        initialized = adapter.initialize()
        self.assertEqual(initialized["status"], "READY")
        registered = runtime.registries["capabilities"].get("mcp.test")
        self.assertEqual(registered["status"], "ACTIVE_READ_ONLY_VERIFIED")
        self.assertEqual(registered["safe_capabilities"], ["status"])
        blocked = adapter.execute(action="write")
        self.assertEqual(blocked["status"], "BLOCKED_EXTERNAL_BOUNDARY")
        self.assertEqual(adapter.health()["effect_class"], "read_only")

    def test_container_initializes_default_federation_without_external_execution(self):
        runtime = self.make_runtime()
        from omega.adapters.container import OmegaAdapterContainer

        container = OmegaAdapterContainer(runtime)
        results = container.initialize_local()
        self.assertEqual(len(results["federation"]), 9)
        registered = runtime.registries["capabilities"].list()
        self.assertEqual(len([row for row in registered if row["item_id"].startswith("mcp.") or row["item_id"].startswith("plugin.")]), 9)
        self.assertFalse(any(row.get("external_execution") for row in registered))

    def test_native_effect_capabilities_are_not_claimed_safe(self):
        specs = {spec.component_id: spec for spec in build_default_federation_specs()}
        gbrain = specs["mcp.gbrain"]
        raft = specs["plugin.raft-platform"]
        self.assertIn("remember", gbrain.blocked_capabilities)
        self.assertIn("forget", gbrain.blocked_capabilities)
        self.assertIn("synthesize", gbrain.blocked_capabilities)
        self.assertIn("NATIVE_WRITE_SURFACE", gbrain.status)
        self.assertEqual(raft.safe_capabilities, ())
        self.assertIn("loopback_wake_hint", raft.blocked_capabilities)

    def test_spec_rejects_overlap_between_safe_and_blocked_capabilities(self):
        with self.assertRaises(ValueError):
            FederatedComponentSpec(
                component_id="bad",
                name="Bad",
                kind="plugin",
                source="test",
                status="INVALID",
                declared_capabilities=("x",),
                safe_capabilities=("x",),
                blocked_capabilities=("x",),
                effect_class="unknown",
                evidence=(),
            )


if __name__ == "__main__":
    unittest.main()
