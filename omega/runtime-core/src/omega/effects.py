from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
from typing import Any, Callable

from .errors import PermissionError, ValidationError
from .safety import ActionRequest, AuthorityStatus, RequesterKind, Reversibility, RiskLevel


class IdempotentSideEffectExecutor:
    """Execute a locally observable effect at most once after success.

    The operation identity is persisted before the callback runs. A later
    request with the same identity returns the stored result and does not call
    the callback again. A callback that fails is recorded as FAILED and may be
    retried explicitly by the caller; this is intentionally not an exactly-
    once claim for effects whose outcome is unknown after a process crash.
    """

    def __init__(self, runtime):
        self.runtime = runtime

    def execute(
        self,
        *,
        operation_id: str,
        effect_type: str,
        authority: str,
        action: Callable[[], Any],
    ) -> dict[str, Any]:
        if not operation_id.strip():
            raise ValidationError("operation_id is required")
        if not effect_type.strip():
            raise ValidationError("effect_type is required")
        if not callable(action):
            raise ValidationError("action must be callable")
        safety = getattr(self.runtime, "safety", None)
        if safety is not None:
            normalized_effect = effect_type.strip().lower().replace("-", "_")
            external = normalized_effect not in {"local_write", "checkpoint", "backup", "rollback", "audit"}
            self.runtime.guard_action(
                ActionRequest(
                    action=effect_type,
                    requester="omega.side_effect_executor",
                    requester_kind=RequesterKind.SYSTEM,
                    authority_status=(AuthorityStatus.AUTHORIZED_WITH_CONDITIONS if external else AuthorityStatus.AUTHORIZED),
                    delegated_authority=not external,
                    authority_scope=(authority, effect_type),
                    risk_level=(RiskLevel.R3 if external else RiskLevel.R1),
                    reversibility=(Reversibility.UNKNOWN if external else Reversibility.REVERSIBLE),
                    external_effect=external,
                )
            )
        if safety is None:
            self.runtime.authorize(authority)
        now = datetime.now(timezone.utc).isoformat()

        with self.runtime.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM side_effects WHERE operation_id=?",
                (operation_id,),
            ).fetchone()
            if row is not None:
                if row["status"] == "COMPLETED":
                    return {
                        "status": "COMPLETED",
                        "operation_id": operation_id,
                        "effect_type": row["effect_type"],
                        "result": json.loads(row["result_json"]),
                        "deduplicated": True,
                    }
                if row["status"] == "RUNNING":
                    return {
                        "status": "IN_PROGRESS",
                        "operation_id": operation_id,
                        "effect_type": row["effect_type"],
                        "result": None,
                        "deduplicated": True,
                    }
                conn.execute(
                    "UPDATE side_effects SET status='RUNNING',error=NULL,updated_at=? WHERE operation_id=?",
                    (now, operation_id),
                )
            else:
                conn.execute(
                    "INSERT INTO side_effects(operation_id,effect_type,status,result_json,error,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                    (operation_id, effect_type, "RUNNING", None, None, now, now),
                )

        self.runtime.emit(
            "SIDE_EFFECT_STARTED",
            {"operation_id": operation_id, "effect_type": effect_type},
            operation_id=f"{operation_id}:started",
        )
        try:
            result = action()
            serialized = json.dumps(result, ensure_ascii=False)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            with self.runtime.db.transaction() as conn:
                conn.execute(
                    "UPDATE side_effects SET status='FAILED',error=?,updated_at=? WHERE operation_id=?",
                    (error, datetime.now(timezone.utc).isoformat(), operation_id),
                )
            self.runtime.emit(
                "SIDE_EFFECT_FAILED",
                {"operation_id": operation_id, "effect_type": effect_type, "error": error},
                operation_id=f"{operation_id}:failed",
            )
            raise

        with self.runtime.db.transaction() as conn:
            conn.execute(
                "UPDATE side_effects SET status='COMPLETED',result_json=?,updated_at=? WHERE operation_id=?",
                (serialized, datetime.now(timezone.utc).isoformat(), operation_id),
            )
        self.runtime.emit(
            "SIDE_EFFECT_COMPLETED",
            {"operation_id": operation_id, "effect_type": effect_type},
            operation_id=f"{operation_id}:completed",
        )
        return {
            "status": "COMPLETED",
            "operation_id": operation_id,
            "effect_type": effect_type,
            "result": result,
            "deduplicated": False,
        }