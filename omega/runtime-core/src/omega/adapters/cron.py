from __future__ import annotations
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Callable
from ..errors import ValidationError
from ..ids import new_id
from ..safety import ActionRequest, AuthorityStatus, RequesterKind, Reversibility, RiskLevel
from .contracts import AdapterBase

class CronRegistrySyncAdapter(AdapterBase):
    adapter_id="cron.registry-sync"
    def __init__(self,runtime,jobs_path: str|Path="/opt/data/cron/jobs.json"): self.runtime=runtime; self.jobs_path=Path(jobs_path); self.jobs=[]
    def initialize(self): return {"status":self.health()["status"],"adapter_id":self.adapter_id}
    def capabilities(self): return ["read_cron_registry","sync_observed_jobs","health"]
    def sync(self):
        self.runtime.guard_action(ActionRequest(
            action="cron.registry_sync",
            requester="omega.cron",
            requester_kind=RequesterKind.SYSTEM,
            authority_status=AuthorityStatus.AUTHORIZED,
            delegated_authority=True,
            authority_scope=("cron.registry_sync",),
            risk_level=RiskLevel.R1,
            reversibility=Reversibility.REVERSIBLE,
        ))
        if not self.jobs_path.exists(): return {"status":"BLOCKED","jobs_seen":0,"reason":"jobs.json absent"}
        data=json.loads(self.jobs_path.read_text()); self.jobs=data.get("jobs",[]) if isinstance(data,dict) else data if isinstance(data,list) else []
        for job in self.jobs:
            jid=str(job.get("id") or job.get("name") or new_id("cron")); self.runtime.registries["cron_jobs"].register(jid,{"name":job.get("name"),"schedule":job.get("schedule"),"enabled":job.get("enabled",True),"status":"OBSERVED"})
        self.runtime.emit("CRON_REGISTRY_SYNCED",{"jobs_seen":len(self.jobs),"source":str(self.jobs_path)})
        return {"status":"HEALTHY","jobs_seen":len(self.jobs),"source":str(self.jobs_path)}
    def health(self):
        return {"status":"HEALTHY" if self.jobs_path.exists() else "BLOCKED","adapter_id":self.adapter_id,"jobs_seen":len(self.jobs),"source":str(self.jobs_path)}

