from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "hermes_omega_plugin_test"


def load_plugin() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        PACKAGE,
        PLUGIN_ROOT / "__init__.py",
        submodule_search_locations=[str(PLUGIN_ROOT)],
    )
    if spec is None or spec.loader is None:
        raise ImportError("unable to load plugin package")
    module = importlib.util.module_from_spec(spec)
    sys.modules[PACKAGE] = module
    spec.loader.exec_module(module)
    return module


class FakeContext:
    def __init__(self) -> None:
        self.hooks: dict[str, object] = {}

    @property
    def llm(self):
        raise AssertionError("OMEGA observer must never resolve the LLM facade")

    def register_hook(self, name: str, callback) -> None:
        self.hooks[name] = callback


class OmegaPluginRegistrationTests(unittest.TestCase):
    def test_active_home_prefers_loader_profile_override(self) -> None:
        with tempfile.TemporaryDirectory() as expected_tmp, tempfile.TemporaryDirectory() as environmental_tmp:
            previous = os.environ.get("HERMES_HOME")
            os.environ["HERMES_HOME"] = environmental_tmp
            try:
                fake_constants = SimpleNamespace(get_hermes_home=lambda: expected_tmp)
                with patch.dict(sys.modules, {"hermes_constants": fake_constants}):
                    plugin = load_plugin()
                    self.assertEqual(plugin._active_home(), Path(expected_tmp).resolve())
            finally:
                if previous is None:
                    os.environ.pop("HERMES_HOME", None)
                else:
                    os.environ["HERMES_HOME"] = previous
                module = sys.modules.get(PACKAGE)
                if module is not None and hasattr(module, "shutdown"):
                    module.shutdown()

    def test_registers_observer_hooks_and_creates_no_state_without_policy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.environ.get("HERMES_HOME")
            os.environ["HERMES_HOME"] = tmp
            try:
                plugin = load_plugin()
                context = FakeContext()
                plugin.register(context)

                self.assertEqual(
                    set(context.hooks),
                    {
                        "post_llm_call",
                        "pre_llm_call",
                        "api_request_error",
                        "on_session_end",
                        "on_session_finalize",
                        "on_session_reset",
                    },
                )
                self.assertFalse((Path(tmp) / "hermes-omega-plugin-state").exists())
                self.assertFalse(plugin.runtime().policy.observe_enabled)
            finally:
                if previous is None:
                    os.environ.pop("HERMES_HOME", None)
                else:
                    os.environ["HERMES_HOME"] = previous
                module = sys.modules.get(PACKAGE)
                if module is not None and hasattr(module, "shutdown"):
                    module.shutdown()

    def test_enabled_policy_records_bounded_hash_only_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            state = home / "hermes-omega-plugin-state"
            state.mkdir()
            (state / "policy.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "observe_enabled": True,
                        "persist_enabled": True,
                        "max_events": 2,
                        "max_bytes": 262144,
                    }
                ),
                encoding="utf-8",
            )
            previous = os.environ.get("HERMES_HOME")
            os.environ["HERMES_HOME"] = str(home)
            raw_user = "private user text must never persist"
            raw_assistant = "private assistant text must never persist"
            try:
                plugin = load_plugin()
                context = FakeContext()
                plugin.register(context)
                hook = context.hooks["post_llm_call"]
                hook(
                    session_id="session-1",
                    turn_id="turn-1",
                    user_message=raw_user,
                    assistant_response=raw_assistant,
                    model="gpt-test",
                    platform="test",
                )
                hook(
                    session_id="session-1",
                    turn_id="turn-1",
                    user_message=raw_user,
                    assistant_response=raw_assistant,
                    model="gpt-test",
                    platform="test",
                )
                hook(
                    session_id="session-1",
                    turn_id="turn-2",
                    user_message="another",
                    assistant_response="another response",
                    model="gpt-test",
                    platform="test",
                )
                database = state / "runtime.sqlite3"
                self.assertTrue(database.is_file())
                if os.name != "nt":
                    self.assertEqual(state.stat().st_mode & 0o777, 0o700)
                    self.assertEqual(database.stat().st_mode & 0o777, 0o600)
                with closing(sqlite3.connect(database)) as connection:
                    rows = connection.execute(
                        "SELECT event_type, metadata_json FROM events ORDER BY sequence"
                    ).fetchall()
                self.assertEqual([row[0] for row in rows], ["PLUGIN_REGISTERED", "TURN_OBSERVED"])
                serialized = "\n".join(row[1] for row in rows)
                self.assertNotIn(raw_user, serialized)
                self.assertNotIn(raw_assistant, serialized)
                turn = json.loads(rows[1][1])
                self.assertEqual(turn["user_chars"], len(raw_user))
                self.assertEqual(len(turn["user_sha256"]), 64)
                self.assertEqual(len(turn["assistant_sha256"]), 64)
            finally:
                if previous is None:
                    os.environ.pop("HERMES_HOME", None)
                else:
                    os.environ["HERMES_HOME"] = previous
                module = sys.modules.get(PACKAGE)
                if module is not None and hasattr(module, "shutdown"):
                    module.shutdown()

    def test_retryable_model_error_at_retry_budget_is_terminal(self) -> None:
        module = load_plugin()
        self.assertFalse(
            module._api_error_is_terminal(
                {"retryable": True, "retry_count": 1, "max_retries": 3}
            )
        )
        self.assertTrue(
            module._api_error_is_terminal(
                {"retryable": True, "retry_count": 3, "max_retries": 3}
            )
        )
        self.assertTrue(module._api_error_is_terminal({"retryable": False}))
        module.shutdown()

    def test_invalid_policy_fails_closed_and_limits_are_clamped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.mkdir(exist_ok=True)
            (root / "policy.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "observe_enabled": "yes",
                        "persist_enabled": True,
                        "max_events": 999999,
                        "max_bytes": 999999999,
                    }
                ),
                encoding="utf-8",
            )
            plugin = load_plugin()
            policy_module = sys.modules[f"{PACKAGE}.policy"]
            policy = policy_module.RuntimePolicy.load(root)
            self.assertFalse(policy.observe_enabled)
            self.assertFalse(policy.persist_enabled)

            (root / "policy.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "observe_enabled": True,
                        "persist_enabled": True,
                        "max_events": 999999,
                        "max_bytes": 999999999,
                    }
                ),
                encoding="utf-8",
            )
            policy = policy_module.RuntimePolicy.load(root)
            self.assertEqual(policy.max_events, 4096)
            self.assertEqual(policy.max_bytes, 4 * 1024 * 1024)
            plugin.shutdown()


if __name__ == "__main__":
    unittest.main()
