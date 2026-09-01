from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from ..errors import PermissionError, ValidationError
from ..sanitize import sanitize_json
from ..safety import ActionRequest, AuthorityStatus, RequesterKind, Reversibility, RiskLevel
from .contracts import AdapterBase


_SOURCE_URL = "https://github.com/Panniantong/agent-reach"
_ALLOWED_DOCTOR_STATUSES = {"ok", "warn", "off", "error"}
_MAX_DOCTOR_OUTPUT_CHARS = 2 * 1024 * 1024
_DEFAULT_TIMEOUT_SECONDS = 30
_MAX_TIMEOUT_SECONDS = 60
_SAFE_ENV_KEYS = {
    "APPDATA",
    "COMSPEC",
    "HOME",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "LOCALAPPDATA",
    "PATH",
    "PATHEXT",
    "PYTHONIOENCODING",
    "PYTHONUTF8",
    "PYTHONDONTWRITEBYTECODE",
    "SYSTEMROOT",
    "TEMP",
    "TMP",
    "TMPDIR",
    "USERPROFILE",
    "XDG_CONFIG_HOME",
}
_SHELL_LAUNCHERS = {
    "bash",
    "cmd",
    "command.com",
    "fish",
    "powershell",
    "pwsh",
    "sh",
    "zsh",
}
_URL_CREDENTIALS_RE = re.compile(
    r"([A-Za-z][A-Za-z0-9+.\-]{0,19}://)[^/\s@]+@"
)
_BARE_USERINFO_RE = re.compile(
    r"(?<![A-Za-z0-9._%+\-])[^:/\s@]+:[^/\s@]+@(?=[A-Za-z0-9.\-\[])"
)
_URL_QUERY_SECRET_RE = re.compile(
    r"([?&#](?:access[_-]?token|auth[_-]?token|token|bearer|"
    r"api[_-]?key|key|password|passwd|secret|signature|sig|"
    r"session(?:id)?|cookie|credential)=)[^&#\s]*",
    re.IGNORECASE,
)


