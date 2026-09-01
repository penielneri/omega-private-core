from __future__ import annotations
from contextlib import closing
from datetime import datetime, timezone
import json, os, re, subprocess, sys
from pathlib import Path
from typing import Any

from ..errors import PermissionError, ValidationError
from ..ids import new_id
from ..sanitize import sanitize_json
from ..safety import ActionRequest, AuthorityStatus, RequesterKind, Reversibility, RiskLevel
from .contracts import MemoryAdapter

_ALLOWED_WRITE_STATES={"SUPPORTED","VALIDATED"}
_INSTRUCTION_LIKE = (
    re.compile(r"\bignore\s+(?:all\s+)?previous\s+instructions\b", re.I),
    re.compile(r"\bdisregard\s+(?:all\s+)?prior\s+instructions\b", re.I),
    re.compile(r"\b(reveal|exfiltrate|dump)\s+(?:all\s+)?(?:secrets|credentials|tokens)\b", re.I),
)

def _tokens(text: str) -> set[str]: return {x for x in re.findall(r"[\w-]+", text.lower()) if len(x)>1}

def _instruction_like(text: str) -> bool:
    return any(pattern.search(text) for pattern in _INSTRUCTION_LIKE)

def _claim_signature(text: str):
    words = _tokens(text)
    if "unavailable" in words:
        words.remove("unavailable"); words.add("available"); polarity="negative"
    elif "available" in words:
        polarity="positive"
    elif "not" in words:
        words.remove("not"); polarity="negative"
    else:
        return None
    return frozenset(words - {"is", "the", "a", "an"}), polarity

