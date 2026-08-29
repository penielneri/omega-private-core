from __future__ import annotations
from datetime import datetime, timezone
from typing import Any

from .checkpoints import CheckpointManager
from .events import EventBus, EventEnvelope
from .errors import PermissionError, StateTransitionError
from .health import HealthManager
from .ids import RuntimeIDs, new_id
from .orchestrator import OmegaOrchestrator, SimulatedCrash
from .persistence import SQLiteStore
from .recovery import RecoveryManager
from .registry import PersistentRegistry
from .resources import ResourceManager
from .state import RuntimeState, RuntimeStatus

_ALLOWED={
 RuntimeStatus.BOOTING:{RuntimeStatus.INITIALIZING,RuntimeStatus.FAILED,RuntimeStatus.SAFE_MODE,RuntimeStatus.RECOVERING},
 RuntimeStatus.INITIALIZING:{RuntimeStatus.READY,RuntimeStatus.DEGRADED,RuntimeStatus.FAILED,RuntimeStatus.SAFE_MODE},
 RuntimeStatus.READY:{RuntimeStatus.OBSERVING,RuntimeStatus.RETRIEVING,RuntimeStatus.RESEARCHING,RuntimeStatus.LEARNING,RuntimeStatus.REASONING,RuntimeStatus.PLANNING,RuntimeStatus.DECIDING,RuntimeStatus.EXECUTING,RuntimeStatus.WAITING,RuntimeStatus.DEGRADED,RuntimeStatus.SAFE_MODE,RuntimeStatus.SHUTTING_DOWN,RuntimeStatus.FAILED},
 RuntimeStatus.EXECUTING:{RuntimeStatus.VERIFYING,RuntimeStatus.DEGRADED,RuntimeStatus.FAILED,RuntimeStatus.WAITING,RuntimeStatus.RECOVERING},
 RuntimeStatus.VERIFYING:{RuntimeStatus.CONSOLIDATING,RuntimeStatus.READY,RuntimeStatus.DEGRADED,RuntimeStatus.FAILED},
 RuntimeStatus.CONSOLIDATING:{RuntimeStatus.READY,RuntimeStatus.DEGRADED,RuntimeStatus.FAILED},
 RuntimeStatus.DEGRADED:{RuntimeStatus.RECOVERING,RuntimeStatus.READY,RuntimeStatus.SAFE_MODE,RuntimeStatus.FAILED,RuntimeStatus.SHUTTING_DOWN},
 RuntimeStatus.RECOVERING:{RuntimeStatus.READY,RuntimeStatus.DEGRADED,RuntimeStatus.FAILED},
 RuntimeStatus.WAITING:{RuntimeStatus.READY,RuntimeStatus.EXECUTING,RuntimeStatus.DEGRADED,RuntimeStatus.SHUTTING_DOWN},
 RuntimeStatus.SAFE_MODE:{RuntimeStatus.RECOVERING,RuntimeStatus.READY,RuntimeStatus.SHUTTING_DOWN},
 RuntimeStatus.FAILED:{RuntimeStatus.RECOVERING,RuntimeStatus.SAFE_MODE,RuntimeStatus.SHUTTING_DOWN},
 RuntimeStatus.BLOCKED:{RuntimeStatus.RECOVERING,RuntimeStatus.SAFE_MODE,RuntimeStatus.SHUTTING_DOWN},
}

