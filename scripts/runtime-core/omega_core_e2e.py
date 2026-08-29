#!/usr/bin/env python3
from __future__ import annotations
import json, shutil, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from omega.runtime import HERMESOmegaRuntime, SimulatedCrash

ART=ROOT/'artifacts'; ART.mkdir(exist_ok=True); db=ART/'e2e_runtime.db'
if db.exists(): db.unlink()
for sidecar in (Path(str(db)+'-wal'),Path(str(db)+'-shm')):
    if sidecar.exists(): sidecar.unlink()

runtime=HERMESOmegaRuntime(db); runtime.boot()
mission=runtime.orchestrator.create_mission('Process deterministic test','verified',['output verified'])
runtime.orchestrator.add_task(mission,'T1','receive input')
runtime.orchestrator.add_task(mission,'T2','transform input',dependencies=['T1'])
runtime.orchestrator.add_task(mission,'T3','verify output',dependencies=['T2'])

def t1(_task,_state): return {'value':2}
def t2(task,_state): return {'value':task['inputs']['value']*3}
def t3(task,_state): return {'verified':task['inputs']['value']==6}
handlers={'T1':t1,'T2':t2,'T3':t3}
crash=None
try:
    runtime.orchestrator.run_mission(mission,handlers,crash_after_task='T1')
except SimulatedCrash as exc:
    crash=str(exc)
checkpoint=runtime.checkpoints.latest()
restarted=HERMESOmegaRuntime(db)
recovery=restarted.recovery.recover()
result=restarted.orchestrator.run_mission(mission,handlers)
health=restarted.health.health()
events=restarted.events.query(run_id=restarted.ids.run_id)
report={
 'status':'PASS' if result['status']=='COMPLETED' and recovery['status']=='RECOVERED' and health['status']=='HEALTHY' else 'FAILED',
 'mission_id':mission,'crash_observed':crash is not None,'crash_message':crash,
 'checkpoint_id':checkpoint['checkpoint_id'] if checkpoint else None,'recovery':recovery,
 'final_mission_status':result['status'],'final_task_statuses':{t['task_id']:t['status'] for t in restarted.orchestrator._tasks(mission)},
 'event_counts':{kind:len(restarted.events.query(event_type=kind)) for kind in ['SYSTEM_BOOT','SYSTEM_READY','MISSION_STARTED','TASK_STARTED','TASK_COMPLETED','CHECKPOINT_CREATED','RECOVERY_STARTED','RECOVERY_COMPLETED','MISSION_COMPLETED']},
 'health':health,'resource_usage':restarted.resources.snapshot(),'event_count_for_restarted_run':len(events),
 'non_claims':['This proves local SQLite persistence/recovery for the deterministic overlay only.','It does not prove Hermes live-loop integration, Telegram delivery, model behavior, or production durability.']
}
(ART/'HERMES_RUNTIME_E2E_RESULT.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
print(json.dumps(report,ensure_ascii=False))
raise SystemExit(0 if report['status']=='PASS' else 2)