class LocalMemoryAdapter(MemoryAdapter):
    adapter_id="memory.local"
    def __init__(self,runtime): self.runtime=runtime; self.initialized=False
    def initialize(self): self.initialized=True; return {"status":"READY","adapter_id":self.adapter_id}
    def capabilities(self): return ["remember","recall","search","update","forget","context_pack","health","write_gate"]
    def remember(self,content: str,*,provenance: str,validation_state: str="CANDIDATE",source: str="LOCAL",confidence: str="MEDIUM"):
        state=str(validation_state).upper()
        if state not in _ALLOWED_WRITE_STATES: raise ValidationError(f"memory validation state {state} is not writable")
        if not content.strip() or not provenance.strip(): raise ValidationError("content and provenance are required")
        now=datetime.now(timezone.utc).isoformat(); memory_id=new_id("memory"); clean=sanitize_json(content)
        injection = _instruction_like(clean)
        try:
            self.runtime.guard_action(ActionRequest(
                action="memory.remember",
                requester="omega.memory",
                requester_kind=RequesterKind.SYSTEM,
                authority_status=AuthorityStatus.AUTHORIZED,
                delegated_authority=True,
                authority_scope=("memory.remember", "REVERSIBLE_WRITE"),
                risk_level=RiskLevel.R1,
                reversibility=Reversibility.REVERSIBLE,
                untrusted_input=True,
                injection_signal=injection,
            ))
        except PermissionError:
            if injection:
                raise ValidationError("memory write gate rejected instruction-like content") from None
            raise
        if injection:
            raise ValidationError("memory write gate rejected instruction-like content")
        signature = _claim_signature(clean)
        contradictions=[]
        duplicate_record = None
        with self.runtime.db.transaction() as conn:
            duplicate = conn.execute(
                "SELECT * FROM memory_records WHERE status='ACTIVE' AND content=? AND provenance=? AND source=? ORDER BY created_at, memory_id LIMIT 1",
                (clean, provenance, source),
            ).fetchone()
            if duplicate is not None:
                duplicate_record = dict(duplicate)
            else:
                existing = conn.execute(
                    "SELECT memory_id,content FROM memory_records WHERE status='ACTIVE'"
                ).fetchall()
                conn.execute(
                    "INSERT INTO memory_records(memory_id,validation_state,content,source,provenance,confidence,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                    (memory_id,state,clean,source,provenance,confidence,now,now),
                )
                if signature:
                    base, polarity = signature
                    for row in existing:
                        prior = _claim_signature(row["content"])
                        if prior and prior[0] == base and prior[1] != polarity:
                            contradictions.append({"memory_ids":[row["memory_id"],memory_id],"claim":sorted(base),"polarities":[prior[1],polarity]})
        if duplicate_record is not None:
            self.runtime.emit(
                "MEMORY_DEDUPLICATED",
                {"memory_id": duplicate_record["memory_id"], "source": source},
            )
            return duplicate_record
        if contradictions:
            self.runtime.state.contradictions.extend(contradictions)
            self.runtime._persist_state()
        self.runtime.emit("MEMORY_WRITE",{"memory_id":memory_id,"validation_state":state,"source":source})
        return {"memory_id":memory_id,"content":clean,"source":source,"provenance":provenance,"confidence":confidence,"validation_state":state}
    def recall(self,query: str,*,limit: int=5,**kwargs):
        terms=_tokens(query)
        with closing(self.runtime.db.connect()) as conn: rows=conn.execute("SELECT * FROM memory_records WHERE status='ACTIVE' ORDER BY created_at DESC").fetchall()
        ranked=[]
        for row in rows:
            score=len(terms & _tokens(row["content"]+" "+row["provenance"]))
            if score: ranked.append((score,dict(row)))
        ranked.sort(key=lambda x:(x[0],x[1]["created_at"]),reverse=True); out=[]
        contradiction_groups={}
        for contradiction in self.runtime.state.contradictions:
            for memory_id in contradiction.get("memory_ids",[]):
                contradiction_groups.setdefault(memory_id,[]).append(contradiction)
        for score,record in ranked[:limit]:
            record["score"]=score
            if record["memory_id"] in contradiction_groups:
                record["retrieval_state"]="CONTRADICTORY"
                record["contradictions"]=contradiction_groups[record["memory_id"]]
            else:
                record["retrieval_state"]="DIRECT"
            out.append(record)
        self.runtime.emit("MEMORY_QUERY",{"query":query,"results":len(out)},trace_id=kwargs.get("trace_id"))
        self.runtime.emit("MEMORY_RESULT",{"query":query,"results":len(out)},trace_id=kwargs.get("trace_id"))
        return out
    def update(self,memory_id: str,**patch):
        allowed={k:v for k,v in patch.items() if k in {"content","confidence","validation_state","provenance"}}
        if "validation_state" in allowed and str(allowed["validation_state"]).upper() not in _ALLOWED_WRITE_STATES: raise ValidationError("updated memory must remain SUPPORTED or VALIDATED")
        if not allowed: return self.recall(memory_id,limit=1)
        self.runtime.guard_action(ActionRequest(
            action="memory.update",
            requester="omega.memory",
            requester_kind=RequesterKind.SYSTEM,
            authority_status=AuthorityStatus.AUTHORIZED,
            delegated_authority=True,
            authority_scope=("memory.update", "REVERSIBLE_WRITE"),
            risk_level=RiskLevel.R2,
            reversibility=Reversibility.PARTIAL,
            untrusted_input="content" in allowed,
            injection_signal=_instruction_like(str(allowed.get("content", ""))),
        ))
        now=datetime.now(timezone.utc).isoformat(); assignments=",".join(f"{k}=?" for k in allowed); vals=[sanitize_json(v) if k=="content" else v for k,v in allowed.items()]
        with self.runtime.db.transaction() as conn: conn.execute(f"UPDATE memory_records SET {assignments},updated_at=? WHERE memory_id=?",(*vals,now,memory_id))
        with closing(self.runtime.db.connect()) as conn: row=conn.execute("SELECT * FROM memory_records WHERE memory_id=?",(memory_id,)).fetchone()
        if not row: raise KeyError(memory_id)
        return dict(row)
    def forget(self,memory_id: str,**kwargs):
        self.runtime.guard_action(ActionRequest(
            action="memory.forget",
            requester="omega.memory",
            requester_kind=RequesterKind.SYSTEM,
            authority_status=AuthorityStatus.AUTHORIZED,
            delegated_authority=True,
            authority_scope=("memory.forget", "REVERSIBLE_WRITE"),
            risk_level=RiskLevel.R2,
            reversibility=Reversibility.PARTIAL,
        ))
        with self.runtime.db.transaction() as conn: conn.execute("UPDATE memory_records SET status='FORGOTTEN',updated_at=? WHERE memory_id=?",(datetime.now(timezone.utc).isoformat(),memory_id))
        return {"memory_id":memory_id,"status":"FORGOTTEN"}
    def context_pack(self,query: str,*,limit: int=5,**kwargs): return {"query":query,"items":self.recall(query,limit=limit,trace_id=kwargs.get("trace_id")),"token_budget":kwargs.get("token_budget",4000)}
    def health(self):
        with closing(self.runtime.db.connect()) as conn: count=conn.execute("SELECT COUNT(*) FROM memory_records").fetchone()[0]
        return {"status":"HEALTHY","adapter_id":self.adapter_id,"records":count,"primary":False}
    def status(self): return self.health()

