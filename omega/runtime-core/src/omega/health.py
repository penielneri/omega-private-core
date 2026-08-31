from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from typing import Any, Callable


ALLOWED_HEALTH_STATES = frozenset(
    {"HEALTHY", "DEGRADED", "UNAVAILABLE", "RECOVERING", "UNKNOWN"}
)


def _status_for_runtime(value: Any) -> str:
    status = str(value or "UNKNOWN").upper()
    if status == "READY":
        return "HEALTHY"
    if status == "RECOVERING":
        return "RECOVERING"
    if status in {"DEGRADED", "FAILED", "BLOCKED", "SAFE_MODE"}:
        return "DEGRADED"
    return "UNKNOWN"


class HealthManager:
    """Health reporting backed only by executed dependency probes.

    Registration, class existence, configuration, and process presence are
    never treated as health evidence. Every returned component state carries
    ``executed=True`` and an operation describing the live check performed.
    """

    probe_revision = "EXECUTED_HEALTH_V1"
    _EVENT_COLUMNS = frozenset(
        {"event_id", "event_type", "timestamp", "run_id", "trace_id", "source", "module"}
    )

    def __init__(self, runtime):
        self.runtime = runtime

    def _execute(
        self,
        name: str,
        operation: Callable[[], dict[str, Any]],
    ) -> dict[str, Any]:
        try:
            observed = operation()
            if not isinstance(observed, dict):
                return {
                    "status": "UNKNOWN",
                    "executed": True,
                    "operation": name,
                    "passed": False,
                    "reason": "probe returned a non-mapping result",
                }
            status = observed.pop("health_status", None)
            if status is None:
                status = "HEALTHY" if observed.get("passed") is True else "DEGRADED"
            status = str(status).upper()
            if status not in ALLOWED_HEALTH_STATES:
                status = "UNKNOWN"
            return {
                "status": status,
                "executed": True,
                "operation": name,
                **observed,
            }
        except (OSError, sqlite3.Error) as exc:
            return {
                "status": "UNAVAILABLE",
                "executed": True,
                "operation": name,
                "passed": False,
                "error_type": type(exc).__name__,
            }
        except Exception as exc:  # a health probe must fail closed, not crash
            return {
                "status": "DEGRADED",
                "executed": True,
                "operation": name,
                "passed": False,
                "error_type": type(exc).__name__,
            }

    def _database_probe(self) -> dict[str, Any]:
        with closing(self.runtime.db.connect()) as connection:
            sentinel = connection.execute("SELECT 1").fetchone()[0]
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            event_rows = connection.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        return {
            "passed": sentinel == 1 and integrity == "ok",
            "integrity_check": str(integrity),
            "event_rows_observed": int(event_rows),
        }

    def _event_bus_probe(self) -> dict[str, Any]:
        with closing(self.runtime.db.connect()) as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(events)").fetchall()}
            missing = sorted(self._EVENT_COLUMNS - columns)
            if missing:
                return {
                    "health_status": "DEGRADED",
                    "passed": False,
                    "reason": "event_schema_incomplete",
                    "missing_columns": missing,
                }
            row = connection.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            invalid = connection.execute(
                """
                SELECT COUNT(*) FROM events
                WHERE event_id IS NULL OR event_id=''
                   OR event_type IS NULL OR event_type=''
                   OR run_id IS NULL OR run_id=''
                   OR trace_id IS NULL OR trace_id=''
                """
            ).fetchone()[0]
        return {
            "passed": int(invalid) == 0,
            "event_rows_observed": int(row),
            "invalid_rows": int(invalid),
            "schema_columns": sorted(columns),
        }

    def _workspace_probe(self) -> dict[str, Any]:
        value = self.runtime.workspace
        serializable = vars(value) if hasattr(value, "__dict__") else value
        encoded = json.dumps(serializable, ensure_ascii=False, sort_keys=True)
        return {"passed": json.loads(encoded) == serializable, "serialized_bytes": len(encoded.encode())}

    def _runtime_probe(self) -> dict[str, Any]:
        persisted = self.runtime.db.load_runtime_state()
        if not isinstance(persisted, dict):
            return {"health_status": "UNKNOWN", "passed": False, "reason": "runtime state absent"}
        runtime_status = persisted.get("status", "UNKNOWN")
        return {
            "health_status": _status_for_runtime(runtime_status),
            "passed": _status_for_runtime(runtime_status) == "HEALTHY",
            "runtime_state": str(runtime_status),
        }

    def _registry_probe(self, name: str, registry: Any) -> dict[str, Any]:
        values = registry.list()
        with closing(self.runtime.db.connect()) as connection:
            persisted = connection.execute(
                "SELECT COUNT(*) FROM registry_items WHERE registry_name=?",
                (name,),
            ).fetchone()[0]
        return {
            "passed": len(values) == int(persisted),
            "registered_observed": len(values),
            "persisted_count": int(persisted),
        }

    @staticmethod
    def _aggregate_status(probes: dict[str, dict[str, Any]]) -> str:
        statuses = {probe.get("status") for probe in probes.values()}
        if "UNAVAILABLE" in statuses:
            return "UNAVAILABLE"
        if "DEGRADED" in statuses:
            return "DEGRADED"
        if "RECOVERING" in statuses:
            return "RECOVERING"
        if "UNKNOWN" in statuses:
            return "UNKNOWN"
        return "HEALTHY"

    def health(self) -> dict[str, Any]:
        probes: dict[str, dict[str, Any]] = {
            "runtime": self._execute("load_runtime_state_and_validate_status", self._runtime_probe),
            "database": self._execute("select_1_and_integrity_check", self._database_probe),
            "event_bus": self._execute("count_persisted_events", self._event_bus_probe),
            "workspace": self._execute("serialize_runtime_workspace", self._workspace_probe),
        }
        for name, registry in self.runtime.registries.items():
            probes[f"registry:{name}"] = self._execute(
                f"list_registry_items:{name}",
                lambda name=name, registry=registry: self._registry_probe(name, registry),
            )
        status = self._aggregate_status(probes)
        return {
            "status": status,
            "executed": True,
            "probe_revision": self.probe_revision,
            "probes": probes,
        }
