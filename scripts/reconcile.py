from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


def local_state(repo: Path) -> dict:
    version = (repo / 'OMEGA_VERSION').read_text(encoding='utf-8').strip() if (repo / 'OMEGA_VERSION').exists() else 'UNKNOWN'
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo, capture_output=True, text=True, check=False).stdout.strip()
    return {'local_version': version, 'latest_commit': commit or 'UNCOMMITTED'}


def remote_state(remote: str) -> dict:
    result = subprocess.run(['gh', 'api', f'repos/{remote}'], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        return {'status': 'REMOTE_UNAVAILABLE', 'error_class': 'AUTH_OR_NETWORK'}
    data = json.loads(result.stdout)
    return {'status': 'OK', 'private': data.get('private'), 'visibility': data.get('visibility'), 'default_branch': data.get('default_branch'), 'pushed_at': data.get('pushed_at')}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', default='.')
    parser.add_argument('--remote', required=True)
    args = parser.parse_args()
    report = {**local_state(Path(args.repo).resolve()), **remote_state(args.remote)}
    report['reconciliation'] = 'SYNCED' if report.get('status') == 'OK' and report.get('private') is True else 'UNKNOWN'
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report['reconciliation'] == 'SYNCED' else 1


if __name__ == '__main__':
    raise SystemExit(main())