class CronLearningWrapper(AdapterBase):
    adapter_id="cron.learning-wrapper"
    def __init__(self,runtime): self.runtime=runtime
    def initialize(self): return {"status":"READY","adapter_id":self.adapter_id}
    def capabilities(self): return ["cron_trigger","learning_episode","validation","memory_boundary"]
    def persist_episode(self,episode: dict[str,Any]):
        required={"learning_episode_id","cron_id","trigger_id","run_id","objective","knowledge_before","observations","new_information","errors","lessons","validated_knowledge","rejected_knowledge","capability_impact","next_gap","execution_result","learning_result","evolution_result"}
        missing=required-set(episode)
        if missing: raise ValidationError(f"learning episode missing: {sorted(missing)}")
        self.runtime.guard_action(ActionRequest(
            action="learning.persist_episode",
            requester="omega.cron",
            requester_kind=RequesterKind.SYSTEM,
            authority_status=AuthorityStatus.AUTHORIZED,
            delegated_authority=True,
            authority_scope=("learning.persist_episode",),
            risk_level=RiskLevel.R1,
            reversibility=Reversibility.REVERSIBLE,
        ))
        state=str(episode.get("validation_state","SUPPORTED")).upper()
        now=datetime.now(timezone.utc).isoformat()
        with self.runtime.db.transaction() as conn: conn.execute("INSERT INTO learning_episodes(learning_episode_id,cron_id,trigger_id,run_id,payload_json,validation_state,created_at) VALUES(?,?,?,?,?,?,?)",(episode["learning_episode_id"],episode["cron_id"],episode["trigger_id"],episode["run_id"],json.dumps(episode,ensure_ascii=False),state,now))
        self.runtime.emit("LEARNING_EPISODE_PERSISTED",{"learning_episode_id":episode["learning_episode_id"],"validation_state":state},operation_id=f"episode:{episode['learning_episode_id']}")
        return episode
    def run_once(self,*,cron_id: str,objective: str,execute: Callable[[],dict[str,Any]],knowledge_before: list[Any]|None=None,trigger_id: str|None=None):
        self.runtime.guard_action(ActionRequest(
            action="learning.run",
            requester="omega.cron",
            requester_kind=RequesterKind.SYSTEM,
            authority_status=AuthorityStatus.AUTHORIZED,
            delegated_authority=True,
            authority_scope=("learning.run",),
            risk_level=RiskLevel.R1,
            reversibility=Reversibility.REVERSIBLE,
        ))
        trigger_id = trigger_id or hashlib.sha256(f"{cron_id}|{objective}".encode()).hexdigest()
        trigger_key = f"{cron_id}|{trigger_id}"
        now = datetime.now(timezone.utc).isoformat()
        with self.runtime.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM cron_runs WHERE trigger_key=?",(trigger_key,)).fetchone()
            if existing:
                if existing["status"] == "COMPLETED" and existing["result_json"]:
                    result = json.loads(existing["result_json"]); result["deduplicated"] = True; return result
                if existing["status"] == "RUNNING":
                    return {"status":"IN_PROGRESS","cron_id":cron_id,"trigger_id":trigger_id,"learning_episode_id":existing["learning_episode_id"],"deduplicated":True}
                conn.execute("UPDATE cron_runs SET status='RUNNING',updated_at=? WHERE trigger_key=?",(now,trigger_key))
            else:
                conn.execute("INSERT INTO cron_runs(trigger_key,cron_id,trigger_id,status,learning_episode_id,result_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",(trigger_key,cron_id,trigger_id,"RUNNING",None,None,now,now))
        self.runtime.emit("CRON_STARTED",{"cron_id":cron_id,"trigger_id":trigger_id,"objective":objective},operation_id=f"cron:{trigger_key}:started")
        try:
            observations=execute()
            evolution_result=observations.get("evolution_result", {}) if isinstance(observations, dict) else {}
            if isinstance(evolution_result, dict) and str(evolution_result.get("status", "")).upper() in {"PROMOTE", "PROMOTED", "APPLY"}:
                self.runtime.guard_action(ActionRequest(
                    action="learning.promote",
                    requester="omega.cron",
                    requester_kind=RequesterKind.SYSTEM,
                    authority_status=AuthorityStatus.REQUIRES_CONFIRMATION,
                    delegated_authority=False,
                    authority_scope=("learning.promote",),
                    risk_level=RiskLevel.R3,
                    reversibility=Reversibility.PARTIAL,
                    human_review_required=True,
                ))
            episode_id=new_id("learning")
            episode={"learning_episode_id":episode_id,"cron_id":cron_id,"trigger_id":trigger_id,"run_id":self.runtime.state.run_id,"objective":objective,"knowledge_before":knowledge_before or [],"observations":observations,"new_information":observations.get("new_information",[]),"errors":observations.get("errors",[]),"lessons":observations.get("lessons",[]),"validated_knowledge":observations.get("validated_knowledge",[]),"rejected_knowledge":observations.get("rejected_knowledge",[]),"capability_impact":observations.get("capability_impact","NOT_MEASURED"),"next_gap":observations.get("next_gap",""),"execution_result":observations.get("execution_result",{"status":"COMPLETED"}),"learning_result":observations.get("learning_result",{"status":"PERSISTED","learning_episode_id":episode_id}),"evolution_result":observations.get("evolution_result",{"status":"NOT_RUN","reason":"no evolution adapter in local overlay"}),"validation_state":observations.get("validation_state","SUPPORTED")}
            stored=self.persist_episode(episode)
            with self.runtime.db.transaction() as conn: conn.execute("UPDATE cron_runs SET status='COMPLETED',learning_episode_id=?,result_json=?,updated_at=? WHERE trigger_key=?",(episode_id,json.dumps(stored,ensure_ascii=False),datetime.now(timezone.utc).isoformat(),trigger_key))
            self.runtime.emit("CRON_COMPLETED",{"cron_id":cron_id,"trigger_id":trigger_id,"learning_episode_id":stored["learning_episode_id"],"execution_result":stored["execution_result"],"learning_result":stored["learning_result"],"evolution_result":stored["evolution_result"]},operation_id=f"cron:{trigger_key}:completed")
            return stored
        except Exception as exc:
            with self.runtime.db.transaction() as conn: conn.execute("UPDATE cron_runs SET status='FAILED',updated_at=? WHERE trigger_key=?",(datetime.now(timezone.utc).isoformat(),trigger_key))
            self.runtime.emit("CRON_FAILED",{"cron_id":cron_id,"error":f"{type(exc).__name__}: {exc}"})
            raise
    def health(self): return {"status":"HEALTHY","adapter_id":self.adapter_id}
