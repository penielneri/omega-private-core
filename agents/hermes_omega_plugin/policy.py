"""Fail-closed policy for the HERMES OMEGA observer."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RuntimePolicy:
    observe_enabled: bool = False
    persist_enabled: bool = False
    max_events: int = 256
    max_bytes: int = 256 * 1024

    @classmethod
    def load(cls, state_root: Path) -> "RuntimePolicy":
        path = Path(state_root) / "policy.json"
        if not path.is_file() or path.is_symlink():
            return cls()
        try:
            value: Any = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        if not isinstance(value, dict) or value.get("schema_version") != 1:
            return cls()
        observe = value.get("observe_enabled")
        persist = value.get("persist_enabled")
        if type(observe) is not bool or type(persist) is not bool:
            return cls()
        try:
            max_events = int(value.get("max_events", 256))
            max_bytes = int(value.get("max_bytes", 256 * 1024))
        except (TypeError, ValueError):
            return cls()
        return cls(
            observe_enabled=observe,
            persist_enabled=persist,
            max_events=max(1, min(4096, max_events)),
            max_bytes=max(4096, min(4 * 1024 * 1024, max_bytes)),
        )
