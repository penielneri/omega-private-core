from __future__ import annotations
from datetime import datetime, timezone
from typing import Any
from ..ids import new_id
from .contracts import ObservabilityAdapter

class LocalObservabilityAdapter(ObservabilityAdapter):
    adapter_id="observability.local"
    def __init__(self,runtime): self.runtime=runtime; self.traces={}; self.spans={}
    def initialize(self): return {"status":"READY","adapter_id":self.adapter_id}
    def capabilities(self): return ["trace","span","event","metric","error","local_sqlite_journal"]
    def start_trace(self,*,run_id: str,mission_id: str|None=None):
        trace_id=new_id("trace"); self.traces[trace_id]={"run_id":run_id,"mission_id":mission_id,"started_at":datetime.now(timezone.utc).isoformat()}; self.runtime.emit("TRACE_STARTED",{"trace_id":trace_id,"run_id":run_id,"mission_id":mission_id},trace_id=trace_id); return trace_id
    def start_span(self,trace_id: str,name: str,**kwargs):
        span_id=new_id("span"); self.spans[span_id]={"trace_id":trace_id,"name":name,"started_at":datetime.now(timezone.utc).isoformat()}; self.runtime.emit("SPAN_STARTED",{"span_id":span_id,"trace_id":trace_id,"name":name},trace_id=trace_id); return span_id
    def record_event(self,trace_id: str,event_type: str,payload: dict[str,Any]): self.runtime.emit(event_type,{"trace_id":trace_id,**payload},trace_id=trace_id)
    def record_metric(self,trace_id: str,name: str,value: float,**kwargs): self.runtime.emit("METRIC_RECORDED",{"trace_id":trace_id,"name":name,"value":value,**kwargs},trace_id=trace_id)
    def record_error(self,trace_id: str,error: str,**kwargs): self.runtime.emit("ERROR",{"trace_id":trace_id,"error":error,**kwargs},trace_id=trace_id)
    def end_span(self,span_id: str,**kwargs):
        span=self.spans.get(span_id,{"trace_id":None}); span.update({"ended_at":datetime.now(timezone.utc).isoformat(),"status":kwargs.get("status","OK")}); self.runtime.emit("SPAN_ENDED",{"span_id":span_id,"trace_id":span.get("trace_id"),"status":span["status"]},trace_id=span.get("trace_id")); return span
    def end_trace(self,trace_id: str,**kwargs):
        trace=self.traces.get(trace_id,{}) ; trace.update({"ended_at":datetime.now(timezone.utc).isoformat(),"status":kwargs.get("status","OK")}); self.runtime.emit("TRACE_ENDED",{"trace_id":trace_id,"status":trace["status"]},trace_id=trace_id); return trace
    def health(self): return {"status":"HEALTHY","adapter_id":self.adapter_id,"active_traces":len(self.traces),"active_spans":len(self.spans)}
