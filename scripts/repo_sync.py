from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from repo_policy import publication_allowed

REMOTE = 'penielneri/omega-private-core'


def command(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, text=True, capture_output=True, check=False)


def remote_is_private(remote: str) -> tuple[bool, dict]:
    result = subprocess.run(['gh', 'api', f'repos/{remote}'], text=True, capture_output=True, check=False)
    if result.returncode != 0:
        return False, {'status': 'BLOCKED_GITHUB_AUTH', 'error_class': 'AUTH_OR_NETWORK'}
    data = json.loads(result.stdout)
    return data.get('private') is True and data.get('visibility') == 'private', {'private': data.get('private'), 'visibility': data.get('visibility'), 'default_branch': data.get('default_branch')}


def main() -> int:
    parser = argparse.ArgumentParser(description='Guarded private sync; no push without --execute.')
    parser.add_argument('--repo', default='.')
    parser.add_argument('--remote', default=REMOTE)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--evolution-id', default='UNSPECIFIED')
    args = parser.parse_args()
    repo = Path(args.repo).resolve()
    state = json.loads((repo / 'OMEGA_GITHUB_SYNC_STATE.json').read_text(encoding='utf-8'))
    allowed = publication_allowed(state)
    private, remote = remote_is_private(args.remote)
    scans = {}
    for name in ('secret_scan.py', 'pii_scan.py', 'private_memory_scan.py'):
        result = command([sys.executable, str(repo / 'scripts' / name), str(repo)], repo)
        scans[name] = {'status': 'PASS' if result.returncode == 0 else 'BLOCKED'}
    diff_check = command(['git', 'diff', '--check'], repo)
    clean_lock = allowed and private and all(x['status'] == 'PASS' for x in scans.values()) and diff_check.returncode == 0
    report = {'status': 'READY_FOR_SYNC' if clean_lock else 'BLOCKED', 'remote': args.remote, 'remote_check': remote, 'publication_lock': state.get('publication_lock'), 'scans': scans, 'diff_check': diff_check.returncode == 0, 'execute_requested': args.execute, 'evolution_id': args.evolution_id}
    if clean_lock and args.execute:
        add = command(['git', 'add', '-A'], repo)
        if add.returncode != 0:
            report.update(status='SYNC_FAILED', error_class='GIT_ADD')
        else:
            commit = command(['git', 'commit', '-m', f'omega: sync sanitized evolution {args.evolution_id}'], repo)
            if commit.returncode != 0:
                report.update(status='SYNC_FAILED', error_class='GIT_COMMIT', stderr=commit.stderr[-500:])
            else:
                push = command(['git', 'push', 'origin', 'main'], repo)
                report['status'] = 'PUSHED' if push.returncode == 0 else 'SYNC_FAILED'
                if push.returncode != 0:
                    report.update(error_class='GIT_PUSH', stderr=push.stderr[-500:])
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report['status'] in {'READY_FOR_SYNC', 'PUSHED'} else 1


if __name__ == '__main__':
    raise SystemExit(main())
