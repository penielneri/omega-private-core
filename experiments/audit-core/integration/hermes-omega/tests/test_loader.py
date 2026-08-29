from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parents[1]


class OmegaLoaderTruthTableTests(unittest.TestCase):
    def _probe(
        self,
        *,
        enabled: bool,
        disabled: bool = False,
        safe_mode: bool = False,
        active_policy: bool = False,
        fire_hook: bool = False,
    ) -> dict[str, object]:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            destination = home / "plugins" / "hermes-omega"
            shutil.copytree(PLUGIN_ROOT, destination)
            shutil.rmtree(destination / "tests")
            (home / "config.yaml").write_text(
                "plugins:\n"
                f"  enabled: {'[hermes-omega]' if enabled else '[]'}\n"
                f"  disabled: {'[hermes-omega]' if disabled else '[]'}\n",
                encoding="utf-8",
            )
            if active_policy:
                state = home / "hermes-omega-runtime"
                state.mkdir()
                (state / "policy.json").write_text(
                    json.dumps(
                        {
                            "schema_version": 1,
                            "observe_enabled": True,
                            "persist_enabled": True,
                            "max_events": 16,
                            "max_bytes": 65536,
                        }
                    ),
                    encoding="utf-8",
                )
            bundled = home / "bundled-empty"
            bundled.mkdir()
            fire_code = (
                "m.invoke_hook('post_llm_call',session_id='S',turn_id='T',user_message='private-user',assistant_response='private-assistant',model='test',platform='test'); "
                if fire_hook
                else ""
            )
            code = (
                "import json,sqlite3; "
                "from pathlib import Path; "
                "from hermes_cli.plugins import get_plugin_manager; "
                "m=get_plugin_manager(); m.discover_and_load(force=True); "
                + fire_code
                + "p=m._plugins.get('hermes-omega'); "
                "db=Path(r'" + str(home / "hermes-omega-runtime/runtime.sqlite3") + "'); "
                "c=sqlite3.connect(db) if db.exists() else None; "
                "count=c.execute('select count(*) from events').fetchone()[0] if c else 0; "
                "c.close() if c else None; "
                "print(json.dumps({'present':p is not None,'enabled':bool(p and p.enabled),'error':p.error if p else None,'hooks':sorted(m._hooks),'state':db.exists(),'events':count}))"
            )
            env = dict(os.environ)
            env.update(
                {
                    "HERMES_HOME": str(home),
                    "HOME": str(home),
                    "HERMES_BUNDLED_PLUGINS": str(bundled),
                    "PYTHONPATH": "${HERMES_INSTALL_ROOT}",
                    "PYTHONDONTWRITEBYTECODE": "1",
                }
            )
            if safe_mode:
                env["HERMES_SAFE_MODE"] = "1"
            result = subprocess.run(
                [sys.executable, "-c", code],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

    def test_absent_allowlist_is_discovered_but_not_loaded(self) -> None:
        result = self._probe(enabled=False)
        self.assertTrue(result["present"])
        self.assertFalse(result["enabled"])
        self.assertEqual(result["hooks"], [])
        self.assertFalse(result["state"])

    def test_allowlist_loads_three_hooks_but_no_state_without_policy(self) -> None:
        result = self._probe(enabled=True)
        self.assertTrue(result["enabled"])
        self.assertEqual(
            result["hooks"],
            ["on_session_finalize", "on_session_reset", "post_llm_call"],
        )
        self.assertFalse(result["state"])

    def test_denylist_overrides_allowlist(self) -> None:
        result = self._probe(enabled=True, disabled=True)
        self.assertFalse(result["enabled"])
        self.assertEqual(result["hooks"], [])

    def test_safe_mode_skips_discovery(self) -> None:
        result = self._probe(enabled=True, safe_mode=True)
        self.assertFalse(result["present"])
        self.assertEqual(result["hooks"], [])

    def test_active_policy_records_registration_in_native_loader_process(self) -> None:
        result = self._probe(enabled=True, active_policy=True, fire_hook=True)
        self.assertTrue(result["enabled"])
        self.assertTrue(result["state"])
        self.assertEqual(result["events"], 2)


if __name__ == "__main__":
    unittest.main()
