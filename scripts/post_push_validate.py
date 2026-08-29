from __future__ import annotations

import argparse
import os
import json
import subprocess
import tempfile
from pathlib import Path


def run(args: list[str], cwd: Path) -> dict:
    env = os.environ.copy()
    if args[:2] == ['uv', 'run']:
        env['PYTHONPATH'] = 'experiments/audit-core/src'
    result = subprocess.run(args, cwd=cwd, text=True, capture_output=True, env=env, check=False)
    return {'command': ' '.join(args[:3]), 'returncode': result.returncode, 'status': 'PASS' if result.returncode == 0 else 'FAIL'}


def main() -> int:
    parser = argparse.ArgumentParser(description='Validate a private remote from a clean clone.')
    parser.add_argument('--remote', required=True)
    parser.add_argument('--ref', default='main')
    args = parser.parse_args()
    checks = []
    with tempfile.TemporaryDirectory(prefix='omega-clean-clone-') as tmp:
        clone = Path(tmp) / 'repo'
        checks.append(run(['git', 'clone', '--branch', args.ref, f'https://github.com/{args.remote}.git', str(clone)], Path(tmp)))
        if checks[-1]['returncode'] == 0:
            checks.append(run(['uv', 'run', '--with', 'pytest', 'pytest', '-q'], clone))
            checks.append(run(['uv', 'run', '--with', 'pytest', 'pytest', 'agents/hermes_omega_plugin/tests', '-q'], clone))
            checks.append(run(['uv', 'run', '--with', 'pytest', 'pytest', 'experiments/audit-core/tests', '-q'], clone))
            checks.append(run(['python3', 'scripts/secret_scan.py', '.'], clone))
            checks.append(run(['python3', 'scripts/pii_scan.py', '.'], clone))
            checks.append(run(['python3', 'scripts/private_memory_scan.py', '.'], clone))
    report = {'remote': args.remote, 'ref': args.ref, 'status': 'PASS' if all(x['status'] == 'PASS' for x in checks) else 'PARTIAL', 'checks': checks}
    print(json.dumps(report, indent=2))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
