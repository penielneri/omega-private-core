#!/usr/bin/env python3
"""Sanitized inventory of active Hermes MCPs/plugins for Omega federation."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None
    for site_packages in sorted(Path("${HERMES_INSTALL_ROOT}/.venv/lib").glob("python*/site-packages")):
        if str(site_packages) not in sys.path:
            sys.path.insert(0, str(site_packages))
    try:
        import yaml
    except ImportError:
        yaml = None


HERMES_HOME = Path("/opt/data")
CONFIG = HERMES_HOME / "config.yaml"
OUT = HERMES_HOME / "hermes-omega-runtime/artifacts/agent_reach_integration/HERMES_OMEGA_FEDERATION_INVENTORY_001.json"
SECRET_KEY_MARKERS = ("key", "token", "secret", "password", "cookie", "auth", "credential", "proxy")


def sha256(path: Path) -> str | None:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except (OSError, PermissionError):
        return None


def sanitized_config() -> dict[str, Any]:
    if yaml is None:
        return {"parser": "yaml-unavailable"}
    payload = yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}
    result: dict[str, Any] = {"mcp_servers": {}, "plugins": {}}
    for name, entry in (payload.get("mcp_servers") or {}).items():
        if not isinstance(entry, dict):
            result["mcp_servers"][name] = {"shape": type(entry).__name__}
            continue
        env = entry.get("env") or {}
        result["mcp_servers"][name] = {
            "command": entry.get("command"),
            "args": [str(arg) for arg in entry.get("args", [])],
            "enabled": entry.get("enabled", True),
            "connect_timeout": entry.get("connect_timeout"),
            "env_keys": sorted(str(key) for key in env),
            "secret_env_keys": sorted(
                str(key) for key in env if any(marker in str(key).casefold() for marker in SECRET_KEY_MARKERS)
            ),
            "tool_selection_shape": type(entry.get("tools")).__name__ if "tools" in entry else None,
            "tool_selection_include": list((entry.get("tools") or {}).get("include", [])) if isinstance(entry.get("tools"), dict) else [],
            "tool_selection_exclude": list((entry.get("tools") or {}).get("exclude", [])) if isinstance(entry.get("tools"), dict) else [],
        }
    plugins = payload.get("plugins") or {}
    result["plugins"] = {
        "enabled": list(plugins.get("enabled", [])) if isinstance(plugins, dict) else [],
        "disabled": list(plugins.get("disabled", [])) if isinstance(plugins, dict) else [],
        "configured_names": sorted(plugins.get("entries", {}).keys()) if isinstance(plugins, dict) and isinstance(plugins.get("entries"), dict) else [],
    }
    return result


def path_info(path_value: str | None) -> dict[str, Any]:
    if not path_value:
        return {"path": path_value, "exists": False}
    path = Path(path_value).expanduser()
    data: dict[str, Any] = {
        "path": str(path),
        "exists": path.exists(),
        "is_symlink": path.is_symlink() if path.exists() else False,
    }
    if path.exists():
        try:
            resolved = path.resolve()
            data["resolved_path"] = str(resolved)
            data["resolved_exists"] = resolved.exists()
            if resolved.is_file():
                data["resolved_mode"] = oct(resolved.stat().st_mode & 0o777)
                data["resolved_bytes"] = resolved.stat().st_size
                data["resolved_sha256"] = sha256(resolved)
        except OSError:
            data["resolve_error"] = True
    if path.exists() and not path.is_symlink():
        try:
            data.update({"mode": oct(path.stat().st_mode & 0o777), "bytes": path.stat().st_size if path.is_file() else None, "sha256": sha256(path) if path.is_file() else None})
        except OSError:
            data["stat_error"] = True
    return data


def active_plugins(*, user_only: bool = False) -> dict[str, Any]:
    command = ["hermes", "plugins", "list", "--enabled", "--json"]
    if user_only:
        command.insert(4, "--user")
    completed = subprocess.run(command, capture_output=True, text=True, check=False, timeout=60)
    try:
        listing = json.loads(completed.stdout)
    except json.JSONDecodeError:
        listing = {"parse_status": "FAILED", "stdout_prefix": completed.stdout[:500], "stderr_prefix": completed.stderr[:500]}
    return {"command": command, "exit_code": completed.returncode, "listing": listing}


def active_user_plugins() -> dict[str, Any]:
    return active_plugins(user_only=True)


def plugin_inventory() -> dict[str, Any]:
    root = HERMES_HOME / "plugins"
    result: dict[str, Any] = {}
    for name in ("email-secure-hostinger", "hermes-omega"):
        path = root / name
        files = []
        if path.is_dir():
            for item in sorted(path.iterdir()):
                if item.name in {"__pycache__", ".pytest_cache"}:
                    continue
                files.append({"name": item.name, "is_dir": item.is_dir(), "is_symlink": item.is_symlink(), "sha256": sha256(item) if item.is_file() and not item.is_symlink() else None})
        result[name] = {"root": str(path), "exists": path.is_dir(), "files": files}
    return result


def main() -> int:
    config = sanitized_config()
    mcp = config.get("mcp_servers", {})
    for name, entry in mcp.items():
        if isinstance(entry, dict):
            entry["command_info"] = path_info(entry.get("command"))
            entry["arg_path_info"] = [path_info(arg) for arg in entry.get("args", []) if isinstance(arg, str) and (arg.startswith("/") or arg.endswith(".py"))]
    report = {
        "status": "PASS_LOCAL_INVENTORY",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "profile": "default",
        "config_path": str(CONFIG),
        "config_sha256": sha256(CONFIG),
        "mcp": mcp,
        "active_plugins": active_plugins(),
        "active_user_plugins": active_user_plugins(),
        "plugin_files": plugin_inventory(),
        "known_runtime_paths": {
            "omega_runtime": path_info("${OMEGA_SOURCE_ROOT}"),
            "agent_reach_upstream": path_info("/opt/data/agent-reach"),
            "plugin_state": path_info("${HERMES_HOME}/hermes-omega-plugin-state"),
            "n8n_install": path_info("/opt/data/mcp-installs/n8n"),
        },
        "secrets_policy": {
            "values_emitted": False,
            "env_values_emitted": False,
            "message_bodies_emitted": False,
        },
        "non_claims": [
            "Inventory proves configuration/path presence only, not semantic capability or safe external effects.",
            "Active plugin listing does not prove every hook was invoked.",
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "artifact": str(OUT), "mcp_names": sorted(mcp), "config_sha256": report["config_sha256"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
