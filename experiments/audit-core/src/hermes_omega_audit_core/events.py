"""Typed, idempotent event journal with deterministic replay."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict, dataclass, field
from typing import Any

from .store import AuditStore


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


@dataclass(frozen=True)
class Event:
    event_id: str
    event_type: str
    run_id: str
    trace_id: str
    source: str
    timestamp: str
    payload: dict[str, Any]
    evidence_ids: tuple[str, ...] = field(default_factory=tuple)
    parent_event_id: str | None = None
    module_id: str | None = None
    agent_id: str | None = None
    architecture_version: str | None = None
    prompt_version: str | None = None
    model_id: str | None = None
    tool_id: str | None = None
    operation_id: str | None = None

    def __post_init__(self) -> None:
        for name in ("event_id", "event_type", "run_id", "trace_id", "source", "timestamp"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                raise ValueError(f"{name} must be a non-empty string")
        if not isinstance(self.payload, dict):
            raise TypeError("payload must be a dict")
        if not isinstance(self.evidence_ids, tuple) or not all(
            isinstance(item, str) and item for item in self.evidence_ids
        ):
            raise TypeError("evidence_ids must be a tuple of non-empty strings")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def digest(self) -> str:
        return hashlib.sha256(_canonical(self.to_dict()).encode()).hexdigest()


class EventJournal:
    def __init__(self, store: AuditStore) -> None:
        self.store = store

    def append(self, event: Event) -> bool:
        try:
            with self.store.connection:
                self.store.connection.execute(
                    """
                    INSERT INTO events (
                        event_id, event_type, run_id, trace_id, parent_event_id,
                        source, module_id, agent_id, architecture_version,
                        prompt_version, model_id, tool_id, timestamp, operation_id,
                        payload_json, evidence_ids_json, event_digest
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.event_id,
                        event.event_type,
                        event.run_id,
                        event.trace_id,
                        event.parent_event_id,
                        event.source,
                        event.module_id,
                        event.agent_id,
                        event.architecture_version,
                        event.prompt_version,
                        event.model_id,
                        event.tool_id,
                        event.timestamp,
                        event.operation_id,
                        _canonical(event.payload),
                        _canonical(list(event.evidence_ids)),
                        event.digest(),
                    ),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def replay(self) -> list[Event]:
        rows = self.store.connection.execute(
            "SELECT * FROM events ORDER BY sequence ASC"
        ).fetchall()
        events: list[Event] = []
        for row in rows:
            event = Event(
                event_id=row["event_id"],
                event_type=row["event_type"],
                run_id=row["run_id"],
                trace_id=row["trace_id"],
                parent_event_id=row["parent_event_id"],
                source=row["source"],
                module_id=row["module_id"],
                agent_id=row["agent_id"],
                architecture_version=row["architecture_version"],
                prompt_version=row["prompt_version"],
                model_id=row["model_id"],
                tool_id=row["tool_id"],
                timestamp=row["timestamp"],
                operation_id=row["operation_id"],
                payload=json.loads(row["payload_json"]),
                evidence_ids=tuple(json.loads(row["evidence_ids_json"])),
            )
            if event.digest() != row["event_digest"]:
                raise ValueError(f"event digest mismatch: {event.event_id}")
            events.append(event)
        return events

    def replay_digest(self) -> str:
        payload = [event.to_dict() for event in self.replay()]
        return hashlib.sha256(_canonical(payload).encode()).hexdigest()