class AgentReachCapabilityAdapter(AdapterBase):
    """Bounded, read-only bridge to Agent Reach's machine-readable doctor.

    Agent Reach is intentionally not vendored or reimplemented here.  Its
    upstream contract is an installer/doctor/capability layer; actual reading
    is delegated to platform CLIs or MCP servers described by Agent Reach.
    This adapter imports only the doctor status into Omega and never invokes
    install, configure, uninstall, skill registration, or arbitrary commands.
    """

    adapter_id = "capability.agent-reach"
    capability_id = "internet.agent-reach"

    def __init__(
        self,
        runtime,
        *,
        command: Sequence[str] | None = None,
        source_root: str | Path | None = None,
        source_version: str = "NOT_PINNED",
        source_commit: str = "NOT_PINNED",
        timeout: int = _DEFAULT_TIMEOUT_SECONDS,
        runner: Callable[..., Any] | None = None,
    ):
        self.runtime = runtime
        self.command = tuple(command) if command is not None else None
        configured_root = source_root
        if configured_root is None:
            configured_root = os.environ.get("AGENT_REACH_ROOT") or None
        self.source_root = (
            Path(configured_root).expanduser().absolute()
            if configured_root is not None
            else None
        )
        self.source_version = str(source_version)
        self.source_commit = str(source_commit)
        self.timeout = int(timeout)
        self._runner = runner or subprocess.run
        self.initialized = False
        self.last_report: dict[str, Any] | None = None
        self._last_probe: dict[str, Any] | None = None

    def initialize(self) -> dict[str, Any]:
        self.initialized = True
        availability = self.health()
        self._register_capability(availability=availability)
        return {
            "status": "READY",
            "adapter_id": self.adapter_id,
            "capability_id": self.capability_id,
            "availability": availability,
        }

    def capabilities(self) -> list[str]:
        return [
            "doctor",
            "channel_health",
            "backend_selection",
            "read_only_external_probe",
            "local_registry_projection",
            "fail_closed",
        ]

    def describe(self) -> dict[str, Any]:
        return {
            "adapter_id": self.adapter_id,
            "capability_id": self.capability_id,
            "name": "Agent Reach",
            "source_url": _SOURCE_URL,
            "source_version": self.source_version,
            "source_commit": self.source_commit,
            "license": "MIT",
            "integration": "READ_ONLY_DOCTOR_BRIDGE",
            "supported_operations": ["doctor", "select_backend"],
            "external_write_scope": [],
            "local_persistence": "Omega registry and event journal",
            "installation_management": "NOT_DELEGATED",
            "internet_reading": "CALLER_DRIVEN_UPSTREAM_TOOLS",
            "promotion": "HOLD",
        }

    def health(self) -> dict[str, Any]:
        base = {
            "adapter_id": self.adapter_id,
            "capability_id": self.capability_id,
            "source_url": _SOURCE_URL,
            "source_version": self.source_version,
            "source_commit": self.source_commit,
            "last_probe": "NOT_RUN",
            "external_write_scope": [],
        }
        if self._last_probe is not None:
            probe_status = self._last_probe.get("status", "UNKNOWN")
            base.update(
                {
                    "status": (
                        "VALIDATED_BOUNDED_DOCTOR"
                        if probe_status == "PASS_LOCAL"
                        else "DEGRADED"
                    ),
                    "last_probe": probe_status,
                    "channel_count": self._last_probe.get("channel_count", 0),
                    "ok_channels": self._last_probe.get("ok_channels", 0),
                }
            )
            return base

        spec, error = self._resolve_command()
        if error:
            base.update({"status": "BLOCKED_INVALID_CONFIGURATION", "reason": error})
        elif spec is None:
            base.update(
                {
                    "status": "BLOCKED_NOT_INSTALLED",
                    "reason": "agent-reach doctor command is not discoverable",
                }
            )
        else:
            base.update({"status": "AVAILABLE_NOT_PROBED"})
        return base

    def doctor(self, *, authority: str = "READ", timeout: int | None = None, trace_id: str | None = None) -> dict[str, Any]:
        """Run only ``agent-reach doctor --json`` with a bounded child process."""
        self.runtime.guard_action(ActionRequest(
            action="read_agent_reach",
            requester="omega.agent_reach",
            requester_kind=RequesterKind.SYSTEM,
            authority_status=AuthorityStatus.AUTHORIZED,
            delegated_authority=True,
            authority_scope=("READ", "read_agent_reach"),
            risk_level=RiskLevel.R1,
            reversibility=Reversibility.REVERSIBLE,
        ))
        if not self.runtime.authorize(authority):
            raise PermissionError(f"{authority} is not permitted for {self.adapter_id}")

        timeout_seconds = self._bounded_timeout(timeout)
        trace = trace_id or self.runtime.ids.trace_id
        spec, command_error = self._resolve_command()
        public_command = self._public_command(spec[0] if spec else self.command)
        self.runtime.emit(
            "AGENT_REACH_DOCTOR_STARTED",
            {
                "adapter_id": self.adapter_id,
                "command": public_command,
                "timeout_seconds": timeout_seconds,
                "external_write_scope": [],
            },
            trace_id=trace,
        )

        if command_error:
            return self._finish(
                {
                    "status": "BLOCKED_INVALID_CONFIGURATION",
                    "adapter_id": self.adapter_id,
                    "command": public_command,
                    "channels": {},
                    "channel_count": 0,
                    "ok_channels": 0,
                    "error": command_error,
                },
                trace,
            )
        if spec is None:
            return self._finish(
                {
                    "status": "BLOCKED_NOT_INSTALLED",
                    "adapter_id": self.adapter_id,
                    "command": public_command,
                    "channels": {},
                    "channel_count": 0,
                    "ok_channels": 0,
                    "error": "agent-reach doctor command is not discoverable",
                },
                trace,
            )

        argv, cwd = spec
        self.runtime.resources.record_tool_call()
        try:
            process = self._runner(
                argv,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
                shell=False,
                cwd=cwd,
                env=self._safe_child_environment(),
            )
        except FileNotFoundError:
            return self._finish(
                {
                    "status": "BLOCKED_NOT_INSTALLED",
                    "adapter_id": self.adapter_id,
                    "command": public_command,
                    "channels": {},
                    "channel_count": 0,
                    "ok_channels": 0,
                    "error": "agent-reach doctor executable was not found",
                },
                trace,
            )
        except subprocess.TimeoutExpired:
            return self._finish(
                {
                    "status": "TIMEOUT",
                    "adapter_id": self.adapter_id,
                    "command": public_command,
                    "channels": {},
                    "channel_count": 0,
                    "ok_channels": 0,
                    "error": f"doctor exceeded {timeout_seconds}s",
                },
                trace,
            )
        except OSError as exc:
            return self._finish(
                {
                    "status": "FAILED",
                    "adapter_id": self.adapter_id,
                    "command": public_command,
                    "channels": {},
                    "channel_count": 0,
                    "ok_channels": 0,
                    "error": f"doctor process failed: {type(exc).__name__}",
                },
                trace,
            )

        stdout = str(getattr(process, "stdout", "") or "")
        stderr = _redact_text(getattr(process, "stderr", "") or "")
        return_code = int(getattr(process, "returncode", 1))
        if len(stdout) > _MAX_DOCTOR_OUTPUT_CHARS:
            return self._finish(
                {
                    "status": "INVALID_OUTPUT",
                    "adapter_id": self.adapter_id,
                    "command": public_command,
                    "channels": {},
                    "channel_count": 0,
                    "ok_channels": 0,
                    "error": "doctor output exceeded the bounded size limit",
                },
                trace,
            )
        if return_code != 0:
            return self._finish(
                {
                    "status": "FAILED",
                    "adapter_id": self.adapter_id,
                    "command": public_command,
                    "exit_code": return_code,
                    "channels": {},
                    "channel_count": 0,
                    "ok_channels": 0,
                    "error": "agent-reach doctor returned a non-zero exit code",
                    "stderr": stderr[:2000],
                },
                trace,
            )

        try:
            payload = json.loads(stdout)
            channels = self._validate_doctor_payload(payload)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return self._finish(
                {
                    "status": "INVALID_OUTPUT",
                    "adapter_id": self.adapter_id,
                    "command": public_command,
                    "channels": {},
                    "channel_count": 0,
                    "ok_channels": 0,
                    "error": f"invalid doctor JSON: {type(exc).__name__}",
                },
                trace,
            )

        clean_channels = _redact_json(channels)
        ok_channels = sum(1 for item in clean_channels.values() if item["status"] == "ok")
        result = {
            "status": "PASS_LOCAL",
            "adapter_id": self.adapter_id,
            "command": public_command,
            "source": {
                "url": _SOURCE_URL,
                "version": self.source_version,
                "commit": self.source_commit,
                "license": "MIT",
            },
            "channels": clean_channels,
            "channel_count": len(clean_channels),
            "ok_channels": ok_channels,
            "network_scope": "DOCTOR_MAY_PROBE_READ_ONLY_UPSTREAM_ENDPOINTS",
            "external_write_scope": [],
            "evidence_scope": "bounded agent-reach doctor --json output",
        }
        return self._finish(result, trace)

    def select_backend(self, channel: str) -> dict[str, Any]:
        """Select only a backend marked ``ok`` by the latest doctor report."""
        if self.last_report is None:
            return {
                "status": "NOT_PROBED",
                "adapter_id": self.adapter_id,
                "channel": channel,
            }
        channels = self.last_report.get("channels", {})
        record = channels.get(channel)
        if record is None:
            return {
                "status": "UNKNOWN_CHANNEL",
                "adapter_id": self.adapter_id,
                "channel": channel,
            }
        backend = record.get("active_backend")
        if record.get("status") == "ok" and isinstance(backend, str) and backend:
            return {
                "status": "SELECTED",
                "adapter_id": self.adapter_id,
                "channel": channel,
                "backend": backend,
                "evidence": "Agent Reach doctor --json",
            }
        return {
            "status": "NOT_READY",
            "adapter_id": self.adapter_id,
            "channel": channel,
            "backend": None,
            "reason": _redact_text(record.get("message", "channel is not ready")),
        }

    def execute(
        self,
        payload: Mapping[str, Any] | None = None,
        *,
        authority: str = "READ",
        **kwargs: Any,
    ) -> dict[str, Any]:
        request = dict(payload or {})
        request.update(kwargs)
        operation = request.get("operation", "doctor")
        if operation == "doctor":
            return self.doctor(
                authority=authority,
                timeout=request.get("timeout"),
                trace_id=request.get("trace_id"),
            )
        if operation == "select_backend":
            channel = request.get("channel")
            if not isinstance(channel, str) or not channel.strip():
                raise ValidationError("channel is required for select_backend")
            return self.select_backend(channel)
        return {
            "status": "BLOCKED_UNSUPPORTED_OPERATION",
            "adapter_id": self.adapter_id,
            "operation": operation,
            "allowed_operations": ["doctor", "select_backend"],
        }

    def _bounded_timeout(self, timeout: int | None) -> int:
        value = self.timeout if timeout is None else int(timeout)
        if value <= 0 or value > _MAX_TIMEOUT_SECONDS:
            raise ValidationError(
                f"doctor timeout must be between 1 and {_MAX_TIMEOUT_SECONDS} seconds"
            )
        return value

    def _resolve_command(self) -> tuple[tuple[list[str], str | None] | None, str | None]:
        if self.command is not None:
            argv = list(self.command)
            error = self._validate_command(argv)
            return (None, error) if error else ((argv, self._cwd()), None)

        if self.source_root is not None:
            if self.source_root.is_symlink() or not self.source_root.is_dir():
                return None, "configured Agent Reach source root is unavailable or symlinked"
            argv = [sys.executable, "-m", "agent_reach.cli", "doctor", "--json"]
            return (argv, str(self.source_root)), None

        executable = shutil.which("agent-reach")
        if not executable:
            return None, None
        argv = [executable, "doctor", "--json"]
        return (argv, None), None

    def _cwd(self) -> str | None:
        if self.source_root is None:
            return None
        if self.source_root.is_symlink() or not self.source_root.is_dir():
            return None
        return str(self.source_root)

    @staticmethod
    def _validate_command(argv: list[str]) -> str | None:
        if not argv or any(not isinstance(item, str) or not item or "\x00" in item for item in argv):
            return "doctor command must be a non-empty argument vector"
        executable = Path(argv[0]).name.casefold()
        executable_without_suffix = executable.removesuffix(".exe")
        if executable_without_suffix in _SHELL_LAUNCHERS or any(
            item.casefold() in {"-c", "/c", "-command", "-encodedcommand"}
            for item in argv[1:]
        ):
            return "shell launchers are not allowed for the Agent Reach bridge"
        if executable_without_suffix in {"agent-reach"}:
            if argv[1:] != ["doctor", "--json"]:
                return "only agent-reach doctor --json is allowed"
            return None
        if executable_without_suffix == "python" or re.fullmatch(r"python3(?:\.\d+)?", executable_without_suffix):
            if argv[1:] != ["-m", "agent_reach.cli", "doctor", "--json"]:
                return "only python -m agent_reach.cli doctor --json is allowed"
            return None
        return "executable must be agent-reach or a Python Agent Reach module"

    @staticmethod
    def _safe_child_environment() -> dict[str, str]:
        """Pass runtime basics while deliberately excluding credential variables."""
        environment = {
            key: value
            for key, value in os.environ.items()
            if key in _SAFE_ENV_KEYS
        }
        environment.setdefault("PYTHONUTF8", "1")
        environment.setdefault("PYTHONIOENCODING", "utf-8")
        environment.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        return environment

    def _public_command(self, command: Sequence[str] | None) -> list[str]:
        if not command:
            return ["agent-reach", "doctor", "--json"]
        return [_redact_text(item) for item in command]

    def _validate_doctor_payload(self, payload: Any) -> dict[str, dict[str, Any]]:
        if not isinstance(payload, dict) or not payload:
            raise ValueError("doctor payload must be a non-empty object")
        normalized: dict[str, dict[str, Any]] = {}
        required = {"status", "name", "message", "tier", "backends", "active_backend"}
        for channel, record in payload.items():
            if not isinstance(channel, str) or not channel.strip():
                raise ValueError("doctor channel name must be a non-empty string")
            if not isinstance(record, dict) or not required.issubset(record):
                raise ValueError(f"doctor channel {channel!r} is missing required fields")
            if record["status"] not in _ALLOWED_DOCTOR_STATUSES:
                raise ValueError(f"doctor channel {channel!r} has an invalid status")
            if not isinstance(record["name"], str) or not isinstance(record["message"], str):
                raise ValueError(f"doctor channel {channel!r} has invalid text fields")
            if isinstance(record["tier"], bool) or not isinstance(record["tier"], int) or record["tier"] not in {0, 1, 2}:
                raise ValueError(f"doctor channel {channel!r} has an invalid tier")
            if not isinstance(record["backends"], list) or not all(
                isinstance(item, str) for item in record["backends"]
            ):
                raise ValueError(f"doctor channel {channel!r} has invalid backends")
            if record["active_backend"] is not None and not isinstance(record["active_backend"], str):
                raise ValueError(f"doctor channel {channel!r} has an invalid active backend")
            normalized[channel] = dict(record)
        return normalized

    def _register_capability(self, *, availability: dict[str, Any]) -> None:
        payload = {
            "name": "Agent Reach internet capability layer",
            "source_url": _SOURCE_URL,
            "source_version": self.source_version,
            "source_commit": self.source_commit,
            "license": "MIT",
            "integration": "READ_ONLY_DOCTOR_BRIDGE",
            "external_write_scope": [],
            "internet_reading": "CALLER_DRIVEN_UPSTREAM_TOOLS",
            "availability": availability,
            "status": availability.get("status", "DEFINED"),
        }
        self.runtime.registries["capabilities"].register(self.capability_id, payload)

    def _finish(self, result: dict[str, Any], trace_id: str) -> dict[str, Any]:
        clean_result = _redact_json(result)
        self._last_probe = clean_result
        self.last_report = clean_result if clean_result.get("status") == "PASS_LOCAL" else None
        self._register_capability(
            availability={
                "status": clean_result.get("status", "UNKNOWN"),
                "last_probe": clean_result.get("status", "UNKNOWN"),
                "channel_count": clean_result.get("channel_count", 0),
                "ok_channels": clean_result.get("ok_channels", 0),
            }
        )
        self.runtime.emit(
            "AGENT_REACH_DOCTOR_COMPLETED",
            {
                "adapter_id": self.adapter_id,
                "status": clean_result.get("status", "UNKNOWN"),
                "channel_count": clean_result.get("channel_count", 0),
                "ok_channels": clean_result.get("ok_channels", 0),
                "source_commit": self.source_commit,
            },
            trace_id=trace_id,
        )
        return clean_result


def _redact_text(value: object) -> str:
    text = str(value)
    text = _URL_CREDENTIALS_RE.sub(r"\1***@", text)
    text = _BARE_USERINFO_RE.sub("***@", text)
    return _URL_QUERY_SECRET_RE.sub(r"\1***", text)


def _redact_json(value: Any) -> Any:
    sanitized = sanitize_json(value)
    if isinstance(sanitized, dict):
        return {str(key): _redact_json(item) for key, item in sanitized.items()}
    if isinstance(sanitized, list):
        return [_redact_json(item) for item in sanitized]
    if isinstance(sanitized, str):
        return _redact_text(sanitized)
    return sanitized
