from __future__ import annotations

import argparse
import json
from pathlib import Path

MARKER_PARTS = ('raw_' + 'conversation', 'personal_' + 'memory', 'real-' + 'operational-' + 'memory', 'user_' + 'memory')
SKIP_PARTS = {'.git', '.venv', '__pycache__', '.pytest_cache', '.ruff_cache', 'artifacts', 'logs', 'runtime', 'cache', 'sessions', 'private', 'memory-data'}


def scan_tree(root: Path) -> dict:
    findings = []
    for path in sorted(root.rglob('*')):
        if not path.is_file() or set(path.relative_to(root).parts) & SKIP_PARTS:
            continue
        rel = path.relative_to(root).as_posix()
        if path.name == 'OMEGA_SOURCE_INVENTORY.json':
            continue
        if any(marker in rel.lower() for marker in MARKER_PARTS):
            findings.append({'finding': 'PRIVATE_MEMORY_PATH', 'status': 'CONFIRMED_PRIVATE_MEMORY', 'location': rel})
            continue
        if path.suffix.lower() not in {'.py', '.md', '.json', '.yaml', '.yml', '.toml', '.txt', '.ini', '.cfg', '.sh', '.lock', '.sha256'}:
            continue
        text = path.read_text(encoding='utf-8', errors='replace')
        for marker in MARKER_PARTS:
            if marker in text.lower() and path.name != 'private_memory_scan.py':
                findings.append({'finding': 'PRIVATE_MEMORY_MARKER', 'status': 'CONFIRMED_PRIVATE_MEMORY', 'location': rel})
                break
    return {'status': 'BLOCKED' if findings else 'PASS', 'findings': findings, 'finding_count': len(findings)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('root', nargs='?', default='.')
    args = parser.parse_args()
    report = scan_tree(Path(args.root).resolve())
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if report['status'] == 'BLOCKED' else 0


if __name__ == '__main__':
    raise SystemExit(main())
