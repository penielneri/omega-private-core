#!/usr/bin/env python3
from __future__ import annotations
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

root=Path('/opt/data')
base=root/'hermes-gbrain-integration'
paths=[
 base/'gateway.py', base/'request.schema.json', base/'test_gateway.py',
 base/'cron_memory_writer.py', base/'health_monitor.py', base/'dream_runner.py',
 base/'GBRAIN_CONFIG_REPORT.json', base/'GBRAIN_SECURITY_REPORT.json',
 base/'GBRAIN_MEMORY_SCHEMA.md', base/'GBRAIN_CRON_INTEGRATION_MAP.md',
 base/'GBRAIN_ROLLBACK_PLAN.md', base/'GBRAIN_TEST_REPORT.json', base/'GBRAIN_TEST_CLEANUP.json',
 root/'scripts/HERMES_GBRAIN_BOOT', root/'scripts/HERMES_GBRAIN_AUDIT',
 root/'scripts/HERMES_GBRAIN_HEALTH', root/'scripts/HERMES_GBRAIN_MEMORY_TEST',
 root/'scripts/HERMES_GBRAIN_DREAM', root/'scripts/HERMES_GBRAIN_EVOLVE',
 root/'scripts/hermes_gbrain_dream.py', root/'scripts/hermes_gbrain_health.py',
]
missing=[str(p) for p in paths if not p.exists()]
if missing: raise SystemExit('missing: '+', '.join(missing))
entries=[]
for p in paths:
    entries.append({'path':str(p.relative_to(root)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size})
manifest={
 'manifest':'GBRAIN_INTEGRATION_MANIFEST',
 'protocol':'HGCMI-001',
 'generated_at_utc':datetime.now(timezone.utc).isoformat(),
 'scope':'reversible local overlay sources, tests, reports and command wrappers',
 'entries':entries,
 'excluded':['HERMES_OMEGA_GBRAIN_INITIALIZATION_REPORT.json (narrative report; excluded to avoid circular narrative/digest scope)','runtime databases','credentials','env files'],
}
out=base/'GBRAIN_INTEGRATION_MANIFEST.json'
out.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({'output':str(out),'entry_count':len(entries),'manifest_sha256':hashlib.sha256(out.read_bytes()).hexdigest()},ensure_ascii=False))
