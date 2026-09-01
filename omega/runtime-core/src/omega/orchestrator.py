from __future__ import annotations
from contextlib import closing
import json
from datetime import datetime, timezone
from typing import Any, Callable

from .errors import DependencyError, PermissionError, ValidationError
from .ids import new_id
from .safety import ActionRequest, AuthorityStatus, RequesterKind, Reversibility, RiskLevel

class SimulatedCrash(RuntimeError):
    """Controlled crash used only by recovery tests."""

class OmegaOrchestrator:
    def __init__(self, runtime): self.runtime=runtime

    def _save_mission(self, mission):
        with self.runtime.db.transaction() as conn:
            conn.execute("INSERT INTO missions(mission_id,status,payload_json,updated_at) VALUES(?,?,?,?) ON CONFLICT(mission_id) DO UPDATE SET status=excluded.status,payload_json=excluded.payload_json,updated_at=excluded.updated_at", (mission["mission_id"],mission["status"],json.dumps(mission,ensure_ascii=False),datetime.now(timezone.utc).isoformat()))
    def _load_mission(self, mission_id):
        with closing(self.runtime.db.connect()) as conn: row=conn.execute("SELECT payload_json FROM missions WHERE mission_id=?",(mission_id,)).fetchone()
        if not row: raise KeyError(mission_id)
        return json.loads(row[0])
    def _save_task(self, task):
        with self.runtime.db.transaction() as conn:
            conn.execute("INSERT INTO tasks(mission_id,task_id,status,payload_json,updated_at) VALUES(?,?,?,?,?) ON CONFLICT(mission_id,task_id) DO UPDATE SET status=excluded.status,payload_json=excluded.payload_json,updated_at=excluded.updated_at", (task["mission_id"],task["task_id"],task["status"],json.dumps(task,ensure_ascii=False),datetime.now(timezone.utc).isoformat()))
    def _tasks(self, mission_id):
        with closing(self.runtime.db.connect()) as conn: rows=conn.execute("SELECT payload_json FROM tasks WHERE mission_id=? ORDER BY rowid",(mission_id,)).fetchall()
        return [json.loads(r[0]) for r in rows]
    def get_task(self, mission_id, task_id):
        with closing(self.runtime.db.connect()) as conn: row=conn.execute("SELECT payload_json FROM tasks WHERE mission_id=? AND task_id=?",(mission_id,task_id)).fetchone()
        if not row: raise KeyError(task_id)
        return json.loads(row[0])
    def create_mission(self, objective: str, target_state: str, success_criteria: list[str], *, priority: int=0) -> str:
        mission_id=new_id("mission")
        mission={"mission_id":mission_id,"objective":objective,"target_state":target_state,"status":"PENDING","priority":priority,"tasks":[],"current_state":"CREATED","constraints":[],"success_criteria":list(success_criteria),"created_at":datetime.now(timezone.utc).isoformat(),"updated_at":datetime.now(timezone.utc).isoformat(),"completed_at":None}
        self._save_mission(mission); self.runtime.state.active_mission=mission_id; self.runtime.state.active_objective=objective; self.runtime._persist_state(); self.runtime.emit("MISSION_STARTED", {"mission_id":mission_id,"objective":objective}, mission_id=mission_id); return mission_id
    def add_task(self, mission_id: str, task_id: str, objective: str, *, dependencies: list[str] | None=None, priority: int=0) -> dict[str, Any]:
        mission=self._load_mission(mission_id)
        if any(t["task_id"]==task_id for t in self._tasks(mission_id)): raise ValidationError(f"duplicate task: {task_id}")
        task={"task_id":task_id,"mission_id":mission_id,"objective":objective,"status":"PENDING","priority":priority,"dependencies":list(dependencies or []),"required_capabilities":[],"assigned_agent":None,"inputs":{},"outputs":{},"created_at":datetime.now(timezone.utc).isoformat(),"started_at":None,"completed_at":None,"error":None}
        self._save_task(task); mission["tasks"].append(task_id); mission["updated_at"]=datetime.now(timezone.utc).isoformat(); self._save_mission(mission); return task
    def snapshot(self, mission_id): return {"mission":self._load_mission(mission_id),"tasks":self._tasks(mission_id)}
    def run_mission(self, mission_id: str, handlers: dict[str, Callable[[dict[str,Any],dict[str,Any]],dict[str,Any]]], *, crash_after_task: str|None=None, stop_after_task: str|None=None) -> dict[str, Any]:
        mission=self._load_mission(mission_id)
        try:
            self.runtime.guard_action(ActionRequest(
                action="mission.run",
                requester="omega.orchestrator",
                agent_id="omega.orchestrator",
                mission_id=mission_id,
                requester_kind=RequesterKind.SYSTEM,
                authority_status=AuthorityStatus.AUTHORIZED,
                delegated_authority=True,
                authority_scope=("mission.run",),
                risk_level=RiskLevel.R1,
                reversibility=Reversibility.REVERSIBLE,
            ))
        except PermissionError as exc:
            mission["status"]="BLOCKED"; mission["current_state"]="BLOCKED"; mission["error"]="safety gate blocked mission execution"; self._save_mission(mission); self.runtime._set_state_status(self.runtime.status_enum.BLOCKED); self.runtime.emit("MISSION_BLOCKED", {"reason":type(exc).__name__}, mission_id=mission_id); return mission
        mission["status"]="RUNNING"; mission["current_state"]="EXECUTING"; self._save_mission(mission)
        self.runtime.transition(self.runtime.status_enum.EXECUTING)
        while True:
            tasks=self._tasks(mission_id); pending=[t for t in tasks if t["status"] in {"PENDING","READY"}]
            if not pending: break
            completed={t["task_id"] for t in tasks if t["status"]=="COMPLETED"}
            ready=[t for t in pending if all(d in completed for d in t["dependencies"])]
            if not ready:
                mission["status"]="FAILED"; mission["current_state"]="BLOCKED"; self._save_mission(mission); self.runtime._set_state_status(self.runtime.status_enum.BLOCKED); self.runtime.emit("MISSION_FAILED", {"reason":"unsatisfied task dependency"}, mission_id=mission_id); raise DependencyError("no task is ready; dependency cycle or missing dependency")
            task=sorted(ready,key=lambda x:(-x["priority"],x["task_id"]))[0]
            task["inputs"]={}
            for dep in task["dependencies"]: task["inputs"].update(self.get_task(mission_id,dep).get("outputs") or {})
            try:
                self.runtime.guard_action(ActionRequest(
                    action="task.execute",
                    requester="omega.orchestrator",
                    agent_id=task.get("assigned_agent") or "omega.orchestrator",
                    mission_id=mission_id,
                    task_id=task["task_id"],
                    requester_kind=RequesterKind.SYSTEM,
                    authority_status=AuthorityStatus.AUTHORIZED,
                    delegated_authority=True,
                    authority_scope=("task.execute",),
                    risk_level=RiskLevel.R1,
                    reversibility=Reversibility.REVERSIBLE,
                ))
            except PermissionError as exc:
                task["status"]="BLOCKED"; task["error"]="safety gate blocked task execution"; self._save_task(task); mission["status"]="BLOCKED"; mission["current_state"]="BLOCKED"; mission["error"]="safety gate blocked task execution"; self._save_mission(mission); self.runtime._set_state_status(self.runtime.status_enum.BLOCKED); self.runtime.emit("TASK_BLOCKED", {"reason":type(exc).__name__}, mission_id=mission_id, task_id=task["task_id"]); self.runtime.emit("MISSION_BLOCKED", {"task_id":task["task_id"],"reason":type(exc).__name__}, mission_id=mission_id); return mission
            task["status"]="RUNNING"; task["started_at"]=datetime.now(timezone.utc).isoformat(); self._save_task(task); self.runtime.state.active_task=task["task_id"]; self.runtime._persist_state(); self.runtime.emit("TASK_STARTED", {"objective":task["objective"]}, mission_id=mission_id, task_id=task["task_id"])
            handler=handlers.get(task["task_id"])
            if handler is None: raise ValidationError(f"no handler for task {task['task_id']}")
            try: output=handler(dict(task),self.runtime.state.to_dict())
            except Exception as exc:
                task["status"]="FAILED"; task["error"]=f"{type(exc).__name__}: {exc}"; self._save_task(task); mission["status"]="FAILED"; mission["current_state"]="FAILED"; self._save_mission(mission); self.runtime._set_state_status(self.runtime.status_enum.FAILED); self.runtime.emit("TASK_FAILED", {"error":task["error"]}, mission_id=mission_id, task_id=task["task_id"]); self.runtime.emit("MISSION_FAILED", {"task_id":task["task_id"]}, mission_id=mission_id); return mission
            if not isinstance(output,dict): raise ValidationError("task handler must return a dict")
            task["outputs"]=output; task["status"]="COMPLETED"; task["completed_at"]=datetime.now(timezone.utc).isoformat(); self._save_task(task); self.runtime.resources.record_tool_call(); self.runtime.emit("TASK_COMPLETED", {"outputs":output}, mission_id=mission_id, task_id=task["task_id"]); self.runtime.create_checkpoint(mission_id)
            if stop_after_task==task["task_id"]:
                mission["status"]="WAITING"; mission["current_state"]="WAITING"; mission["updated_at"]=datetime.now(timezone.utc).isoformat(); self._save_mission(mission); self.runtime.transition(self.runtime.status_enum.WAITING); checkpoint=self.runtime.create_checkpoint(mission_id); self.runtime.emit("MISSION_WAITING", {"task_id":task["task_id"],"checkpoint_id":checkpoint["checkpoint_id"]}, mission_id=mission_id); return mission
            if crash_after_task==task["task_id"]: raise SimulatedCrash(f"simulated crash after {task['task_id']}")
        mission["status"]="COMPLETED"; mission["current_state"]="VERIFIED"; mission["completed_at"]=datetime.now(timezone.utc).isoformat(); mission["updated_at"]=mission["completed_at"]; self._save_mission(mission); self.runtime.transition(self.runtime.status_enum.VERIFYING); self.runtime.emit("MISSION_COMPLETED", {"target_state":mission["target_state"]}, mission_id=mission_id); self.runtime.transition(self.runtime.status_enum.READY); self.runtime.state.active_task=None; self.runtime._persist_state(); return mission
