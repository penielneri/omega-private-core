from __future__ import annotations
from typing import Any

class AdapterBase:
    adapter_id = "adapter"
    def initialize(self) -> dict[str, Any]: return {"status":"READY"}
    def health(self) -> dict[str, Any]: return {"status":"UNKNOWN","adapter_id":self.adapter_id}
    def capabilities(self) -> list[str]: return []
    def execute(self, **kwargs) -> dict[str, Any]: raise NotImplementedError
    def status(self) -> dict[str, Any]: return self.health()
    def shutdown(self) -> dict[str, Any]: return {"status":"SHUTDOWN","adapter_id":self.adapter_id}

class MemoryAdapter(AdapterBase):
    def remember(self, content: str, **kwargs): raise NotImplementedError
    def recall(self, query: str, **kwargs): raise NotImplementedError
    def search(self, query: str, **kwargs): return self.recall(query, **kwargs)
    def update(self, memory_id: str, **kwargs): raise NotImplementedError
    def forget(self, memory_id: str, **kwargs): raise NotImplementedError
    def context_pack(self, query: str, **kwargs): return {"query":query,"results":self.recall(query, **kwargs)}

class ModelGatewayAdapter(AdapterBase):
    def complete(self, prompt: str, **kwargs): raise NotImplementedError
    def embed(self, texts: list[str], **kwargs): raise NotImplementedError
    def rerank(self, query: str, documents: list[str], **kwargs): raise NotImplementedError
    def models(self): return []
    def usage(self): return {}

class ToolAdapter(AdapterBase):
    def describe(self): return {"name":self.adapter_id,"capabilities":self.capabilities()}
    def validate_input(self, payload): return {"valid":True,"errors":[]}

class ObservabilityAdapter(AdapterBase):
    def start_trace(self, **kwargs): raise NotImplementedError
    def start_span(self, trace_id: str, name: str, **kwargs): raise NotImplementedError
    def record_event(self, trace_id: str, event_type: str, payload: dict[str,Any]): raise NotImplementedError
    def record_metric(self, trace_id: str, name: str, value: float, **kwargs): raise NotImplementedError
    def record_error(self, trace_id: str, error: str, **kwargs): raise NotImplementedError
    def end_span(self, span_id: str, **kwargs): raise NotImplementedError
    def end_trace(self, trace_id: str, **kwargs): raise NotImplementedError

class EvaluationAdapter(AdapterBase): pass
class OptimizationAdapter(AdapterBase): pass
class WorkflowAdapter(AdapterBase):
    def start(self, **kwargs): raise NotImplementedError
    def signal(self, **kwargs): raise NotImplementedError
    def status(self, **kwargs): raise NotImplementedError
    def cancel(self, mission_id: str, reason: str = "cancelled", **kwargs): raise NotImplementedError
    def resume(self, **kwargs): raise NotImplementedError
class NotificationAdapter(AdapterBase): pass
