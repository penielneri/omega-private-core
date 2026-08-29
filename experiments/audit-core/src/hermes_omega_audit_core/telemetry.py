"""Structured local telemetry with explicit unavailable fields."""
from __future__ import annotations

import json
from dataclasses import dataclass

from .store import AuditStore


@dataclass(frozen=True)
class TelemetryRecord:
    run_id: str
    trace_id: str
    span_id: str
    event_id: str | None
    module_id: str | None
    agent_id: str | None
    prompt_id: str | None
    model_id: str | None
    tool_id: str | None
    memory_ids: tuple[str, ...]
    input_version: str | None
    output_version: str | None
    duration_ms: float
    status: str
    error: str | None
    tokens: int
    model_calls: int
    tool_calls: int
    evidence_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        for name in ("run_id", "trace_id", "span_id", "status"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                raise ValueError(f"{name} must be a non-empty string")
        if isinstance(self.duration_ms, bool) or not isinstance(
            self.duration_ms, (int, float)
        ) or self.duration_ms < 0:
            raise ValueError("duration_ms must be a non-negative number")
        for name in ("tokens", "model_calls", "tool_calls"):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")


class TelemetryLayer:
    def __init__(self, store: AuditStore) -> None:
        self.store = store

    def record(self, record: TelemetryRecord) -> None:
        with self.store.connection:
            self.store.connection.execute(
                """
                INSERT INTO telemetry (
                    span_id, run_id, trace_id, event_id, module_id, agent_id,
                    prompt_id, model_id, tool_id, memory_ids_json,
                    input_version, output_version, duration_ms, status, error,
                    tokens, model_calls, tool_calls, evidence_ids_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.span_id,
                    record.run_id,
                    record.trace_id,
                    record.event_id,
                    record.module_id,
                    record.agent_id,
                    record.prompt_id,
                    record.model_id,
                    record.tool_id,
                    json.dumps(record.memory_ids),
                    record.input_version,
                    record.output_version,
                    float(record.duration_ms),
                    record.status,
                    record.error,
                    record.tokens,
                    record.model_calls,
                    record.tool_calls,
                    json.dumps(record.evidence_ids),
                ),
            )

    def for_run(self, run_id: str) -> list[TelemetryRecord]:
        rows = self.store.connection.execute(
            "SELECT * FROM telemetry WHERE run_id = ? ORDER BY span_id", (run_id,)
        ).fetchall()
        return [
            TelemetryRecord(
                run_id=row["run_id"],
                trace_id=row["trace_id"],
                span_id=row["span_id"],
                event_id=row["event_id"],
                module_id=row["module_id"],
                agent_id=row["agent_id"],
                prompt_id=row["prompt_id"],
                model_id=row["model_id"],
                tool_id=row["tool_id"],
                memory_ids=tuple(json.loads(row["memory_ids_json"])),
                input_version=row["input_version"],
                output_version=row["output_version"],
                duration_ms=row["duration_ms"],
                status=row["status"],
                error=row["error"],
                tokens=row["tokens"],
                model_calls=row["model_calls"],
                tool_calls=row["tool_calls"],
                evidence_ids=tuple(json.loads(row["evidence_ids_json"])),
            )
            for row in rows
        ]
