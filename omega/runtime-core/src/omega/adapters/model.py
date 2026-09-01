from __future__ import annotations
import hashlib, json, os, subprocess
from typing import Any
from ..errors import ModelError
from ..ids import new_id
from ..safety import ActionRequest, AuthorityStatus, RequesterKind, Reversibility, RiskLevel
from .contracts import ModelGatewayAdapter

class DeterministicModelGateway(ModelGatewayAdapter):
    adapter_id="model.deterministic"
    model_id="model.deterministic.v1"
    def __init__(self,runtime): self.runtime=runtime; self.initialized=False
    def initialize(self):
        self.initialized=True; self.runtime.registries["models"].register(self.model_id,{"provider":"local","model_name":"deterministic-v1","capabilities":["complete","embed"],"status":"TESTED"}); return {"status":"READY","model_id":self.model_id}
    def capabilities(self): return ["complete","embed","usage"]
    def complete(self,prompt: str,*,run_id: str,trace_id: str,**kwargs):
        self.runtime.resources.record_model_call(tokens=len(prompt.split()),estimated_cost=0.0)
        self.runtime.emit("MODEL_REQUEST",{"model_id":self.model_id,"prompt_digest":hashlib.sha256(prompt.encode()).hexdigest()},operation_id=kwargs.get("operation_id"),trace_id=trace_id)
        response={"status":"SUCCESS","model_id":self.model_id,"text":f"DETERMINISTIC_RESPONSE:{prompt.strip()}","usage":{"prompt_tokens":len(prompt.split()),"completion_tokens":1},"run_id":run_id,"trace_id":trace_id}
        self.runtime.emit("MODEL_RESPONSE",{"model_id":self.model_id,"status":"SUCCESS","usage":response["usage"]},trace_id=trace_id)
        return response
    def embed(self,texts: list[str],**kwargs):
        return [[(sum(text.encode())%997)/997.0, len(text.split())/100.0] for text in texts]
    def rerank(self,query: str,documents: list[str],**kwargs): return sorted(documents,key=lambda d: len(set(query.lower().split())&set(d.lower().split())),reverse=True)
    def models(self): return [{"model_id":self.model_id,"status":"TESTED"}]
    def usage(self): return self.runtime.resources.snapshot()
    def health(self): return {"status":"HEALTHY" if self.initialized else "DEFINED","adapter_id":self.adapter_id,"model_id":self.model_id,"external":False}

