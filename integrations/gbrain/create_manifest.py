#!/usr/bin/env python3
from __future__ import annotations
import hashlib
import json
from pathlib import Path

root = Path('${GBRAIN_INTEGRATION_ROOT}')
files = [root/'gateway.py', root/'request.schema.json', root/'README.md', root/'test_gateway.py']
manifest = {'scope': [str(p.relative_to(root)) for p in files], 'sha256': {}}
for p in files:
    manifest['sha256'][str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
(root/'INTEGRATION_MANIFEST.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps(manifest, indent=2))
