from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from omega.adapters.agent_reach import AgentReachCapabilityAdapter
from omega.adapters.container import OmegaAdapterContainer
from omega.adapters.plugin_bridge import HermesOmegaPluginBridge
from omega.errors import PermissionError
from omega.runtime import HERMESOmegaRuntime


class AgentReachAdapterTests(unittest.TestCase):
    def make_runtime(self):
        directory = tempfile.TemporaryDirectory()
        runtime = HERMESOmegaRuntime(Path(directory.name) / "omega.db")
        runtime.boot()
        self.addCleanup(directory.cleanup)
        return runtime

    @staticmethod
    def report_payload():
        return {
            "web": {
                "status": "ok",
                "name": "Any web",
                "message": "read https://example.test/a?token=redacted",
                "tier": 0,
                "backends": ["Jina Reader"],
                "active_backend": "Jina Reader",
            },
            "twitter": {
                "status": "warn",
                "name": "Twitter/X",
                "message": "credentials are configured",
                "tier": 1,
                "backends": ["twitter-cli", "OpenCLI"],
                "active_backend": None,
                "diagnostic": {"api_token": "must-not-leak"},
            },
        }

    def test_container_registers_agent_reach_without_running_external_code(self):
        runtime = self.make_runtime()
        container = OmegaAdapterContainer(runtime)
        self.assertIn("capability.agent-reach", container.adapters)
        self.assertIn("live.hermes-omega-plugin-bridge", container.adapters)
        with patch.object(container.agent_reach, "doctor", side_effect=AssertionError("doctor ran")):
            initialized = container.initialize_local()
        self.assertIn("capability.agent-reach", initialized)
        self.assertIn("live.hermes-omega-plugin-bridge", initialized)
        self.assertEqual(initialized["capability.agent-reach"]["status"], "READY")
        item = runtime.registries["capabilities"].get("internet.agent-reach")
        self.assertEqual(item["integration"], "READ_ONLY_DOCTOR_BRIDGE")

    def test_plugin_bridge_default_state_is_separate_from_omega_source_tree(self):
        runtime = self.make_runtime()
        bridge = HermesOmegaPluginBridge(runtime)
        self.assertEqual(
            bridge.source_db,
            Path("${HERMES_HOME}/hermes-omega-plugin-state/runtime.sqlite3").resolve(),
        )
        self.assertNotEqual(bridge.source_db.parent, Path("${OMEGA_SOURCE_ROOT}").resolve())

    def test_container_forwards_explicit_agent_reach_runtime(self):
        runtime = self.make_runtime()
        source_root = tempfile.TemporaryDirectory()
        self.addCleanup(source_root.cleanup)
        container = OmegaAdapterContainer(
            runtime,
            agent_reach_command=("/venv/bin/python", "-m", "agent_reach.cli", "doctor", "--json"),
            agent_reach_root=source_root.name,
            agent_reach_source_version="1.5.0",
            agent_reach_source_commit="commit-1",
        )
        self.assertEqual(
            container.agent_reach._resolve_command()[0],
            (["/venv/bin/python", "-m", "agent_reach.cli", "doctor", "--json"], str(Path(source_root.name).absolute())),
        )
        self.assertEqual(container.agent_reach.describe()["source_commit"], "commit-1")

    def test_health_is_local_and_does_not_execute_command(self):
        runtime = self.make_runtime()
        adapter = AgentReachCapabilityAdapter(
            runtime,
            command=("agent-reach", "doctor", "--json"),
            runner=lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("ran")),
        )
        health = adapter.health()
        self.assertEqual(health["status"], "AVAILABLE_NOT_PROBED")
        self.assertEqual(health["last_probe"], "NOT_RUN")

    def test_doctor_is_bounded_read_only_and_redacts_output(self):
        runtime = self.make_runtime()
        calls = []

        def fake_runner(argv, **kwargs):
            calls.append((argv, kwargs))
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps(self.report_payload()),
                stderr="",
            )

        adapter = AgentReachCapabilityAdapter(
            runtime,
            command=("agent-reach", "doctor", "--json"),
            source_version="1.5.0",
            source_commit="06c202b03400a7d31886bf4399213706da1a0324",
            runner=fake_runner,
        )
        with patch.dict(
            os.environ,
            {"API_TOKEN": "placeholder", "HTTP_PROXY": "http://proxy.example.test:8080"},
            clear=False,
        ):
            result = adapter.doctor()

        self.assertEqual(result["status"], "PASS_LOCAL")
        self.assertEqual(result["channel_count"], 2)
        self.assertEqual(result["ok_channels"], 1)
        self.assertEqual(result["channels"]["web"]["active_backend"], "Jina Reader")
        serialized = json.dumps(result, ensure_ascii=False)
        for secret in ("redacted", "placeholder", "must-not-leak", "proxy.example.test"):
            self.assertNotIn(secret, serialized)
        self.assertEqual(len(calls), 1)
        argv, kwargs = calls[0]
        self.assertEqual(argv, ["agent-reach", "doctor", "--json"])
        self.assertFalse(kwargs["shell"])
        self.assertTrue(kwargs["capture_output"])
        self.assertTrue(kwargs["text"])
        self.assertNotIn("API_TOKEN", kwargs["env"])
        self.assertNotIn("HTTP_PROXY", kwargs["env"])
        event_types = {event["event_type"] for event in runtime.events.query()}
        self.assertIn("AGENT_REACH_DOCTOR_STARTED", event_types)
        self.assertIn("AGENT_REACH_DOCTOR_COMPLETED", event_types)

    def test_malformed_doctor_output_fails_closed(self):
        runtime = self.make_runtime()
        adapter = AgentReachCapabilityAdapter(
            runtime,
            command=("agent-reach", "doctor", "--json"),
            runner=lambda *_args, **_kwargs: SimpleNamespace(
                returncode=0,
                stdout="not-json",
                stderr="",
            ),
        )
        result = adapter.doctor()
        self.assertEqual(result["status"], "INVALID_OUTPUT")
        self.assertEqual(result["channels"], {})
        self.assertEqual(adapter.select_backend("web")["status"], "NOT_PROBED")

    def test_select_backend_uses_only_validated_ok_channel(self):
        runtime = self.make_runtime()
        adapter = AgentReachCapabilityAdapter(
            runtime,
            command=("agent-reach", "doctor", "--json"),
            runner=lambda *_args, **_kwargs: SimpleNamespace(
                returncode=0,
                stdout=json.dumps(self.report_payload()),
                stderr="",
            ),
        )
        adapter.doctor()
        self.assertEqual(adapter.select_backend("web")["status"], "SELECTED")
        self.assertEqual(adapter.select_backend("web")["backend"], "Jina Reader")
        self.assertEqual(adapter.select_backend("twitter")["status"], "NOT_READY")
        self.assertEqual(adapter.select_backend("missing")["status"], "UNKNOWN_CHANNEL")

    def test_arbitrary_or_mutating_command_is_rejected(self):
        runtime = self.make_runtime()
        calls = []

        def fake_runner(*args, **kwargs):
            calls.append((args, kwargs))
            return SimpleNamespace(returncode=0, stdout="{}", stderr="")

        for command in (
            ("/bin/echo", "doctor", "--json"),
            ("/opt/python-malicious", "-m", "agent_reach.cli", "doctor", "--json"),
            ("agent-reach", "install", "--system"),
        ):
            adapter = AgentReachCapabilityAdapter(runtime, command=command, runner=fake_runner)
            result = adapter.doctor()
            self.assertEqual(result["status"], "BLOCKED_INVALID_CONFIGURATION")
        self.assertEqual(calls, [])

    def test_external_authority_is_blocked_in_safe_mode(self):
        runtime = self.make_runtime()
        runtime.enter_safe_mode("test")
        adapter = AgentReachCapabilityAdapter(
            runtime,
            command=("agent-reach", "doctor", "--json"),
            runner=lambda *_args, **_kwargs: SimpleNamespace(
                returncode=0,
                stdout=json.dumps(self.report_payload()),
                stderr="",
            ),
        )
        with self.assertRaises(PermissionError):
            adapter.doctor(authority="EXTERNAL_WRITE")


if __name__ == "__main__":
    unittest.main()
