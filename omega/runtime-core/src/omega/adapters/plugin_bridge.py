from __future__ import annotations

from contextlib import closing
import json
import sqlite3
from pathlib import Path
from typing import Any

from ..events import EventEnvelope
from .contracts import AdapterBase


class HermesOmegaPluginBridge(AdapterBase):
    """Read-only, idempotent projection from the Hermes observer DB.

    The plugin-owned SQLite schema is intentionally kept separate from the
    OMEGA core database. This adapter projects only the already-bounded hashes,
    counts and labels emitted by the plugin; it never reads raw turn text or
    executes tools/providers.
    """

    adapter_id = "live.hermes-omega-plugin-bridge"
    _EVENT_TYPES = {"PLUGIN_REGISTERED", "TURN_OBSERVED"}

    def __init__(self, runtime, *, source_db: str | Path = "${HERMES_HOME}/hermes-omega-plugin-state/runtime.sqlite3"):
        self.runtime = runtime
        self.source_db = Path(source_db).expanduser().resolve()

    def initialize(self):
        return {"status": self.health()["status"], "adapter_id": self.adapter_id}

    def capabilities(self):
        return ["read_plugin_observations", "project_events", "idempotency", "metadata_only"]

    def health(self):
        if not self.source_db.is_file() or self.source_db.is_symlink():
            return {"status": "BLOCKED", "adapter_id": self.adapter_id, "source_db": str(self.source_db)}
        try:
            with closing(sqlite3.connect(f"file:{self.source_db}?immutable=1", uri=True)) as connection:
                columns = {row[1] for row in connection.execute("PRAGMA table_info(events)").fetchall()}
            expected = {"event_id", "event_type", "observed_at", "metadata_json"}
            if not expected.issubset(columns):
                return {"status": "BLOCKED", "adapter_id": self.adapter_id, "source_db": str(self.source_db), "reason": "plugin schema mismatch"}
        except sqlite3.Error:
            return {"status": "DEGRADED", "adapter_id": self.adapter_id, "source_db": str(self.source_db)}
        return {"status": "HEALTHY", "adapter_id": self.adapter_id, "source_db": str(self.source_db), "metadata_only": True}

    def sync(self) -> dict[str, Any]:
        health = self.health()
        if health["status"] not in {"HEALTHY", "DEGRADED"}:
            return {"status": "BLOCKED", "source_db": str(self.source_db), "accepted": 0, "duplicates": 0, "invalid": 0}
        accepted = duplicates = invalid = source_rows = 0
        try:
            with closing(sqlite3.connect(f"file:{self.source_db}?immutable=1", uri=True)) as connection:
                rows = connection.execute("SELECT event_id,event_type,observed_at,metadata_json FROM events ORDER BY sequence").fetchall()
                for source_event_id, source_event_type, observed_at, metadata_json in rows:
                    source_rows += 1
                    if not isinstance(source_event_id, str) or not source_event_id or source_event_type not in self._EVENT_TYPES:
                        invalid += 1
                        continue
                    try:
                        metadata = json.loads(metadata_json)
                    except (TypeError, json.JSONDecodeError):
                        invalid += 1
                        continue
                    if not isinstance(metadata, dict):
                        invalid += 1
                        continue
                    envelope = EventEnvelope.create(
                        event_type=f"HERMES_{source_event_type}",
                        source="hermes-omega-plugin",
                        module="live_bridge",
                        run_id=self.runtime.ids.run_id,
                        trace_id=self.runtime.ids.trace_id,
                        operation_id=f"hermes-omega:{source_event_id}",
                        payload={"source_event_id": source_event_id, "observed_at": observed_at, "metadata": metadata},
                        architecture_version=self.runtime.architecture_version,
                    )
                    if self.runtime.events.publish(envelope):
                        accepted += 1
                    else:
                        duplicates += 1
        except (OSError, sqlite3.Error):
            return {"status": "DEGRADED", "source_db": str(self.source_db), "source_rows": source_rows, "accepted": accepted, "duplicates": duplicates, "invalid": invalid}
        return {"status": "PASS_LOCAL", "source_db": str(self.source_db), "source_rows": source_rows, "accepted": accepted, "duplicates": duplicates, "invalid": invalid, "metadata_only": True}