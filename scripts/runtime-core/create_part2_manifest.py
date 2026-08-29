#!/usr/bin/env python3
from __future__ import annotations
import hashlib,json
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'artifacts/HERMES_INTEGRATION_MANIFEST_002.json'
paths=[
 'src/omega/persistence.py','src/omega/events.py','src/omega/registry.py','src/omega/health.py','src/omega/orchestrator.py','src/omega/runtime.py','src/omega/state.py','src/omega/sanitize.py',
 'src/omega/adapters/contracts.py','src/omega/adapters/memory.py','src/omega/adapters/model.py','src/omega/adapters/tool.py','src/omega/adapters/observability.py','src/omega/adapters/evaluation.py','src/omega/adapters/optimization.py','src/omega/adapters/workflow.py','src/omega/adapters/notification.py','src/omega/adapters/cron.py','src/omega/adapters/agents.py','src/omega/adapters/container.py','src/omega/adapters/__init__.py',
 'tests/test_runtime_core.py','tests/test_adapters.py','scripts/part2_integration_e2e.py',
 'artifacts/HERMES_ADAPTER_REGISTRY.json','artifacts/HERMES_SERVICE_HEALTH_REPORT.json','artifacts/HERMES_MODEL_ROUTING_BASELINE.json','artifacts/HERMES_MEMORY_INTEGRATION_REPORT.json','artifacts/HERMES_CRON_INTEGRATION_REPORT.json','artifacts/HERMES_TELEGRAM_INTEGRATION_REPORT.json','artifacts/HERMES_OBSERVABILITY_REPORT.json','artifacts/HERMES_EVALUATION_INTEGRATION_REPORT.json','artifacts/HERMES_INTEGRATION_E2E_RESULT.json','artifacts/HOREP_INTEGRATION_LEARNING_EPISODE.json','artifacts/HERMES_INTEGRATION_HANDOFF_002.md',
]
entries=[]; missing=[]
for rel in paths:
 p=ROOT/rel
 if not p.is_file(): missing.append(rel); continue
 b=p.read_bytes(); entries.append({'path':rel,'size':len(b),'sha256':hashlib.sha256(b).hexdigest()})
manifest={'artifact':'HERMES_INTEGRATION_MANIFEST_002','protocol':'HOREP-INTEGRATION-001','created_at_utc':datetime.now(timezone.utc).isoformat(),'scope':'Part 2 adapters, tests, E2E result and handoff; excludes this manifest, ignored databases and external brain files','missing':missing,'entries':entries}
OUT.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'entries':len(entries),'missing':missing,'manifest':str(OUT),'sha256':hashlib.sha256(OUT.read_bytes()).hexdigest()},ensure_ascii=False))
raise SystemExit(0 if not missing else 2)