class HermesModelGatewayAdapter(ModelGatewayAdapter):
    adapter_id="model.hermes-configured"
    def __init__(self,runtime,*,allow_external: bool=False,runner=None,hermes_bin: str="hermes"):
        self.runtime=runtime; self.model=None; self.provider=None; self.allow_external=bool(allow_external); self.last_external_success=False; self._runner=runner or subprocess.run; self.hermes_bin=hermes_bin
    def initialize(self):
        try:
            proc=subprocess.run(["hermes","config","get","model","--json"],text=True,capture_output=True,timeout=20,check=False)
            data=json.loads(proc.stdout) if proc.returncode==0 else {}
            self.provider=data.get("provider"); self.model=data.get("default") or data.get("model")
        except Exception: pass
        return {"status":self.health()["status"],"adapter_id":self.adapter_id}
    def capabilities(self): return ["configured_model_detection","complete_external_opt_in" if self.allow_external else "complete_external_blocked","health"]
    def health(self): return {"status":"VALIDATED_BOUNDED_SMOKE" if self.last_external_success else ("READY_EXTERNAL_OPT_IN" if self.allow_external and self.provider else ("CONFIGURED_NOT_VALIDATED" if not self.allow_external else "EXTERNAL_PROVIDER_UNINITIALIZED")),"adapter_id":self.adapter_id,"provider":self.provider,"model":self.model,"external":self.allow_external,"billing_provenance":"NOT_OBSERVED"}
    def complete(self,prompt: str,*,run_id: str|None=None,trace_id: str|None=None,**kwargs):
        if not self.allow_external:
            return {"status":"BLOCKED_EXTERNAL","error":"External provider invocation is disabled without explicit allow_external opt-in"}
        if not isinstance(prompt,str) or not prompt.strip():
            return {"status":"FAILED","error":"prompt is required"}
        self.runtime.guard_action(ActionRequest(
            action="model.complete",
            requester="omega.model",
            requester_kind=RequesterKind.SYSTEM,
            authority_status=AuthorityStatus.AUTHORIZED,
            delegated_authority=True,
            authority_scope=("MODEL_CALL", "model.complete"),
            risk_level=RiskLevel.R1,
            reversibility=Reversibility.REVERSIBLE,
        ))
        provider=self.provider or "openai-codex"
        model=self.model or "gpt-5.6-luna"
        argv=[self.hermes_bin,"chat","--query-file","-","-Q","--provider",provider,"--model",model,"--toolsets","safe","--ignore-rules","--max-turns","1","--reasoning","minimal","--source","omega-runtime-model","--in",os.path.dirname(self.runtime.db_path)]
        try:
            proc=self._runner(argv,input=prompt+"\n",text=True,capture_output=True,timeout=120,check=False,cwd=os.path.dirname(self.runtime.db_path))
        except Exception as exc:
            return {"status":"BLOCKED_EXTERNAL","error":f"external model runner failed: {type(exc).__name__}","provider":provider,"model":model}
        lines=[line for line in (proc.stdout or "").splitlines() if not line.lower().startswith("session_id:")]
        text="\n".join(lines).strip()
        session_id=next((line.split(":",1)[1].strip() for line in (proc.stdout or "").splitlines() if line.lower().startswith("session_id:")),None)
        if proc.returncode != 0 or not text:
            return {"status":"BLOCKED_EXTERNAL","error":"external model returned no successful text","provider":provider,"model":model,"exit_code":proc.returncode}
        self.last_external_success=True
        self.runtime.resources.record_model_call(tokens=len(prompt.split()),estimated_cost=0.0)
        self.runtime.emit("MODEL_REQUEST",{"provider":provider,"model_id":model,"prompt_digest":hashlib.sha256(prompt.encode()).hexdigest()},trace_id=trace_id or self.runtime.ids.trace_id)
        response={"status":"SUCCESS","provider":provider,"model_id":model,"text":text,"run_id":run_id or self.runtime.state.run_id,"trace_id":trace_id or self.runtime.ids.trace_id,"session_id":session_id,"usage":{"prompt_tokens":len(prompt.split()),"completion_tokens":len(text.split()),"cost":"NOT_OBSERVED"},"billing_provenance":"NOT_OBSERVED"}
        self.runtime.emit("MODEL_RESPONSE",{"provider":provider,"model_id":model,"status":"SUCCESS","session_id":session_id},trace_id=response["trace_id"])
        return response
    def embed(self,*args,**kwargs): return {"status":"BLOCKED_EXTERNAL"}
    def rerank(self,*args,**kwargs): return {"status":"BLOCKED_EXTERNAL"}
    def models(self): return [{"provider":self.provider,"model":self.model,"status":"CONFIGURED_NOT_VALIDATED"}]
    def usage(self): return self.runtime.resources.snapshot()

class ModelRouter:
    def __init__(self,adapters): self.adapters=list(adapters)
    def select(self,*,task_type: str,complexity: str,risk: str,latency_requirement: str,cost_budget: float,capabilities_required: list[str]):
        for adapter in self.adapters:
            available=set(adapter.capabilities())
            if all(cap in available for cap in capabilities_required) and adapter.health().get("status") in {"HEALTHY","READY","TESTED"}:
                return {"selected_model":getattr(adapter,"model_id",adapter.adapter_id),"fallbacks":[getattr(a,"model_id",a.adapter_id) for a in self.adapters if a is not adapter],"reason":f"first healthy adapter for {task_type}/{complexity}/{risk}; no learned routing data"}
        return {"selected_model":None,"fallbacks":[],"reason":"NO_HEALTHY_MODEL"}
