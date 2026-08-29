#!/usr/bin/env python3
"""Run a bounded real Agent Reach doctor through the Omega adapter."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from omega.adapters import OmegaAdapterContainer  # noqa: E402
from omega.runtime import HERMESOmegaRuntime  # noqa: E402


AGENT_REACH_ROOT = Path(
    os.environ.get("AGENT_REACH_ROOT", "/opt/data/agent-reach")
).expanduser().absolute()
AGENT_REACH_PYTHON = Path(
    os.environ.get("AGENT_REACH_PYTHON", sys.executable)
).expanduser().absolute()
SOURCE_VERSION = "1.5.0"
SOURCE_COMMIT = "06c202b03400a7d31886bf4399213706da1a0324"
ARTIFACT_DIR = ROOT / "artifacts" / "agent_reach_integration"
RESULT_PATH = ARTIFACT_DIR / "HERMES_AGENT_REACH_LIVE_SMOKE.json"


def _normalize_isolated_paths(value, home: str):
    if isinstance(value, str):
        return value.replace(home, "$HOME")
    if isinstance(value, list):
        return [_normalize_isolated_paths(item, home) for item in value]
    if isinstance(value, dict):
        return {key: _normalize_isolated_paths(item, home) for key, item in value.items()}
    return value


def main() -> int:
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    db_path = ARTIFACT_DIR / "live_smoke.sqlite3"
    for path in (db_path, Path(f"{db_path}-wal"), Path(f"{db_path}-shm")):
        path.unlink(missing_ok=True)

    original_env = os.environ.copy()
    try:
        with tempfile.TemporaryDirectory(prefix="omega-agent-reach-home-") as home:
            os.environ["HOME"] = home
            os.environ.pop("XDG_CONFIG_HOME", None)
            os.environ["AGENT_REACH_ROOT"] = str(AGENT_REACH_ROOT)
            os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
            os.environ["PATH"] = f"{AGENT_REACH_PYTHON.parent}:{original_env.get('PATH', '')}"

            runtime = HERMESOmegaRuntime(str(db_path))
            runtime.boot()
            container = OmegaAdapterContainer(
                runtime,
                agent_reach_command=(
                    str(AGENT_REACH_PYTHON),
                    "-m",
                    "agent_reach.cli",
                    "doctor",
                    "--json",
                ),
                agent_reach_root=str(AGENT_REACH_ROOT),
                agent_reach_source_version=SOURCE_VERSION,
                agent_reach_source_commit=SOURCE_COMMIT,
            )
            initialization = container.initialize_local()
            result = container.agent_reach.doctor(authority="READ")
            health = _normalize_isolated_paths(container.agent_reach.health(), home)
            selected = {
                name: container.agent_reach.select_backend(name)
                for name in sorted(result.get("channels", {}))
            }
            selected = _normalize_isolated_paths(selected, home)
            events = runtime.events.query()

            statuses = {
                name: {
                    "status": record.get("status"),
                    "active_backend": record.get("active_backend"),
                }
                for name, record in result.get("channels", {}).items()
            }
            summary = {
                "status": (
                    "PASS_LOCAL"
                    if result.get("status") == "PASS_LOCAL"
                    and result.get("channel_count") == 15
                    else "FAILED"
                ),
                "source": {
                    "url": "https://github.com/Panniantong/agent-reach",
                    "root": str(AGENT_REACH_ROOT),
                    "python": str(AGENT_REACH_PYTHON),
                    "version": SOURCE_VERSION,
                    "commit": SOURCE_COMMIT,
                    "license": "MIT",
                },
                "initialization": initialization.get("capability.agent-reach"),
                "doctor_status": result.get("status"),
                "channel_count": result.get("channel_count", 0),
                "ok_channels": result.get("ok_channels", 0),
                "channel_statuses": statuses,
                "backend_selection": selected,
                "health_after": health,
                "event_types": sorted({event["event_type"] for event in events}),
                "resource_usage": {
                    "tool_calls": runtime.resources.snapshot()["tool_calls"],
                    "model_calls": runtime.resources.snapshot()["model_calls"],
                },
                "non_claims": [
                    "This validates the bounded doctor bridge against the pinned local checkout only.",
                    "It does not validate semantic correctness of any upstream channel.",
                    "The smoke used an empty temporary HOME and passed no cookie or token environment variables.",
                    "It does not activate installation, external writes, or live Hermes integration.",
                ],
            }
    finally:
        os.environ.clear()
        os.environ.update(original_env)

    RESULT_PATH.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": summary["status"], "channel_count": summary["channel_count"], "ok_channels": summary["ok_channels"], "result": str(RESULT_PATH)}, ensure_ascii=False))
    return 0 if summary["status"] == "PASS_LOCAL" else 2


if __name__ == "__main__":
    raise SystemExit(main())
