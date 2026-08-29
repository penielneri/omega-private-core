from __future__ import annotations
from dataclasses import dataclass, asdict
import time
from typing import Any

@dataclass
class ResourceUsage:
    model_calls: int=0; tool_calls: int=0; tokens: int=0; execution_time: float=0.0; parallel_tasks: int=0; estimated_cost: float=0.0
    def snapshot(self) -> dict[str, Any]: return asdict(self)

class ResourceManager:
    def __init__(self): self.usage=ResourceUsage(); self._started=time.monotonic()
    def record_model_call(self, *, tokens: int=0, estimated_cost: float=0.0): self.usage.model_calls+=1; self.usage.tokens+=int(tokens); self.usage.estimated_cost+=float(estimated_cost); self._sync()
    def record_tool_call(self): self.usage.tool_calls+=1; self._sync()
    def _sync(self): self.usage.execution_time=max(self.usage.execution_time,time.monotonic()-self._started)
    def snapshot(self): self._sync(); return self.usage.snapshot()
