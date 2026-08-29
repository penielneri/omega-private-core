"""Transactional SQLite substrate for the local audit overlay."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from types import TracebackType
from typing import Self


class AuditStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=FULL")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS events (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                event_type TEXT NOT NULL,
                run_id TEXT NOT NULL,
                trace_id TEXT NOT NULL,
                parent_event_id TEXT,
                source TEXT NOT NULL,
                module_id TEXT,
                agent_id TEXT,
                architecture_version TEXT,
                prompt_version TEXT,
                model_id TEXT,
                tool_id TEXT,
                timestamp TEXT NOT NULL,
                operation_id TEXT,
                payload_json TEXT NOT NULL,
                evidence_ids_json TEXT NOT NULL,
                event_digest TEXT NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_events_operation_unique
                ON events(operation_id) WHERE operation_id IS NOT NULL;
            CREATE TABLE IF NOT EXISTS capabilities (
                module_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                version TEXT NOT NULL,
                status TEXT NOT NULL,
                integration_scope TEXT NOT NULL,
                reason TEXT NOT NULL,
                run_id TEXT NOT NULL,
                row_digest TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS evidence (
                evidence_id TEXT PRIMARY KEY,
                module_id TEXT NOT NULL REFERENCES capabilities(module_id),
                kind TEXT NOT NULL,
                path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                execution_state TEXT NOT NULL,
                run_id TEXT NOT NULL,
                payload_json TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_evidence_module
                ON evidence(module_id);
            CREATE TABLE IF NOT EXISTS registry_snapshots (
                snapshot_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                payload_digest TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS experiments (
                experiment_id TEXT PRIMARY KEY,
                protocol_json TEXT NOT NULL,
                protocol_digest TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT 'PREREGISTERED',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS gaps (
                gap_id TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL,
                priority_index INTEGER NOT NULL,
                priority_band TEXT NOT NULL,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS telemetry (
                span_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                trace_id TEXT NOT NULL,
                event_id TEXT,
                module_id TEXT,
                agent_id TEXT,
                prompt_id TEXT,
                model_id TEXT,
                tool_id TEXT,
                memory_ids_json TEXT NOT NULL,
                input_version TEXT,
                output_version TEXT,
                duration_ms REAL NOT NULL,
                status TEXT NOT NULL,
                error TEXT,
                tokens INTEGER NOT NULL,
                model_calls INTEGER NOT NULL,
                tool_calls INTEGER NOT NULL,
                evidence_ids_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_telemetry_run ON telemetry(run_id);
            """
        )
        evidence_columns = {
            row[1] for row in self.connection.execute("PRAGMA table_info(evidence)")
        }
        if "payload_json" not in evidence_columns:
            self.connection.execute("ALTER TABLE evidence ADD COLUMN payload_json TEXT")
        self.connection.commit()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if exc_type is None:
            self.connection.commit()
        else:
            self.connection.rollback()
        self.connection.close()
