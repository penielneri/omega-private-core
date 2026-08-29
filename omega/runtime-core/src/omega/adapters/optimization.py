from __future__ import annotations
from .contracts import OptimizationAdapter

class NoopOptimizationAdapter(OptimizationAdapter):
    adapter_id="optimization.none"
    def initialize(self): return {"status":"DISABLED","adapter_id":self.adapter_id}
    def capabilities(self): return ["prompt_versioning_contract"]
    def health(self): return {"status":"BLOCKED_NOT_INSTALLED","adapter_id":self.adapter_id,"reason":"DSPy not installed; no optimization claim"}
    def execute(self,**kwargs): return {"status":"BLOCKED_NOT_INSTALLED","decision":"RETEST"}
