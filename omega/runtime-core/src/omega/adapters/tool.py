from __future__ import annotations
from typing import Any
from ..errors import PermissionError, ValidationError
from ..safety import ActionRequest, AuthorityStatus, RequesterKind, Reversibility, RiskLevel
from .contracts import ToolAdapter

class DeterministicToolAdapter(ToolAdapter):
    def __init__(self,runtime,*,name="echo"):
        self.runtime=runtime; self.adapter_id=f"tool.{name}"; self.name=name; self.initialized=False
    def initialize(self):
        self.initialized=True; self.runtime.registries["tools"].register(self.adapter_id,{"name":self.name,"side_effect_level":"READ","reversible":True,"status":"TESTED"}); return {"status":"READY","tool_id":self.adapter_id}
    def capabilities(self): return ["describe","validate_input","execute","read_only"]
    def describe(self): return {"tool_id":self.adapter_id,"name":self.name,"read_scope":"local-test","write_scope":[],"side_effect_level":"READ","reversible":True}
    def validate_input(self,payload):
        errors=[]
        if not isinstance(payload,dict): errors.append("payload must be an object")
        elif not isinstance(payload.get("text"),str): errors.append("text must be a string")
        return {"valid":not errors,"errors":errors}
    def execute(self,payload,*,authority="READ",run_id=None,trace_id=None):
        validation=self.validate_input(payload)
        if not validation["valid"]: raise ValidationError("; ".join(validation["errors"]))
        if authority not in {"READ","SIMULATE","DRAFT","RECOMMEND","REVERSIBLE_WRITE"}: raise PermissionError(f"{authority} is not permitted for {self.adapter_id}")
        self.runtime.guard_action(ActionRequest(
            action=self.adapter_id,
            requester="omega.tool",
            requester_kind=RequesterKind.SYSTEM,
            authority_status=AuthorityStatus.AUTHORIZED,
            delegated_authority=True,
            authority_scope=(authority, self.adapter_id, self.name),
            risk_level=(RiskLevel.R0 if authority == "READ" else RiskLevel.R1),
            reversibility=Reversibility.REVERSIBLE,
            metadata={"tool_id": self.adapter_id},
        ))
        self.runtime.resources.record_tool_call(); self.runtime.emit("TOOL_CALL",{"tool_id":self.adapter_id,"authority":authority},trace_id=trace_id)
        result={"status":"SUCCESS","tool_id":self.adapter_id,"result":payload["text"],"run_id":run_id,"trace_id":trace_id}
        self.runtime.emit("TOOL_RESULT",{"tool_id":self.adapter_id,"status":"SUCCESS"},trace_id=trace_id)
        return result
    def health(self): return {"status":"HEALTHY" if self.initialized else "DEFINED","adapter_id":self.adapter_id}
