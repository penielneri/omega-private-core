from __future__ import annotations
import subprocess
from pathlib import Path
from typing import Any
from ..safety import ActionRequest, AuthorityStatus, RequesterKind, Reversibility, RiskLevel
from .contracts import EvaluationAdapter

class LocalEvaluationAdapter(EvaluationAdapter):
    adapter_id="evaluation.local"
    def __init__(self,runtime): self.runtime=runtime
    def initialize(self): return {"status":"READY","adapter_id":self.adapter_id}
    def capabilities(self): return ["unit","integration","e2e","local_only"]
    def execute(self,kind="unit",**kwargs):
        return {"status":"AVAILABLE","kind":kind,"artifact":"artifacts/HERMES_RUNTIME_TEST_REPORT.json"}
    def health(self): return {"status":"HEALTHY","adapter_id":self.adapter_id}

class GBrainEvalsAdapter(EvaluationAdapter):
    adapter_id="evaluation.gbrain-evals"
    def __init__(self,runtime,root: str|Path="/opt/data/hermes-technology-integration/sandboxes/T01/gbrain-evals"):
        self.runtime=runtime; self.root=Path(root); self.bun=Path("/opt/data/home/.bun/bin/bun")
    def initialize(self): return {"status":self.health()["status"],"adapter_id":self.adapter_id}
    def capabilities(self): return ["brainbench","retrieval","robustness","holdout","regression"]
    def health(self):
        if not self.root.exists() or not (self.root/"package.json").exists(): return {"status":"BLOCKED","adapter_id":self.adapter_id,"reason":"sandbox evaluator absent"}
        return {"status":"HEALTHY","adapter_id":self.adapter_id,"root":str(self.root),"installed":True,"production_promotion":"LIMITED_LOCAL_ONLY"}
    def execute(self,kind="unit",timeout=180,**kwargs):
        if kind!="unit": return {"status":"NOT_RUN","reason":"full benchmark requires explicit bounded invocation"}
        self.runtime.guard_action(ActionRequest(action="evaluation.run",requester="omega.evaluation",requester_kind=RequesterKind.SYSTEM,authority_status=AuthorityStatus.AUTHORIZED,delegated_authority=True,authority_scope=("evaluation.run",),risk_level=RiskLevel.R1,reversibility=Reversibility.REVERSIBLE))
        try:
            proc=subprocess.run([str(self.bun),"test","test/eval/"],cwd=self.root,text=True,capture_output=True,timeout=timeout,check=False)
            return {"status":"PASS" if proc.returncode==0 else "FAIL","exit_code":proc.returncode,"stdout":proc.stdout[-4000:],"stderr":proc.stderr[-2000:]}
        except Exception as exc: return {"status":"BLOCKED","error":f"{type(exc).__name__}: {exc}"}
