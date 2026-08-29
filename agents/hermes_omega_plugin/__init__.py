"""HERMES OMEGA bounded audit/observability user plugin."""
from __future__ import annotations

import hashlib
import os
import threading
import time
from pathlib import Path
from typing import Any

from .policy import RuntimePolicy
from .store import OmegaStore
from .live_runtime import LiveMissionController, LivePolicy

_PLUGIN_VERSION = "0.1.0"
_STATE_DIR_NAME = "hermes-omega-plugin-state"
_runtime: "PluginRuntime | None" = None
_lock = threading.RLock()


def _active_home() -> Path:
    try:
        from hermes_constants import get_hermes_home
    except ModuleNotFoundError:
        # The sanitized mirror runs without the host Hermes package.
        return Path(os.environ.get("HERMES_HOME", Path.home())).resolve()
    return Path(get_hermes_home()).resolve()


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()


def _text(value: Any, limit: int) -> str:
    return value[:limit] if isinstance(value, str) else ""


def _registration_event_id() -> str:
    return _digest(f"PLUGIN_REGISTERED\x00{_PLUGIN_VERSION}\x00{os.getpid()}\x00{time.time_ns()}")


class PluginRuntime:
    def __init__(self, context: Any) -> None:
        self.context = context
        self.state_root = _active_home() / _STATE_DIR_NAME
        self.policy = RuntimePolicy.load(self.state_root)
        self.store = OmegaStore(
            self.state_root,
            persist=self.policy.observe_enabled and self.policy.persist_enabled,
            max_events=self.policy.max_events,
            max_bytes=self.policy.max_bytes,
        )
        self._live_controller: LiveMissionController | None = None
        self._live_lock = threading.RLock()
        if self.policy.observe_enabled:
            self.store.record(
                _registration_event_id(),
                "PLUGIN_REGISTERED",
                {"plugin_version": _PLUGIN_VERSION, "process_id": os.getpid()},
            )

    def post_llm_call(self, **kwargs: Any) -> None:
        if not self.policy.observe_enabled:
            return
        session_id = _text(kwargs.get("session_id"), 512)
        turn_id = _text(kwargs.get("turn_id"), 256)
        user_message = _text(kwargs.get("user_message"), 100_000)
        assistant_response = _text(kwargs.get("assistant_response"), 100_000)
        if not user_message or not assistant_response:
            return
        session_hash = _digest(session_id or "unknown-session")
        turn_hash = _digest(turn_id or "unknown-turn")
        user_hash = _digest(user_message)
        assistant_hash = _digest(assistant_response)
        event_id = _digest(
            "\x00".join(("TURN_OBSERVED", session_hash, turn_hash, user_hash, assistant_hash))
        )
        self.store.record(
            event_id,
            "TURN_OBSERVED",
            {
                "plugin_version": _PLUGIN_VERSION,
                "process_id": os.getpid(),
                "session_sha256": session_hash,
                "turn_sha256": turn_hash,
                "user_sha256": user_hash,
                "assistant_sha256": assistant_hash,
                "user_chars": len(user_message),
                "assistant_chars": len(assistant_response),
                "model": _text(kwargs.get("model"), 128),
                "platform": _text(kwargs.get("platform"), 64),
            },
        )

    def _live(self) -> LiveMissionController | None:
        """Lazily attach the opt-in live Hermes -> Omega bridge."""
        policy = LivePolicy.load(self.state_root)
        if not policy.enabled:
            return None
        with self._live_lock:
            if self._live_controller is None:
                self._live_controller = LiveMissionController(
                    state_root=self.state_root / "live",
                )
            return self._live_controller

    def pre_llm_call(self, **kwargs: Any) -> dict[str, Any] | None:
        policy = LivePolicy.load(self.state_root)
        user_message = kwargs.get("user_message")
        if not policy.accepts(user_message):
            return None
        controller = self._live()
        if controller is None:
            return None
        if not controller.capacity_available(policy.max_runs):
            return None
        try:
            return controller.prepare(
                session_id=kwargs.get("session_id", ""),
                turn_id=kwargs.get("turn_id", ""),
                user_message=user_message,
                model=kwargs.get("model", ""),
                platform=kwargs.get("platform", ""),
            )
        except Exception:
            return None

    def api_request_error(self, **kwargs: Any) -> None:
        controller = self._live()
        if controller is None:
            return
        try:
            controller.model_failed(
                session_id=kwargs.get("session_id", ""),
                turn_id=kwargs.get("turn_id", ""),
                model=kwargs.get("model", ""),
                platform=kwargs.get("platform", ""),
                reason=kwargs.get("reason", ""),
                status_code=kwargs.get("status_code"),
            )
        except Exception:
            return

    def live_post_llm_call(self, **kwargs: Any) -> None:
        controller = self._live()
        if controller is None:
            return
        try:
            controller.complete(
                session_id=kwargs.get("session_id", ""),
                turn_id=kwargs.get("turn_id", ""),
                assistant_response=kwargs.get("assistant_response", ""),
                model=kwargs.get("model", ""),
                platform=kwargs.get("platform", ""),
            )
        except Exception:
            return

    def finalize_waiting(self, **kwargs: Any) -> None:
        session_id = kwargs.get("session_id", "")
        if not session_id:
            return
        controller = self._live()
        if controller is None:
            return
        try:
            controller.finalize_waiting(session_id=session_id)
        except Exception:
            return

    def shutdown(self) -> None:
        with self._live_lock:
            if self._live_controller is not None:
                self._live_controller.close()
                self._live_controller = None
        return


def runtime() -> PluginRuntime:
    with _lock:
        if _runtime is None:
            raise RuntimeError("hermes-omega plugin is not registered")
        return _runtime


def _post_llm_call(**kwargs: Any) -> None:
    try:
        runtime().post_llm_call(**kwargs)
        runtime().live_post_llm_call(**kwargs)
    except Exception:
        return


def _pre_llm_call(**kwargs: Any) -> dict[str, Any] | None:
    try:
        return runtime().pre_llm_call(**kwargs)
    except Exception:
        return None


def _api_error_is_terminal(kwargs: dict[str, Any]) -> bool:
    if kwargs.get("retryable") is not True:
        return True
    retry_count = kwargs.get("retry_count")
    max_retries = kwargs.get("max_retries")
    return (
        type(retry_count) is int
        and type(max_retries) is int
        and retry_count >= max_retries
    )


def _api_request_error(**kwargs: Any) -> None:
    try:
        if not _api_error_is_terminal(kwargs):
            return
        runtime().api_request_error(**kwargs)
    except Exception:
        return


def _on_session_end(**kwargs: Any) -> None:
    try:
        runtime().finalize_waiting(**kwargs)
    except Exception:
        return


def _on_session_finalize(**kwargs: Any) -> None:
    try:
        runtime().finalize_waiting(**kwargs)
    finally:
        shutdown()


def _on_session_reset(**_kwargs: Any) -> None:
    shutdown()


def register(ctx: Any) -> None:
    global _runtime
    shutdown()
    with _lock:
        _runtime = PluginRuntime(ctx)
    ctx.register_hook("post_llm_call", _post_llm_call)
    ctx.register_hook("pre_llm_call", _pre_llm_call)
    ctx.register_hook("api_request_error", _api_request_error)
    ctx.register_hook("on_session_end", _on_session_end)
    ctx.register_hook("on_session_finalize", _on_session_finalize)
    ctx.register_hook("on_session_reset", _on_session_reset)


def shutdown() -> None:
    global _runtime
    with _lock:
        current = _runtime
        _runtime = None
    if current is not None:
        current.shutdown()
