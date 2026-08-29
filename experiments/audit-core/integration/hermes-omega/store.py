"""Bounded local metadata store for OMEGA lifecycle observations."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


_ALLOWED_FIELDS = {
    "plugin_version",
    "process_id",
    "session_sha256",
    "turn_sha256",
    "user_sha256",
    "assistant_sha256",
    "user_chars",
    "assistant_chars",
    "model",
    "platform",
    "reason",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _safe_scalar(value: Any) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return value[:256]
    return str(value)[:256]


class OmegaStore:
    def __init__(self, root: Path, *, persist: bool, max_events: int, max_bytes: int) -> None:
        self.root = Path(root).resolve()
        self.persist = bool(persist)
        self.max_events = max(1, min(4096, int(max_events)))
        self.max_bytes = max(4096, min(4 * 1024 * 1024, int(max_bytes)))
        self.database_path = self.root / "runtime.sqlite3"
        self._lock = threading.Lock()

    def _connect(self) -> sqlite3.Connection:
        self.root.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            self.root.chmod(0o700)
        connection = sqlite3.connect(self.database_path, timeout=5)
        if os.name != "nt":
            self.database_path.chmod(0o600)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                event_type TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                metadata_bytes INTEGER NOT NULL CHECK(metadata_bytes >= 0)
            )
            """
        )
        return connection

    def record(self, event_id: str, event_type: str, details: Mapping[str, Any]) -> bool:
        if not self.persist:
            return False
        if not isinstance(event_id, str) or not event_id:
            return False
        if not isinstance(event_type, str) or not event_type:
            return False
        if not isinstance(details, Mapping):
            return False
        metadata = {
            key: _safe_scalar(value)
            for key, value in details.items()
            if key in _ALLOWED_FIELDS
        }
        metadata_json = json.dumps(metadata, sort_keys=True, separators=(",", ":"))
        metadata_bytes = len(metadata_json.encode("utf-8"))
        with self._lock:
            try:
                with closing(self._connect()) as connection:
                    with connection:
                        count, used = connection.execute(
                            "SELECT COUNT(*), COALESCE(SUM(metadata_bytes), 0) FROM events"
                        ).fetchone()
                        if int(count) >= self.max_events:
                            return False
                        if int(used) + metadata_bytes > self.max_bytes:
                            return False
                        cursor = connection.execute(
                            """
                            INSERT OR IGNORE INTO events
                                (event_id, event_type, observed_at, metadata_json, metadata_bytes)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (event_id, event_type[:64], _now(), metadata_json, metadata_bytes),
                        )
                        return cursor.rowcount == 1
            except (OSError, sqlite3.Error):
                return False
