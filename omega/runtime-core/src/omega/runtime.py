from __future__ import annotations
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

from .checkpoints import CheckpointManager
from .events import EventBus, EventEnvelope
from .errors import PermissionError, StateTransitionError, ValidationError
from .health import HealthManager
from .ids import RuntimeIDs, new_id
from .orchestrator import OmegaOrchestrator, SimulatedCrash
from .persistence import SQLiteStore
from .recovery import RecoveryManager
from .registry import PersistentRegistry
from .resources import ResourceManager
from .safety import ActionRequest, RiskLevel, ThreeLawsSafetyLayer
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
        self.safety=ThreeLawsSafetyLayer(event_sink=self._emit_safety_event, state_sink=self._persist_safety_override, initial_override=self.state.safety_override)
        self.checkpoints=CheckpointManager(self.db); self.orchestrator=OmegaOrchestrator(self); self.recovery=RecoveryManager(self); self.health=HealthManager(self)
        self._persist_state()

    @property
    def db_path(self): return self.db.path
    def _persist_state(self):
        self.state.updated_at=datetime.now(timezone.utc).isoformat(); self.state.resource_usage=self.resources.snapshot(); self.db.save_runtime_state(self.state.to_dict())
    def _restore_state(self,data):
        active_override=self.safety.override.snapshot() if hasattr(self,"safety") else self.state.safety_override
        self.state=RuntimeState.from_dict(data)
        if active_override:
            self.state.safety_override=active_override
        self.workspace=self.state.workspace
    def _set_state_status(self,status): self.state.status=status; self.state.updated_at=datetime.now(timezone.utc).isoformat(); self._persist_state()
    def transition(self,new_status: RuntimeStatus):
        old=self.state.status
        if new_status not in _ALLOWED.get(old,set()): raise StateTransitionError(f"invalid transition {old.value} -> {new_status.value}")
        envelope=EventEnvelope.create(event_type="STATE_CHANGED",source="runtime",module="state_machine",run_id=self.ids.run_id,trace_id=self.ids.trace_id,payload={"from":old.value,"to":new_status.value},architecture_version=self.architecture_version)
        with self.db.transaction() as conn:
            self.state.status=new_status; self.state.updated_at=datetime.now(timezone.utc).isoformat(); self.state.resource_usage=self.resources.snapshot(); self.db.save_runtime_state(self.state.to_dict(),conn=conn); self.events.publish(envelope,conn=conn)
    def emit(self,event_type: str,payload: dict[str,Any]|None=None,*,mission_id=None,task_id=None,operation_id=None,trace_id=None):
        return self.events.publish(EventEnvelope.create(event_type=event_type,source="omega_runtime",module="runtime",run_id=self.ids.run_id,trace_id=trace_id or self.ids.trace_id,mission_id=mission_id or self.state.active_mission,task_id=task_id or self.state.active_task,operation_id=operation_id,payload=payload or {},architecture_version=self.architecture_version))
    def _emit_safety_event(self,event: dict[str,Any]):
        return self.emit(
            event.get("event_type", "OMEGA_SAFETY_EVENT"),
            event,
            mission_id=event.get("mission_id") or self.state.active_mission,
            task_id=event.get("task_id") or self.state.active_task,
            operation_id=event.get("safety_decision_id") or event.get("incident_id"),
            trace_id=event.get("trace_id") or self.ids.trace_id,
        )
    def _persist_safety_override(self, snapshot: dict[str,Any]):
        self.state.safety_override=dict(snapshot)
        self._persist_state()
        return True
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
    def guard_action(self, request: ActionRequest):
        """Evaluate a material action through the transversal safety gate."""
        if not isinstance(request, ActionRequest):
            raise ValidationError("runtime safety gate requires ActionRequest")
        restricted_states={RuntimeStatus.BOOTING,RuntimeStatus.INITIALIZING,RuntimeStatus.SAFE_MODE,RuntimeStatus.BLOCKED,RuntimeStatus.FAILED,RuntimeStatus.SHUTTING_DOWN}
        preservation={"checkpoint","backup","rollback","state_validation","corruption_detection","safe_mode","dependency_verification","audit_preservation","release_resources","authorized_shutdown","shutdown"}
        safe_read=(request.risk_level==RiskLevel.R0 and not request.external_effect and not request.physical_effect) or request.normalized_action.startswith("read") or request.normalized_action in {"inspect","health_check"}
        if self.state.status in restricted_states and not safe_read and request.normalized_action not in preservation:
            request=replace(request,security_status="BLOCKED")
        return self.safety.guard(request)
    def request_shutdown(self, *, requester: str, human_authorized: bool):
        """Run the bounded authorized-shutdown protocol without auto-restart."""
        result=self.safety.request_shutdown(
            requester=requester,
            human_authorized=human_authorized,
            save_safe_state=lambda: self.create_checkpoint(),
            release_resources=lambda: self.resources.snapshot(),
        )
        if result.get("status")=="COMPLETED":
            self._set_state_status(RuntimeStatus.SHUTTING_DOWN)
            self.emit("AUTHORIZED_SHUTDOWN_COMPLETED", {"safety_decision_id":result["safety_decision_id"],"automatic_restart":False})
        return result
    def authorize(self,authority: str)->bool:
        if self.state.status==RuntimeStatus.SAFE_MODE and authority in {"REVERSIBLE_WRITE","EXTERNAL_WRITE","HIGH_IMPACT_ACTION"}: raise PermissionError(f"{authority} blocked in SAFE_MODE")
        if authority in {"REVERSIBLE_WRITE","EXTERNAL_WRITE","HIGH_IMPACT_ACTION"}:
            raise PermissionError(f"{authority} requires an explicit Three Laws ActionRequest")
        return authority in {"THINK","READ","RESEARCH","SIMULATE","DRAFT","RECOMMEND"}
