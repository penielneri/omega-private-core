"""Transactional capability and evidence registries."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .store import AuditStore


ALLOWED_STATUSES = {
    "DEFINED",
    "IMPLEMENTED",
    "TESTED",
    "VALIDATED",
    "DEGRADED",
    "BLOCKED",
    "SIMULATED",
}


@dataclass(frozen=True)
class ModuleRecord:
    module_id: str
    name: str
    version: str
    status: str
    integration_scope: str
    reason: str
    run_id: str
    row_digest: str


@dataclass(frozen=True)
class EvidenceRecord:
    evidence_id: str
    module_id: str
    kind: str
    path: str
    sha256: str
    execution_state: str
    run_id: str
    payload: dict[str, Any] | None = None


class CapabilityRegistry:
    def __init__(self, store: AuditStore) -> None:
        self.store = store

    def upsert(self, record: ModuleRecord) -> None:
        if record.status not in ALLOWED_STATUSES:
            raise ValueError(f"invalid status: {record.status}")
        with self.store.connection:
            self.store.connection.execute(
                """
                INSERT INTO capabilities (
                    module_id, name, version, status, integration_scope,
                    reason, run_id, row_digest
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(module_id) DO UPDATE SET
                    name=excluded.name,
                    version=excluded.version,
                    status=excluded.status,
                    integration_scope=excluded.integration_scope,
                    reason=excluded.reason,
                    run_id=excluded.run_id,
                    row_digest=excluded.row_digest,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (
                    record.module_id,
                    record.name,
                    record.version,
                    record.status,
                    record.integration_scope,
                    record.reason,
                    record.run_id,
                    record.row_digest,
                ),
            )

    def get(self, module_id: str) -> ModuleRecord:
        row = self.store.connection.execute(
            "SELECT * FROM capabilities WHERE module_id = ?", (module_id,)
        ).fetchone()
        if row is None:
            raise KeyError(module_id)
        return ModuleRecord(
            module_id=row["module_id"],
            name=row["name"],
            version=row["version"],
            status=row["status"],
            integration_scope=row["integration_scope"],
            reason=row["reason"],
            run_id=row["run_id"],
            row_digest=row["row_digest"],
        )

    def all(self) -> list[ModuleRecord]:
        rows = self.store.connection.execute(
            "SELECT module_id FROM capabilities ORDER BY module_id"
        ).fetchall()
        return [self.get(row["module_id"]) for row in rows]


class EvidenceRegistry:
    def __init__(self, store: AuditStore) -> None:
        self.store = store

    def add(self, record: EvidenceRecord) -> None:
        if (
            len(record.sha256) != 64
            or any(character not in "0123456789abcdef" for character in record.sha256)
        ):
            raise ValueError("evidence SHA-256 must be 64 lowercase hex characters")
        with self.store.connection:
            self.store.connection.execute(
                """
                INSERT INTO evidence (
                    evidence_id, module_id, kind, path, sha256,
                    execution_state, run_id, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(evidence_id) DO NOTHING
                """,
                (
                    record.evidence_id,
                    record.module_id,
                    record.kind,
                    record.path,
                    record.sha256,
                    record.execution_state,
                    record.run_id,
                    json.dumps(record.payload, sort_keys=True, separators=(",", ":"))
                    if record.payload is not None
                    else None,
                ),
            )

    def for_module(self, module_id: str) -> list[EvidenceRecord]:
        rows = self.store.connection.execute(
            "SELECT * FROM evidence WHERE module_id = ? ORDER BY kind, path",
            (module_id,),
        ).fetchall()
        return [
            EvidenceRecord(
                evidence_id=row["evidence_id"],
                module_id=row["module_id"],
                kind=row["kind"],
                path=row["path"],
                sha256=row["sha256"],
                execution_state=row["execution_state"],
                run_id=row["run_id"],
                payload=json.loads(row["payload_json"])
                if row["payload_json"] is not None
                else None,
            )
            for row in rows
        ]
