from __future__ import annotations
from typing import Any
from ..safety import ActionRequest, AuthorityStatus, RequesterKind, Reversibility, RiskLevel
from .contracts import WorkflowAdapter

class LocalWorkflowAdapter(WorkflowAdapter):
    adapter_id="workflow.local"
    def __init__(self,runtime): self.runtime=runtime; self.active={}
    def initialize(self): return {"status":"READY","adapter_id":self.adapter_id}
    def capabilities(self): return ["start","signal","status","cancel","resume","local_sqlite"]
    def start(self,mission_id: str,handlers: dict[str,Any],**kwargs): self.active[mission_id]="RUNNING"; return self.runtime.orchestrator.run_mission(mission_id,handlers,**kwargs)
    def signal(self,mission_id: str,signal: str,**kwargs): self.runtime.emit("WORKFLOW_SIGNAL",{"mission_id":mission_id,"signal":signal}); return {"status":"ACCEPTED","mission_id":mission_id,"signal":signal}
    def status(self,mission_id: str): return self.runtime.orchestrator._load_mission(mission_id)
    def cancel(self,mission_id: str,reason: str="cancelled",**kwargs):
        requester=kwargs.get("requester","omega.workflow"); human_authorized=kwargs.get("human_authorized",False)
        self.runtime.guard_action(ActionRequest(action="workflow.cancel",requester=requester,requester_kind=RequesterKind.HUMAN,authority_status=(AuthorityStatus.AUTHORIZED if human_authorized is True else AuthorityStatus.UNAUTHORIZED),human_authorized=human_authorized,confirmation_received=human_authorized is True,authority_scope=("workflow.cancel",),risk_level=RiskLevel.R2,reversibility=Reversibility.REVERSIBLE))
        mission=self.runtime.orchestrator._load_mission(mission_id); mission["status"]="CANCELLED"; mission["current_state"]="CANCELLED"; self.runtime.orchestrator._save_mission(mission); self.runtime.emit("MISSION_FAILED",{"reason":reason},mission_id=mission_id); return mission
    def resume(self,mission_id: str,handlers: dict[str,Any]): self.runtime.recovery.recover(); return self.start(mission_id,handlers)
    def health(self): return {"status":"HEALTHY","adapter_id":self.adapter_id,"durable_engine":"SQLite local"}
