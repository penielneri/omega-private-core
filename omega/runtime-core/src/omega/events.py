from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from contextlib import closing
import json
from typing import Any

from .ids import new_id
from .persistence import SQLiteStore
from .sanitize import sanitize_json

@dataclass(frozen=True)
class EventEnvelope:
    event_id: str
    event_type: str
    timestamp: str
    run_id: str
    trace_id: str
    mission_id: str | None
    task_id: str | None
    source: str
    module: str
    operation_id: str | None
    payload: dict[str, Any]
    metadata: dict[str, Any]
    architecture_version: str

    @classmethod
    def create(cls, *, event_type: str, source: str, module: str, run_id: str,
               trace_id: str, payload: dict[str, Any] | None = None,
               metadata: dict[str, Any] | None = None, mission_id: str | None = None,
               task_id: str | None = None, operation_id: str | None = None,
               architecture_version: str = "HOREP-CORE-001") -> "EventEnvelope":
        return cls(new_id("event"), event_type, datetime.now(timezone.utc).isoformat(), run_id,
                   trace_id, mission_id, task_id, source, module, operation_id,
                   sanitize_json(payload or {}), sanitize_json(metadata or {}), architecture_version)

    def record(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id, "event_type": self.event_type, "timestamp": self.timestamp,
            "run_id": self.run_id, "trace_id": self.trace_id, "mission_id": self.mission_id,
            "task_id": self.task_id, "source": self.source, "module": self.module,
            "operation_id": self.operation_id, "payload": sanitize_json(self.payload),
            "metadata": sanitize_json(self.metadata), "architecture_version": self.architecture_version,
        }

class EventBus:
    def __init__(self, store: SQLiteStore, *, architecture_version: str):
        self.store=store; self.architecture_version=architecture_version

    def _publish_conn(self, conn, envelope: EventEnvelope) -> bool:
        rec=envelope.record()
        if conn.execute("SELECT 1 FROM events WHERE event_id=?", (rec["event_id"],)).fetchone(): return False
        op=rec["operation_id"]
        if op and conn.execute("SELECT 1 FROM operations WHERE operation_id=?", (op,)).fetchone(): return False
        conn.execute("""INSERT INTO events(event_id,event_type,timestamp,run_id,trace_id,mission_id,task_id,source,module,operation_id,payload_json,metadata_json,architecture_version)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", (rec["event_id"],rec["event_type"],rec["timestamp"],rec["run_id"],rec["trace_id"],rec["mission_id"],rec["task_id"],rec["source"],rec["module"],rec["operation_id"],json.dumps(rec["payload"],ensure_ascii=False),json.dumps(rec["metadata"],ensure_ascii=False),rec["architecture_version"]))
        if op:
            conn.execute("INSERT INTO operations(operation_id,event_id,result_json) VALUES(?,?,?)", (op,rec["event_id"],json.dumps({"accepted":True,"event_id":rec["event_id"]})))
        return True

    def publish(self, envelope: EventEnvelope, *, conn=None) -> bool:
        if conn is not None: return self._publish_conn(conn,envelope)
        with self.store.transaction() as tx: return self._publish_conn(tx,envelope)

    def query(self, *, event_type: str | None = None, run_id: str | None = None) -> list[dict[str, Any]]:
        clauses=[]; params=[]
        if event_type: clauses.append("event_type=?"); params.append(event_type)
        if run_id: clauses.append("run_id=?"); params.append(run_id)
        where=(" WHERE "+" AND ".join(clauses)) if clauses else ""
        with closing(self.store.connect()) as conn: rows=conn.execute("SELECT * FROM events"+where+" ORDER BY timestamp,event_id",params).fetchall()
        out=[]
        for row in rows:
            item=dict(row); item["payload"]=json.loads(item.pop("payload_json")); item["metadata"]=json.loads(item.pop("metadata_json")); out.append(item)
        return out

    def replay(self, run_id: str | None = None) -> list[dict[str, Any]]: return self.query(run_id=run_id)

    def replay_state(self, *, run_id: str | None = None, required_event_types: set[str] | list[str] | None = None) -> dict[str, Any]:
        events = self.replay(run_id=run_id)
        errors: list[str] = []
        seen_ids: set[str] = set()
        indexes: dict[str, list[int]] = {}
        for index, event in enumerate(events):
            event_id = event["event_id"]
            if event_id in seen_ids:
                errors.append(f"duplicate event_id: {event_id}")
            seen_ids.add(event_id)
            indexes.setdefault(event["event_type"], []).append(index)

        required = set(required_event_types or ())
        missing = sorted(required - set(indexes))
        if missing:
            errors.append(f"missing required event types: {missing}")

        def first_index(event_type: str) -> int | None:
            values = indexes.get(event_type, [])
            return values[0] if values else None

        boot = first_index("SYSTEM_BOOT")
        ready = first_index("SYSTEM_READY")
        mission_started = first_index("MISSION_STARTED")
        if ready is not None and boot is not None and ready < boot:
            errors.append("SYSTEM_READY precedes SYSTEM_BOOT")
        if mission_started is not None and ready is not None and mission_started < ready:
            errors.append("MISSION_STARTED precedes SYSTEM_READY")

        task_started: set[tuple[str | None, str | None]] = set()
        recovery_started = False
        for event in events:
            key = (event.get("mission_id"), event.get("task_id"))
            if event["event_type"] == "TASK_STARTED":
                task_started.add(key)
            elif event["event_type"] == "TASK_COMPLETED" and key not in task_started:
                errors.append(f"TASK_COMPLETED without prior TASK_STARTED: {key}")
            elif event["event_type"] == "RECOVERY_STARTED":
                recovery_started = True
            elif event["event_type"] == "RECOVERY_COMPLETED" and not recovery_started:
                errors.append("RECOVERY_COMPLETED without prior RECOVERY_STARTED")

        state: dict[str, Any] = {"runtime_status": "BOOTING", "missions": {}, "tasks": {}, "last_event_id": events[-1]["event_id"] if events else None}
        for event in events:
            event_type = event["event_type"]
            payload = event.get("payload") or {}
            if event_type == "STATE_CHANGED":
                state["runtime_status"] = payload.get("to", state["runtime_status"])
            elif event_type == "SYSTEM_READY":
                state["runtime_status"] = "READY"
            elif event_type == "MISSION_STARTED" and event.get("mission_id"):
                state["missions"][event["mission_id"]] = "RUNNING"
            elif event_type == "MISSION_COMPLETED" and event.get("mission_id"):
                state["missions"][event["mission_id"]] = "COMPLETED"
            elif event_type == "MISSION_FAILED" and event.get("mission_id"):
                state["missions"][event["mission_id"]] = "FAILED"
            elif event_type == "TASK_STARTED" and event.get("task_id"):
                state["tasks"][f"{event.get('mission_id')}:{event['task_id']}"] = "RUNNING"
            elif event_type == "TASK_COMPLETED" and event.get("task_id"):
                state["tasks"][f"{event.get('mission_id')}:{event['task_id']}"] = "COMPLETED"
            elif event_type == "TASK_FAILED" and event.get("task_id"):
                state["tasks"][f"{event.get('mission_id')}:{event['task_id']}"] = "FAILED"
            elif event_type == "RECOVERY_COMPLETED":
                state["runtime_status"] = "READY"

        return {"status": "INVALID" if errors else "VALID", "errors": errors, "event_count": len(events), "state": state}
