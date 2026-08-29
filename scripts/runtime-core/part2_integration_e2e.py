#!/usr/bin/env python3
from __future__ import annotations
import json,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from omega.runtime import HERMESOmegaRuntime
from omega.adapters import OmegaAdapterContainer
from omega.errors import ValidationError

DB=ROOT/'artifacts/part2_e2e.db'; DB.unlink(missing_ok=True)
for suffix in ('-wal','-shm'): Path(str(DB)+suffix).unlink(missing_ok=True)
runtime=HERMESOmegaRuntime(DB); runtime.boot(); c=OmegaAdapterContainer(runtime); init=c.initialize_local()
c.model_hermes.initialize(); c.memory_gbrain.initialize(); c.evaluation_gbrain.initialize(); c.cron_sync.initialize(); c.telegram.initialize()
cron_sync=c.cron_sync.sync()
memory_record=c.memory_local.remember('Part 2 adapter integration context',provenance='HOREP-INTEGRATION-001 local E2E',validation_state='SUPPORTED')
agent_result=c.agent.run(agent_id='agent.omega.integration',mission_id='mission.integration',task_id='task.integration',objective='Use verified memory and return a deterministic tool result',memory_query='adapter integration context',tool_input={'text':'verified-tool-output'},tool_scope=['echo'],resource_budget={'max_model_calls':1,'token_budget':4000})
cron_episode=c.cron_learning.run_once(cron_id='HOREP_INTEGRATION_CRON_PILOT',objective='Persist one validated local learning episode',knowledge_before=[memory_record['memory_id']],execute=lambda:{'new_information':['local adapter path executed'],'lessons':['keep external adapters fail-closed'],'validated_knowledge':['local adapter composition passed'],'rejected_knowledge':['production capability not established'],'capability_impact':'NOT_MEASURED','next_gap':'real provider and Telegram boundary','validation_state':'SUPPORTED'})
notification=c.notifications.queue(run_id=runtime.state.run_id,event_type='CRON_COMPLETED',channel='telegram',content='Local outbox test; external delivery not requested')
gbrain_probe=c.memory_gbrain.execute(operation='RECALL',query='adapter integration context',agent_id='agent.omega.integration',mission_id='mission.integration',limit=3,reason='health/read probe')
evaluation=c.evaluation_gbrain.execute(kind='unit',timeout=180)
external_model=c.model_hermes.complete('external probe')
try:
    c.memory_local.remember('candidate must reject',provenance='test',validation_state='CANDIDATE'); candidate_rejected=False
except ValidationError: candidate_rejected=True
telegram_health=c.telegram.health(); health=c.health(); events=runtime.events.query()
summary={
 'status':'PASS_LOCAL_PARTIAL' if agent_result['status']=='SUCCESS' and cron_episode['validation_state']=='SUPPORTED' and evaluation.get('status')=='PASS' and candidate_rejected else 'FAILED',
 'core_runtime':runtime.health.health(),'adapter_initialization':init,'cron_sync':cron_sync,'memory_record':memory_record,'agent_result':agent_result,
 'learning_episode':{'id':cron_episode['learning_episode_id'],'validation_state':cron_episode['validation_state']},'notification_outbox':notification,
 'gbrain_health':c.memory_gbrain.health(),'gbrain_read_probe':gbrain_probe,'gbrain_note':'No GBrain production promotion; probe result is preserved exactly.',
 'model_configured_health':c.model_hermes.health(),'external_model_probe':external_model,'evaluation':evaluation,
 'telegram_health':telegram_health,'failure_tests':{'candidate_memory_rejected':candidate_rejected,'external_model_blocked':external_model.get('status')=='BLOCKED_EXTERNAL','telegram_blocked':telegram_health.get('status')=='BLOCKED_EXTERNAL'},
 'trace_id':agent_result.get('trace_id'),'event_types':sorted({e['event_type'] for e in events}),'event_count':len(events),'adapter_health':health,
 'non_claims':['Deterministic model is a test adapter, not evidence of provider/model quality.','Local outbox QUEUED is not Telegram DELIVERED.','GBrain health/probe limitations remain explicit; no semantic memory gain is claimed.','Phoenix/Promptfoo/Inspect/DSPy/LiteLLM/Temporal are not installed.']
}
( ROOT/'artifacts/HERMES_INTEGRATION_E2E_RESULT.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'status':summary['status'],'cron_jobs_seen':cron_sync['jobs_seen'],'agent_status':agent_result['status'],'evaluation_status':evaluation.get('status'),'gbrain_probe_status':gbrain_probe.get('STATUS'),'telegram_status':telegram_health['status'],'trace_id':summary['trace_id']},ensure_ascii=False))
raise SystemExit(0 if summary['status']=='PASS_LOCAL_PARTIAL' else 2)
