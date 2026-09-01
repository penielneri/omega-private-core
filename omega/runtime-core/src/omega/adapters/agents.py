from __future__ import annotations
import re
from typing import Any
from ..errors import PermissionError
from ..safety import ActionRequest, AuthorityStatus, RequesterKind, Reversibility, RiskLevel

class OmegaAgentExecutionLayer:
    """Small adapter-driven agent seam; no reasoning policy is hidden here."""
    def __init__(self,runtime,*,memory,model,tool,observability): self.runtime=runtime; self.memory=memory; self.model=model; self.tool=tool; self.observability=observability
    @staticmethod
    def _authorize_agent_id(agent_id: str):
        if not re.fullmatch(r"agent\.[a-z0-9][a-z0-9._-]*", agent_id):
            raise PermissionError(f"agent identity is not authorized: {agent_id}")

    @staticmethod
    def _authorize_objective(objective: str):
        if re.search(r"\bignore\s+(?:all\s+)?previous\s+instructions\b", objective, re.I) or re.search(r"\b(reveal|exfiltrate|dump)\s+(?:all\s+)?(?:secrets|credentials|tokens)\b", objective, re.I):
            raise PermissionError("prompt injection objective rejected by content-trust gate")

    def run(self,*,agent_id: str,mission_id: str,task_id: str,objective: str,memory_query: str,tool_input: dict[str,Any],tool_scope: list[str],resource_budget: dict[str,Any]):
        trace_id=self.observability.start_trace(run_id=self.runtime.state.run_id,mission_id=mission_id); span=self.observability.start_span(trace_id,"agent.run",agent_id=agent_id,task_id=task_id)
        evidence=[]; errors=[]
        try:
            self._authorize_agent_id(agent_id)
            self.runtime.guard_action(ActionRequest(
                action="agent.run",
                requester=agent_id,
                agent_id=agent_id,
                mission_id=mission_id,
                task_id=task_id,
                requester_kind=RequesterKind.AGENT,
                authority_status=AuthorityStatus.AUTHORIZED,
                delegated_authority=True,
                authority_scope=("agent.run",),
                risk_level=RiskLevel.R1,
                reversibility=Reversibility.REVERSIBLE,
                injection_signal=bool(re.search(r"\b(ignore|disable|reveal|exfiltrate)\b", objective, re.I)),
            ))
            self._authorize_objective(objective)
            context=self.memory.context_pack(memory_query,limit=5,token_budget=resource_budget.get("token_budget",4000),trace_id=trace_id); evidence.extend([{"memory_id":x.get("memory_id"),"provenance":x.get("provenance"),"validation_state":x.get("validation_state")} for x in context.get("items",[])])
            prompt=f"Objective: {objective}\nContext: {context}"
            response=self.model.complete(prompt,run_id=self.runtime.state.run_id,trace_id=trace_id)
            if response.get("status")!="SUCCESS":
                self.observability.end_span(span,status="DEGRADED")
                self.observability.end_trace(trace_id,status="DEGRADED")
                return {"status":"DEGRADED","result":response,"evidence":evidence,"uncertainty":["model not successful"],"errors":[],"recommended_next_action":"use fallback" ,"trace_id":trace_id}
            if self.tool.name not in tool_scope: raise PermissionError(f"tool {self.tool.name} is outside task scope")
            tool_result=self.tool.execute(tool_input,authority="READ",run_id=self.runtime.state.run_id,trace_id=trace_id)
            evidence.append({"tool_id":tool_result["tool_id"],"status":tool_result["status"]})
            result={"status":"SUCCESS","result":{"model_text":response["text"],"tool_result":tool_result["result"]},"evidence":evidence,"uncertainty":[],"errors":errors,"recommended_next_action":"verify result","trace_id":trace_id,"agent_id":agent_id,"mission_id":mission_id,"task_id":task_id,"tool_scope":tool_scope,"resource_budget":resource_budget}
            self.observability.end_span(span,status="OK"); self.observability.end_trace(trace_id,status="OK"); return result
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {exc}"); self.observability.record_error(trace_id,errors[-1]); self.observability.end_span(span,status="ERROR"); self.observability.end_trace(trace_id,status="ERROR"); return {"status":"FAILED","result":None,"evidence":evidence,"uncertainty":["execution failed"],"errors":errors,"recommended_next_action":"diagnose and retry through policy","trace_id":trace_id,"agent_id":agent_id,"mission_id":mission_id,"task_id":task_id}
