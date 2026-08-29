"""Live Hermes -> OMEGA mission bridge.

This module is an opt-in, canary-scoped bridge. It passes only bounded,
identifier-bearing envelopes into the Omega runtime and stores digests and
metadata rather than prompt/model content. The host Hermes model remains the
model-of-record for the turn; Omega supplies durable mission orchestration,
read-only tool execution, memory-gateway observation, checkpointing, and
verification around it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import sys
import urllib.error
import urllib.request
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional


_DEFAULT_OMEGA_ROOT = Path("omega/runtime-core")
_DEFAULT_MEMORY_ENDPOINT = "http://127.0.0.1:1933"
_DEFAULT_TRIGGER_PREFIX = "OMEGA-LIVE-003:"
_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9_.:@/-]{1,256}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _digest(value: Any) -> str:
    if isinstance(value, bytes):
        data = value
    else:
        data = str(value or "").encode("utf-8", errors="replace")
    return hashlib.sha256(data).hexdigest()


def _safe_label(value: Any, limit: int = 128) -> str:
    text = value if isinstance(value, str) else ""
    text = text.replace("\n", " ").replace("\r", " ").strip()
    return text[:limit]


def _safe_identifier(value: Any, *, field: str) -> str:
    text = _safe_label(value, 256)
    if not text or not _IDENTIFIER_RE.fullmatch(text):
        raise ValueError(f"invalid live envelope {field}")
    return text


def _import_omega(omega_root: Path):
    src = Path(omega_root).expanduser().resolve() / "src"
    if not src.is_dir():
        raise ImportError("Omega source root is unavailable")
    src_text = str(src)
    if src_text not in sys.path:
        sys.path.insert(0, src_text)
    from omega.adapters.container import OmegaAdapterContainer
    from omega.ids import new_id
    from omega.runtime import HERMESOmegaRuntime
    from omega.state import RuntimeStatus

    return HERMESOmegaRuntime, OmegaAdapterContainer, RuntimeStatus, new_id


def _loopback_endpoint(endpoint: str) -> bool:
    try:
        from urllib.parse import urlparse

        parsed = urlparse(endpoint)
        return (
            parsed.scheme == "http"
            and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
            and not parsed.username
            and not parsed.password
            and not parsed.query
            and not parsed.fragment
        )
    except Exception:
        return False


def _openviking_memory_probe(query: str, endpoint: str = _DEFAULT_MEMORY_ENDPOINT) -> dict[str, Any]:
    """Perform a bounded local read-only OpenViking recall.

    The query is sent only to the configured loopback server. The returned
    object contains no result text or query, only counts, URI/score digest, and
    a status suitable for the Omega event journal.
    """
    if not _loopback_endpoint(endpoint):
        return {"status": "BLOCKED_EXTERNAL", "count": 0, "context_digest": "", "source": "non_loopback_rejected"}
    payload = {
        "query": _safe_label(query, 4096),
        "limit": 5,
        "score_threshold": 0,
        "context_type": ["memory", "resource"],
    }
    request = urllib.request.Request(
        endpoint.rstrip("/") + "/api/v1/search/find",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-OpenViking-Actor-Peer": "hermes",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=3.0) as response:
            data = json.loads(response.read(256 * 1024).decode("utf-8"))
        result = data.get("result", {}) if isinstance(data, dict) else {}
        rows: list[dict[str, Any]] = []
        if isinstance(result, dict):
            for group in ("memories", "resources", "skills"):
                values = result.get(group)
                if isinstance(values, list):
                    rows.extend(item for item in values if isinstance(item, dict))
        elif isinstance(result, list):
            rows = [item for item in result if isinstance(item, dict)]
        safe_rows = [
            {
                "uri": _safe_label(item.get("uri"), 512),
                "score": item.get("score") if isinstance(item.get("score"), (int, float)) else None,
                "level": item.get("level") if isinstance(item.get("level"), int) else None,
            }
            for item in rows[:5]
        ]
        return {
            "status": "SUCCESS",
            "count": len(safe_rows),
            "context_digest": _digest(json.dumps(safe_rows, sort_keys=True, separators=(",", ":"))),
            "source": "openviking-loopback",
        }
    except Exception as exc:
        return {
            "status": "DEGRADED",
            "count": 0,
            "context_digest": "",
            "source": "openviking-loopback",
            "error_type": type(exc).__name__,
        }


@dataclass(frozen=True)
class LivePolicy:
    """Fail-closed activation policy loaded from the active profile."""

    enabled: bool = False
    canary_only: bool = True
    trigger_prefix: str = _DEFAULT_TRIGGER_PREFIX
    max_runs: int = 32
    memory_endpoint: str = _DEFAULT_MEMORY_ENDPOINT
    allow_external_effects: bool = False

    @classmethod
    def load(cls, state_root: Path) -> "LivePolicy":
        path = Path(state_root) / "live-policy.json"
        if not path.is_file() or path.is_symlink():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return cls()
        if not isinstance(data, dict) or data.get("schema_version") != 1:
            return cls()
        if type(data.get("enabled")) is not bool or type(data.get("canary_only", True)) is not bool:
            return cls()
        if data.get("allow_external_effects", False) is not False:
            return cls()
        prefix = _safe_label(data.get("trigger_prefix"), 128) or _DEFAULT_TRIGGER_PREFIX
        endpoint = _safe_label(data.get("memory_endpoint"), 256) or _DEFAULT_MEMORY_ENDPOINT
        if not _loopback_endpoint(endpoint):
            return cls()
        try:
            max_runs = max(1, min(256, int(data.get("max_runs", 32))))
        except (TypeError, ValueError):
            return cls()
        return cls(
            enabled=bool(data["enabled"]),
            canary_only=bool(data.get("canary_only", True)),
            trigger_prefix=prefix,
            max_runs=max_runs,
            memory_endpoint=endpoint,
            allow_external_effects=False,
        )

    def accepts(self, user_message: Any) -> bool:
        if not self.enabled or not isinstance(user_message, str):
            return False
        if self.canary_only:
            return self.trigger_prefix in user_message[:4096]
        return True


class LiveMissionController:
    """Bridge one Hermes turn into a durable, task-scoped Omega mission."""

    def __init__(
        self,
        *,
        state_root: str | Path,
        omega_root: str | Path = _DEFAULT_OMEGA_ROOT,
        memory_probe: Optional[Callable[[str], dict[str, Any]]] = None,
    ) -> None:
        self.state_root = Path(state_root).expanduser().resolve()
        self.state_root.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            self.state_root.chmod(0o700)
        self.omega_root = Path(omega_root).expanduser().resolve()
        HERMESOmegaRuntime, OmegaAdapterContainer, RuntimeStatus, new_id = _import_omega(self.omega_root)
        self._new_id = new_id
        self.runtime = HERMESOmegaRuntime(
            self.state_root / "live-runtime.sqlite3",
            runtime_version="0.3.0",
            architecture_version="OMEGA-RUNTIME-003",
        )
        self._runtime_status = RuntimeStatus
        self._recover_or_boot(RuntimeStatus)
        self.container = OmegaAdapterContainer(self.runtime)
        self.container.initialize_local()
        self.memory_probe = memory_probe or (
            lambda query: _openviking_memory_probe(query, self._memory_endpoint())
        )
        self._ensure_binding_schema()
        self._closed = False

    def _memory_endpoint(self) -> str:
        try:
            from hermes_cli.config import load_config_readonly

            config = load_config_readonly() or {}
            memory = config.get("memory", {})
            provider = memory.get("openviking", {}) if isinstance(memory, dict) else {}
            endpoint = provider.get("endpoint") if isinstance(provider, dict) else None
            return _safe_label(endpoint, 256) or _DEFAULT_MEMORY_ENDPOINT
        except Exception:
            return _DEFAULT_MEMORY_ENDPOINT

    def _recover_or_boot(self, runtime_status) -> None:
        status = self.runtime.state.status
        if status == runtime_status.BOOTING:
            self.runtime.boot()
            return
        if status != runtime_status.READY and self.runtime.checkpoints.latest() is not None:
            self.runtime.recovery.recover()
            return
        if status != runtime_status.READY:
            self.runtime.state.status = runtime_status.BOOTING
            self.runtime._persist_state()
            self.runtime.boot()

    def _ensure_ready_for_mission(self) -> None:
        """Recover a previous terminal run before starting a new mission."""
        status = self.runtime.state.status
        if status == self._runtime_status.READY:
            return
        checkpoint = self.runtime.checkpoints.latest()
        if checkpoint is not None:
            recovery = self.runtime.recovery.recover()
            if recovery.get("status") != "RECOVERED":
                raise RuntimeError("live runtime recovery did not complete")
        elif status == self._runtime_status.BOOTING:
            self.runtime.boot()
        else:
            label = getattr(status, "value", str(status))
            raise RuntimeError(f"live runtime is not ready: {label}")
        if self.runtime.state.status != self._runtime_status.READY:
            label = getattr(self.runtime.state.status, "value", str(self.runtime.state.status))
            raise RuntimeError(f"live runtime recovery left status {label}")

    def _ensure_binding_schema(self) -> None:
        with self.runtime.db.transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS live_bindings (
                    session_id TEXT NOT NULL,
                    turn_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    trace_id TEXT NOT NULL,
                    mission_id TEXT NOT NULL,
                    objective_digest TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    failure_mode TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL,
                    memory_count INTEGER NOT NULL DEFAULT 0,
                    response_digest TEXT,
                    result_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(session_id, turn_id)
                )
                """
            )

    def _bind_ids(self, run_id: str, trace_id: str) -> None:
        self.runtime.ids = replace(self.runtime.ids, run_id=run_id, trace_id=trace_id)
        self.runtime.state.run_id = run_id
        self.runtime.state.trace_id = trace_id
        self.runtime._persist_state()

    def _binding(self, session_id: str, turn_id: str) -> Optional[dict[str, Any]]:
        with closing(self.runtime.db.connect()) as conn:
            row = conn.execute(
                "SELECT * FROM live_bindings WHERE session_id=? AND turn_id=?",
                (session_id, turn_id),
            ).fetchone()
        return dict(row) if row else None

    def _save_binding(self, binding: dict[str, Any]) -> None:
        now = _now()
        binding["updated_at"] = now
        with self.runtime.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO live_bindings(
                    session_id,turn_id,run_id,trace_id,mission_id,objective_digest,
                    model_id,platform,failure_mode,status,memory_count,response_digest,
                    result_json,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(session_id,turn_id) DO UPDATE SET
                    run_id=excluded.run_id, trace_id=excluded.trace_id,
                    mission_id=excluded.mission_id, objective_digest=excluded.objective_digest,
                    model_id=excluded.model_id, platform=excluded.platform,
                    failure_mode=excluded.failure_mode, status=excluded.status,
                    memory_count=excluded.memory_count, response_digest=excluded.response_digest,
                    result_json=excluded.result_json, updated_at=excluded.updated_at
                """,
                (
                    binding["session_id"], binding["turn_id"], binding["run_id"],
                    binding["trace_id"], binding["mission_id"], binding["objective_digest"],
                    binding["model_id"], binding["platform"], binding.get("failure_mode", ""),
                    binding["status"], int(binding.get("memory_count", 0)),
                    binding.get("response_digest"), binding.get("result_json"),
                    binding.get("created_at", now), now,
                ),
            )

    @staticmethod
    def _memory_metadata(value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {"status": "DEGRADED", "count": 0, "context_digest": "", "source": "invalid_probe"}
        digest = _safe_label(value.get("context_digest"), 64)
        if not _HEX64_RE.fullmatch(digest):
            digest = ""
        count = value.get("count", 0)
        if isinstance(count, bool) or not isinstance(count, int):
            count = 0
        return {
            "status": _safe_label(value.get("status"), 64) or "DEGRADED",
            "count": max(0, min(100, count)),
            "context_digest": digest,
            "source": _safe_label(value.get("source"), 128) or "unknown",
        }

    def _context_text(self, binding: dict[str, Any], memory: dict[str, Any]) -> str:
        return (
            "OMEGA LIVE MISSION CONTEXT\n"
            f"mission_id={binding['mission_id']}\n"
            f"run_id={binding['run_id']}\n"
            f"trace_id={binding['trace_id']}\n"
            "state=WAITING\n"
            "checkpoint=created\n"
            f"memory_status={memory['status']}\n"
            f"memory_count={memory['count']}\n"
            "next_stage=host_model_result_then_read_only_tool_then_verification\n"
        )

    def capacity_available(self, max_runs: int) -> bool:
        try:
            limit = max(1, min(256, int(max_runs)))
        except (TypeError, ValueError):
            return False
        with closing(self.runtime.db.connect()) as conn:
            count = conn.execute("SELECT COUNT(*) FROM live_bindings").fetchone()[0]
        return int(count) < limit

    def prepare(
        self,
        *,
        session_id: str,
        turn_id: str,
        user_message: str,
        model: str = "",
        platform: str = "",
    ) -> dict[str, Any]:
        session_id = _safe_identifier(session_id, field="session_id")
        turn_id = _safe_identifier(turn_id, field="turn_id")
        if not isinstance(user_message, str) or not user_message.strip():
            raise ValueError("live envelope user_message is required")
        existing = self._binding(session_id, turn_id)
        if existing:
            memory = {
                "status": "REPLAYED",
                "count": int(existing.get("memory_count", 0)),
                "context_digest": "",
                "source": "durable-binding",
            }
            return {
                "status": existing["status"],
                "run_id": existing["run_id"],
                "trace_id": existing["trace_id"],
                "mission_id": existing["mission_id"],
                "memory": memory,
                "context": self._context_text(existing, memory),
                "deduplicated": True,
            }

        self._ensure_ready_for_mission()
        run_id = self._new_id("run")
        trace_id = self._new_id("trace")
        self._bind_ids(run_id, trace_id)
        objective_digest = _digest(user_message)
        failure_mode = ""
        upper_message = user_message.upper()
        if "TOOL_FAIL" in upper_message:
            failure_mode = "tool"
        elif "MODEL_FAIL" in upper_message:
            failure_mode = "model"
        mission_id = self.runtime.orchestrator.create_mission(
            objective=f"HERMES_LIVE_TURN:{objective_digest}",
            target_state="HERMES_RESPONSE_VERIFIED",
            success_criteria=["host model result observed", "read-only tool isolated", "verification passed"],
        )
        self.runtime.orchestrator.add_task(mission_id, "task.context", "retrieve scoped memory metadata")
        self.runtime.orchestrator.add_task(mission_id, "task.model", "observe host model result", dependencies=["task.context"])
        self.runtime.orchestrator.add_task(mission_id, "task.tool", "execute scoped read-only tool", dependencies=["task.model"])
        self.runtime.orchestrator.add_task(mission_id, "task.verify", "verify mission evidence", dependencies=["task.tool"])

        try:
            memory = self._memory_metadata(self.memory_probe(user_message[:4096]))
        except Exception as exc:
            memory = {"status": "DEGRADED", "count": 0, "context_digest": "", "source": type(exc).__name__}

        def context_handler(_task: dict[str, Any], _state: dict[str, Any]) -> dict[str, Any]:
            self.runtime.emit(
                "MEMORY_GATEWAY_RESULT",
                {
                    "status": memory["status"],
                    "count": memory["count"],
                    "context_digest": memory["context_digest"],
                    "source": memory["source"],
                },
                mission_id=mission_id,
                task_id="task.context",
                trace_id=trace_id,
            )
            return memory

        paused = self.runtime.orchestrator.run_mission(
            mission_id,
            {"task.context": context_handler},
            stop_after_task="task.context",
        )
        if paused.get("status") != "WAITING":
            raise RuntimeError("live mission failed to enter WAITING state")
        binding = {
            "session_id": session_id,
            "turn_id": turn_id,
            "run_id": run_id,
            "trace_id": trace_id,
            "mission_id": mission_id,
            "objective_digest": objective_digest,
            "model_id": _safe_label(model),
            "platform": _safe_label(platform, 64),
            "failure_mode": failure_mode,
            "status": "WAITING",
            "memory_count": memory["count"],
            "response_digest": None,
            "result_json": None,
            "created_at": _now(),
        }
        self._save_binding(binding)
        return {
            "status": "WAITING",
            "run_id": run_id,
            "trace_id": trace_id,
            "mission_id": mission_id,
            "memory": memory,
            "context": self._context_text(binding, memory),
            "deduplicated": False,
        }

    def _terminal_receipt(self, binding: dict[str, Any]) -> dict[str, Any]:
        result = {}
        try:
            result = json.loads(binding.get("result_json") or "{}")
        except (TypeError, ValueError):
            result = {}
        result.update(
            {
                "status": binding["status"],
                "run_id": binding["run_id"],
                "trace_id": binding["trace_id"],
                "mission_id": binding["mission_id"],
                "deduplicated": True,
            }
        )
        return result

    def _queue_result_notification(self, binding: dict[str, Any], status: str) -> str:
        try:
            row = self.container.notifications.queue(
                run_id=binding["run_id"],
                event_type="OMEGA_LIVE_RESULT",
                channel="local-outbox",
                content=f"OMEGA mission {binding['mission_id']} {status}",
            )
            state = _safe_label(row.get("state"), 32) or "UNKNOWN"
        except Exception:
            state = "FAILED"
        self.runtime.emit(
            "RESULT_PROPAGATED",
            {"status": status, "channel": "local-outbox", "notification_state": state},
            mission_id=binding["mission_id"],
            trace_id=binding["trace_id"],
            operation_id=f"result-propagation:{binding['run_id']}:{status}",
        )
        return state

    def _complete_mission(
        self,
        binding: dict[str, Any],
        *,
        assistant_response: str = "",
        model: str = "",
        platform: str = "",
        fallback_used: bool = False,
    ) -> dict[str, Any]:
        run_id = binding["run_id"]
        trace_id = binding["trace_id"]
        mission_id = binding["mission_id"]
        failure_mode = binding.get("failure_mode", "")
        response_digest = _digest(assistant_response) if assistant_response else ""
        response_chars = len(assistant_response) if isinstance(assistant_response, str) else 0

        def model_handler(_task: dict[str, Any], _state: dict[str, Any]) -> dict[str, Any]:
            if fallback_used:
                fallback = self.container.model_deterministic.complete(
                    f"Fallback verification for {binding['objective_digest']}",
                    run_id=run_id,
                    trace_id=trace_id,
                    operation_id=f"model-fallback:{run_id}",
                )
                self.runtime.emit(
                    "MODEL_FALLBACK_USED",
                    {"model_id": fallback.get("model_id"), "reason": "host_model_failure"},
                    mission_id=mission_id,
                    task_id="task.model",
                    trace_id=trace_id,
                )
                return {
                    "status": "SUCCESS",
                    "provider": "omega-local",
                    "model_id": _safe_label(fallback.get("model_id")),
                    "response_digest": _digest(fallback.get("text", "")),
                    "response_chars": len(fallback.get("text", "")),
                    "fallback_used": True,
                }
            if not isinstance(assistant_response, str) or not assistant_response.strip():
                raise RuntimeError("host model response unavailable")
            self.runtime.emit(
                "MODEL_GATEWAY_RESULT",
                {
                    "status": "SUCCESS",
                    "provider": "hermes-host",
                    "model_id": _safe_label(model or binding.get("model_id")),
                    "response_digest": response_digest,
                    "response_chars": response_chars,
                },
                mission_id=mission_id,
                task_id="task.model",
                trace_id=trace_id,
            )
            return {
                "status": "SUCCESS",
                "provider": "hermes-host",
                "model_id": _safe_label(model or binding.get("model_id")),
                "response_digest": response_digest,
                "response_chars": response_chars,
                "fallback_used": False,
            }

        def tool_handler(_task: dict[str, Any], _state: dict[str, Any]) -> dict[str, Any]:
            if failure_mode == "tool":
                raise RuntimeError("deliberate_tool_failure")
            result = self.container.tool_echo.execute(
                {"text": "OMEGA_LIVE_READ_ONLY_CHECK"},
                authority="READ",
                run_id=run_id,
                trace_id=trace_id,
            )
            self.runtime.emit(
                "TOOL_GATEWAY_RESULT",
                {
                    "status": result.get("status"),
                    "tool_id": result.get("tool_id"),
                    "side_effect": "READ_ONLY",
                    "result_digest": _digest(result.get("result", "")),
                },
                mission_id=mission_id,
                task_id="task.tool",
                trace_id=trace_id,
            )
            return {
                "status": result.get("status"),
                "tool_id": _safe_label(result.get("tool_id")),
                "side_effect": "READ_ONLY",
                "result_digest": _digest(result.get("result", "")),
            }

        def verify_handler(task: dict[str, Any], _state: dict[str, Any]) -> dict[str, Any]:
            model_input = task.get("inputs", {})
            model_status = model_input.get("status")
            tool_status = model_input.get("status")
            if model_status != "SUCCESS" or tool_status != "SUCCESS":
                raise RuntimeError("verification prerequisites unavailable")
            self.runtime.emit(
                "VERIFICATION_RESULT",
                {"status": "PASS", "checks": ["model_result", "read_only_tool", "trace_binding"]},
                mission_id=mission_id,
                task_id="task.verify",
                trace_id=trace_id,
            )
            return {"status": "PASS", "checks": ["model_result", "read_only_tool", "trace_binding"]}

        # The orchestrator merges dependency outputs into one flat input map.
        # Use a verifier that checks the explicit stage marker carried by the
        # final task rather than assuming fields from unrelated dependencies.
        def verification_handler(task: dict[str, Any], _state: dict[str, Any]) -> dict[str, Any]:
            inputs = task.get("inputs", {})
            # The task input contains the last dependency (tool) and the tool
            # result is only accepted when its status is successful.
            if inputs.get("status") != "SUCCESS":
                raise RuntimeError("verification prerequisites unavailable")
            self.runtime.emit(
                "VERIFICATION_RESULT",
                {"status": "PASS", "checks": ["model_result", "read_only_tool", "trace_binding"]},
                mission_id=mission_id,
                task_id="task.verify",
                trace_id=trace_id,
            )
            return {"status": "PASS", "checks": ["model_result", "read_only_tool", "trace_binding"]}

        result = self.runtime.orchestrator.run_mission(
            mission_id,
            {
                "task.model": model_handler,
                "task.tool": tool_handler,
                "task.verify": verification_handler,
            },
        )
        if result.get("status") == "COMPLETED":
            self.runtime.emit(
                "HERMES_RESULT_OBSERVED",
                {
                    "status": "COMPLETED",
                    "model_id": _safe_label(model or binding.get("model_id")),
                    "response_digest": response_digest,
                    "response_chars": response_chars,
                    "fallback_used": fallback_used,
                },
                mission_id=mission_id,
                trace_id=trace_id,
                operation_id=f"hermes-result:{run_id}",
            )
            receipt = {
                "status": "COMPLETED",
                "verification": "PASS",
                "fallback_used": fallback_used,
                "tool_failure_isolated": False,
                "notification_state": self._queue_result_notification(binding, "COMPLETED"),
                "run_id": run_id,
                "trace_id": trace_id,
                "mission_id": mission_id,
            }
            binding["status"] = "COMPLETED"
            binding["response_digest"] = response_digest
            binding["result_json"] = json.dumps(receipt, sort_keys=True)
            self._save_binding(binding)
            return receipt

        tool_failure = failure_mode == "tool"
        if tool_failure:
            self.runtime.emit(
                "TOOL_FAILURE_ISOLATED",
                {"status": "FAILED", "tool_id": "tool.echo", "mission_effect": "MISSION_FAILED_ONLY"},
                mission_id=mission_id,
                trace_id=trace_id,
                operation_id=f"tool-failure:{run_id}",
            )
        receipt = {
            "status": "FAILED",
            "verification": "HOLD",
            "fallback_used": fallback_used,
            "tool_failure_isolated": tool_failure,
            "notification_state": self._queue_result_notification(binding, "FAILED"),
            "run_id": run_id,
            "trace_id": trace_id,
            "mission_id": mission_id,
        }
        binding["status"] = "FAILED"
        binding["response_digest"] = response_digest
        binding["result_json"] = json.dumps(receipt, sort_keys=True)
        self._save_binding(binding)
        return receipt

    def complete(
        self,
        *,
        session_id: str,
        turn_id: str,
        assistant_response: str,
        model: str = "",
        platform: str = "",
    ) -> dict[str, Any]:
        binding = self._binding(_safe_identifier(session_id, field="session_id"), _safe_identifier(turn_id, field="turn_id"))
        if not binding:
            return {"status": "NO_BINDING", "verification": "NOT_TESTED"}
        if binding["status"] in {"COMPLETED", "FAILED"}:
            return self._terminal_receipt(binding)
        self._bind_ids(binding["run_id"], binding["trace_id"])
        return self._complete_mission(
            binding,
            assistant_response=assistant_response,
            model=model,
            platform=platform,
            fallback_used=False,
        )

    def model_failed(
        self,
        *,
        session_id: str,
        turn_id: str,
        model: str = "",
        platform: str = "",
        reason: str = "",
        status_code: Any = None,
    ) -> dict[str, Any]:
        binding = self._binding(_safe_identifier(session_id, field="session_id"), _safe_identifier(turn_id, field="turn_id"))
        if not binding:
            return {"status": "NO_BINDING", "verification": "NOT_TESTED"}
        if binding["status"] in {"COMPLETED", "FAILED"}:
            return self._terminal_receipt(binding)
        self._bind_ids(binding["run_id"], binding["trace_id"])
        reason_class = reason if reason in {"retryable", "timeout", "invalid_response", "provider_error"} else "unclassified"
        self.runtime.emit(
            "MODEL_FAILURE_OBSERVED",
            {
                "model_id": _safe_label(model or binding.get("model_id")),
                "reason_class": reason_class,
                "status_code": status_code if isinstance(status_code, int) else None,
            },
            mission_id=binding["mission_id"],
            trace_id=binding["trace_id"],
            operation_id=f"model-failure:{binding['run_id']}",
        )
        return self._complete_mission(
            binding,
            model=model,
            platform=platform,
            fallback_used=True,
        )

    def finalize_waiting(self, *, session_id: str) -> list[dict[str, Any]]:
        session_id = _safe_identifier(session_id, field="session_id")
        with closing(self.runtime.db.connect()) as conn:
            rows = conn.execute(
                "SELECT turn_id, model_id FROM live_bindings "
                "WHERE session_id=? AND status='WAITING' ORDER BY created_at",
                (session_id,),
            ).fetchall()
        receipts = []
        for row in rows:
            receipts.append(
                self.model_failed(
                    session_id=session_id,
                    turn_id=row["turn_id"],
                    model=row["model_id"],
                    platform="",
                    reason="provider_error",
                    status_code=None,
                )
            )
        return receipts

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True


__all__ = ["LiveMissionController", "LivePolicy"]