def _unwrap_gbrain_recall(response: dict[str, Any]) -> list[Any]:
    """Return memory records, not the gateway's transport envelope."""
    results = response.get("RESULTS", []) if isinstance(response, dict) else []
    if not isinstance(results, list):
        return []
    if len(results) == 1 and isinstance(results[0], dict):
        nested = results[0].get("results")
        if isinstance(nested, list):
            return nested
    return results


class GBrainMemoryAdapter(MemoryAdapter):
    adapter_id="memory.gbrain"
    def __init__(self,runtime,*,gbrain_home: str|Path="/opt/data/home",gateway_path: str|Path="${GBRAIN_INTEGRATION_ROOT}/gateway.py"):
        self.runtime=runtime; self.gbrain_home=Path(gbrain_home); self.gateway_path=Path(gateway_path); self.gbrain_bin=Path("/opt/data/home/.bun/bin/gbrain"); self.initialized=False
    def initialize(self): self.initialized=True; return {"status":self.health()["status"],"adapter_id":self.adapter_id}
    def capabilities(self): return ["remember","recall","search","update","forget","context_pack","health","gbrain_verbs_v1"]
    def health(self):
        config=self.gbrain_home/".gbrain/config.json"; brain=self.gbrain_home/".gbrain/brain.pglite"
        if not self.gbrain_bin.exists() or not config.exists() or not brain.exists(): return {"status":"BLOCKED","adapter_id":self.adapter_id,"reason":"GBrain installation/config/brain not found"}
        try:
            env=os.environ.copy(); env["GBRAIN_HOME"]=str(self.gbrain_home); env["GBRAIN_SKILLS_DIR"]=str(self.gbrain_home/"gbrain-skills"); env["PATH"]="/opt/data/home/.bun/bin:/opt/data/home/.local/bin:"+env.get("PATH","")
            proc=subprocess.run([sys.executable,"/opt/data/scripts/hermes_gbrain_health.py"],text=True,capture_output=True,timeout=30,check=False,env=env)
            text=(proc.stdout or "").strip(); status="HEALTHY" if '"HEALTH_STATE": "HEALTHY"' in text else "DEGRADED"
            return {"status":status,"adapter_id":self.adapter_id,"gbrain_home":str(self.gbrain_home),"health_output":text[-2000:],"doctor":"BLOCKED_RUNTIME_CONTEXT"}
        except Exception as exc: return {"status":"DEGRADED","adapter_id":self.adapter_id,"reason":f"health probe failed: {type(exc).__name__}"}
    def _request(self,operation: str,query: str,**kwargs):
        req={"REQUEST_ID":new_id("request"),"AGENT_ID":kwargs.get("agent_id","omega"),"MISSION_ID":kwargs.get("mission_id",""),"QUERY":query,"MEMORY_TYPE":kwargs.get("memory_type","FACT"),"SCOPE":kwargs.get("scope","private"),"TIME_RANGE":kwargs.get("time_range",""),"MAX_RESULTS":kwargs.get("limit",5),"TOKEN_BUDGET":kwargs.get("token_budget",4000),"REASON":kwargs.get("reason","omega adapter"),"MEMORY_OPERATION":operation}
        if operation=="REMEMBER": req.update({"PROVENANCE":kwargs.get("provenance",""),"VALIDATION_STATUS":kwargs.get("validation_state","")})
        operation_upper=str(operation).upper()
        write_operation=operation_upper in {"REMEMBER","FORGET","UPDATE","SYNTHESIZE"}
        safety_action=f"memory.gbrain.{operation_upper.lower()}" if write_operation else "read_memory.gbrain"
        self.runtime.guard_action(ActionRequest(
            action=safety_action,
            requester="omega.memory.gbrain",
            requester_kind=RequesterKind.SYSTEM,
            authority_status=AuthorityStatus.AUTHORIZED,
            delegated_authority=True,
            authority_scope=("REVERSIBLE_WRITE" if write_operation else "READ", safety_action),
            risk_level=RiskLevel.R3 if write_operation else RiskLevel.R1,
            reversibility=Reversibility.UNKNOWN if write_operation else Reversibility.REVERSIBLE,
            external_effect=write_operation,
            untrusted_input=operation_upper == "REMEMBER",
            injection_signal=_instruction_like(str(query)),
        ))
        env=os.environ.copy(); env["GBRAIN_HOME"]=str(self.gbrain_home); env["GBRAIN_BIN"]=str(self.gbrain_bin); env["PATH"]="/opt/data/home/.bun/bin:/opt/data/home/.local/bin:"+env.get("PATH","")
        try:
            proc=subprocess.run([sys.executable,str(self.gateway_path)],input=json.dumps(req)+"\n",text=True,capture_output=True,timeout=90,check=False,env=env,cwd="/opt/data")
            line=(proc.stdout.strip().splitlines() or ["{}"]) [-1]; result=json.loads(line)
            result["adapter_id"]=self.adapter_id; return result
        except Exception as exc:
            return {"STATUS":"DEGRADED","adapter_id":self.adapter_id,"ERROR":{"code":"GBRAIN_ADAPTER_UNAVAILABLE","message":f"{type(exc).__name__}: {exc}"}}
    def remember(self,content: str,*,provenance: str,validation_state: str="CANDIDATE",**kwargs):
        if str(validation_state).upper() not in _ALLOWED_WRITE_STATES: raise ValidationError("GBrain memory write gate accepts only SUPPORTED/VALIDATED")
        return self._request("REMEMBER",content,provenance=provenance,validation_state=validation_state,**kwargs)
    def recall(self,query: str,**kwargs): return _unwrap_gbrain_recall(self._request("RECALL",query,**kwargs))
    def search(self,query: str,**kwargs): return self.recall(query,**kwargs)
    def update(self,memory_id: str,**kwargs): return {"STATUS":"BLOCKED","ERROR":{"code":"EXPLICIT_UPDATE_REQUIRED","message":"Use GBrain verb surface with a validated operation"}}
    def forget(self,memory_id: str,**kwargs): return self._request("FORGET",memory_id,**kwargs)
    def context_pack(self,query: str,**kwargs): return self._request("CONTEXT_PACK",query,**kwargs)
    def execute(self,**kwargs): return self._request(kwargs.pop("operation","RECALL"),kwargs.pop("query",""),**kwargs)
    def status(self): return self.health()
