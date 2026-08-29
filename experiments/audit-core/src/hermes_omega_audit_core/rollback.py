"""Versioned registry snapshots and transactional rollback."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from .store import AuditStore


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


@dataclass(frozen=True)
class RegistrySnapshot:
    snapshot_id: str
    run_id: str
    payload_digest: str


@dataclass(frozen=True)
class RollbackResult:
    restored: bool
    restored_digest: str


class RollbackManager:
    def __init__(self, store: AuditStore) -> None:
        self.store = store

    def _payload(self) -> dict[str, list[dict[str, Any]]]:
        capabilities = [
            dict(row)
            for row in self.store.connection.execute(
                """
                SELECT module_id, name, version, status, integration_scope,
                       reason, run_id, row_digest
                FROM capabilities ORDER BY module_id
                """
            ).fetchall()
        ]
        evidence = [
            dict(row)
            for row in self.store.connection.execute(
                """
                SELECT evidence_id, module_id, kind, path, sha256,
                       execution_state, run_id, payload_json
                FROM evidence ORDER BY evidence_id
                """
            ).fetchall()
        ]
        return {"capabilities": capabilities, "evidence": evidence}

    def snapshot(self, *, run_id: str) -> RegistrySnapshot:
        if not isinstance(run_id, str) or not run_id:
            raise ValueError("run_id must be a non-empty string")
        payload = self._payload()
        payload_digest = _digest(payload)
        snapshot_id = hashlib.sha256(
            f"{run_id}:{payload_digest}".encode()
        ).hexdigest()
        with self.store.connection:
            self.store.connection.execute(
                """
                INSERT OR IGNORE INTO registry_snapshots
                    (snapshot_id, run_id, payload_json, payload_digest)
                VALUES (?, ?, ?, ?)
                """,
                (snapshot_id, run_id, _canonical(payload), payload_digest),
            )
        return RegistrySnapshot(snapshot_id, run_id, payload_digest)

    def restore(self, snapshot_id: str, *, expected_run_id: str) -> RollbackResult:
        row = self.store.connection.execute(
            "SELECT * FROM registry_snapshots WHERE snapshot_id = ?", (snapshot_id,)
        ).fetchone()
        if row is None:
            raise KeyError(snapshot_id)
        if row["run_id"] != expected_run_id:
            raise PermissionError("foreign-run snapshot rejected")
        payload = json.loads(row["payload_json"])
        if _digest(payload) != row["payload_digest"]:
            raise ValueError("snapshot digest mismatch")
        expected_snapshot_id = hashlib.sha256(
            f"{row['run_id']}:{row['payload_digest']}".encode()
        ).hexdigest()
        if snapshot_id != expected_snapshot_id:
            raise ValueError("snapshot ID is not bound to payload digest")
        with self.store.connection:
            self.store.connection.execute("DELETE FROM evidence")
            self.store.connection.execute("DELETE FROM capabilities")
            for item in payload["capabilities"]:
                self.store.connection.execute(
                    """
                    INSERT INTO capabilities (
                        module_id, name, version, status, integration_scope,
                        reason, run_id, row_digest
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["module_id"],
                        item["name"],
                        item["version"],
                        item["status"],
                        item["integration_scope"],
                        item["reason"],
                        item["run_id"],
                        item["row_digest"],
                    ),
                )
            for item in payload["evidence"]:
                self.store.connection.execute(
                    """
                    INSERT INTO evidence (
                        evidence_id, module_id, kind, path, sha256,
                        execution_state, run_id, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["evidence_id"],
                        item["module_id"],
                        item["kind"],
                        item["path"],
                        item["sha256"],
                        item["execution_state"],
                        item["run_id"],
                        item.get("payload_json"),
                    ),
                )
        restored_digest = _digest(self._payload())
        if restored_digest != row["payload_digest"]:
            raise RuntimeError("rollback verification failed")
        return RollbackResult(restored=True, restored_digest=restored_digest)