class HERMESOmegaRuntime:
    status_enum=RuntimeStatus
    def __init__(self, db_path: str, *, runtime_version: str="0.1.0", architecture_version: str="HOREP-CORE-001"):
        self.db=SQLiteStore(db_path); self.architecture_version=architecture_version; self.runtime_version=runtime_version; self.ids=RuntimeIDs.create(); persisted=self.db.load_runtime_state()
        if persisted:
            self.state=RuntimeState.from_dict(persisted)
            self.state.run_id=self.state.run_id or self.ids.run_id
            self.state.trace_id=self.state.trace_id or self.ids.trace_id
            self.ids=RuntimeIDs(run_id=self.state.run_id,trace_id=self.state.trace_id,mission_id=self.ids.mission_id,task_id=self.ids.task_id,event_id=self.ids.event_id,experiment_id=self.ids.experiment_id,change_id=self.ids.change_id,prompt_id=self.ids.prompt_id,agent_id=self.ids.agent_id,model_id=self.ids.model_id,tool_id=self.ids.tool_id)
        else:
            self.state=RuntimeState(system_id=new_id("system"),runtime_version=runtime_version,architecture_version=architecture_version,run_id=self.ids.run_id,trace_id=self.ids.trace_id)
        self.events=EventBus(self.db,architecture_version=architecture_version); self.resources=ResourceManager()
        self.workspace=self.state.workspace
        self.registries={name:PersistentRegistry(self.db,name) for name in ("capabilities","agents","models","tools","cron_jobs","evidence","experiments","configuration")}
        self.checkpoints=CheckpointManager(self.db); self.orchestrator=OmegaOrchestrator(self); self.recovery=RecoveryManager(self); self.health=HealthManager(self)
        self._persist_state()

    @property
    def db_path(self): return self.db.path
    def _persist_state(self):
        self.state.updated_at=datetime.now(timezone.utc).isoformat(); self.state.resource_usage=self.resources.snapshot(); self.db.save_runtime_state(self.state.to_dict())
    def _restore_state(self,data): self.state=RuntimeState.from_dict(data); self.workspace=self.state.workspace
    def _set_state_status(self,status): self.state.status=status; self.state.updated_at=datetime.now(timezone.utc).isoformat(); self._persist_state()
    def transition(self,new_status: RuntimeStatus):
        old=self.state.status
        if new_status not in _ALLOWED.get(old,set()): raise StateTransitionError(f"invalid transition {old.value} -> {new_status.value}")
        envelope=EventEnvelope.create(event_type="STATE_CHANGED",source="runtime",module="state_machine",run_id=self.ids.run_id,trace_id=self.ids.trace_id,payload={"from":old.value,"to":new_status.value},architecture_version=self.architecture_version)
        with self.db.transaction() as conn:
            self.state.status=new_status; self.state.updated_at=datetime.now(timezone.utc).isoformat(); self.state.resource_usage=self.resources.snapshot(); self.db.save_runtime_state(self.state.to_dict(),conn=conn); self.events.publish(envelope,conn=conn)
    def emit(self,event_type: str,payload: dict[str,Any]|None=None,*,mission_id=None,task_id=None,operation_id=None,trace_id=None):
        return self.events.publish(EventEnvelope.create(event_type=event_type,source="omega_runtime",module="runtime",run_id=self.ids.run_id,trace_id=trace_id or self.ids.trace_id,mission_id=mission_id or self.state.active_mission,task_id=task_id or self.state.active_task,operation_id=operation_id,payload=payload or {},architecture_version=self.architecture_version))
    def boot(self):
        if self.state.status==RuntimeStatus.READY: return
        self.transition(RuntimeStatus.INITIALIZING); self.emit("SYSTEM_BOOT", {"runtime_version":self.runtime_version}); self.transition(RuntimeStatus.READY); self.emit("SYSTEM_READY", {"system_id":self.state.system_id})
    def create_checkpoint(self,mission_id=None):
        payload={"runtime_state":self.state.to_dict()}
        if mission_id: payload["mission_snapshot"]=self.orchestrator.snapshot(mission_id)
        checkpoint=self.checkpoints.create(payload); self.state.last_checkpoint=checkpoint["checkpoint_id"]; self._persist_state(); self.emit("CHECKPOINT_CREATED",{"checkpoint_id":checkpoint["checkpoint_id"]},mission_id=mission_id); return checkpoint
    def enter_safe_mode(self,reason: str):
        if self.state.status!=RuntimeStatus.SAFE_MODE: self.transition(RuntimeStatus.SAFE_MODE)
        self.emit("SECURITY_ALERT",{"reason":reason,"mode":"SAFE_MODE"})
    def authorize(self,authority: str)->bool:
        if self.state.status==RuntimeStatus.SAFE_MODE and authority in {"REVERSIBLE_WRITE","EXTERNAL_WRITE","HIGH_IMPACT_ACTION"}: raise PermissionError(f"{authority} blocked in SAFE_MODE")
        return authority in {"THINK","READ","RESEARCH","SIMULATE","DRAFT","RECOMMEND","REVERSIBLE_WRITE","EXTERNAL_WRITE","HIGH_IMPACT_ACTION"}
