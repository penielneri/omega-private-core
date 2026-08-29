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

_PLUGIN_VERSION = "0.1.0"
_runtime: "PluginRuntime | None" = None
_lock = threading.RLock()


def _active_home() -> Path:
    explicit = os.environ.get("HERMES_HOME")
    if explicit:
        return Path(explicit).resolve()
    from hermes_constants import get_hermes_home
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
        self.state_root = _active_home() / "hermes-omega-runtime"
        self.policy = RuntimePolicy.load(self.state_root)
        self.store = OmegaStore(
            self.state_root,
            persist=self.policy.observe_enabled and self.policy.persist_enabled,
            max_events=self.policy.max_events,
            max_bytes=self.policy.max_bytes,
        )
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

    def shutdown(self) -> None:
        return


def runtime() -> PluginRuntime:
    with _lock:
        if _runtime is None:
            raise RuntimeError("hermes-omega plugin is not registered")
        return _runtime


def _post_llm_call(**kwargs: Any) -> None:
    try:
        runtime().post_llm_call(**kwargs)
    except Exception:
        return


def _on_session_finalize(**_kwargs: Any) -> None:
    shutdown()


def _on_session_reset(**_kwargs: Any) -> None:
    shutdown()


def register(ctx: Any) -> None:
    global _runtime
    shutdown()
    with _lock:
        _runtime = PluginRuntime(ctx)
    ctx.register_hook("post_llm_call", _post_llm_call)
    ctx.register_hook("on_session_finalize", _on_session_finalize)
    ctx.register_hook("on_session_reset", _on_session_reset)


def shutdown() -> None:
    global _runtime
    with _lock:
        current = _runtime
        _runtime = None
    if current is not None:
        current.shutdown()
