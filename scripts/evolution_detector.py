from __future__ import annotations

import argparse
import json
from pathlib import Path

EXCLUDED_PARTS = {'.git', '.venv', '__pycache__', '.pytest_cache', '.ruff_cache', 'artifacts', 'logs', 'runtime', 'cache', 'sessions', 'private', 'memory-data', 'uploads', 'tmp', 'temp'}
RELEVANT_TOP_LEVEL = {'src', 'omega', 'agents', 'profiles', 'prompts', 'schemas', 'config', 'integrations', 'workflows', 'cron', 'evals', 'tests', 'scripts', 'docs', 'examples', 'experiments'}


def classify_path(path: str) -> str:
    parts = set(Path(path).parts)
    if parts & EXCLUDED_PARTS or Path(path).suffix.lower() in {'.sqlite', '.sqlite3', '.db', '.log'}:
        return 'EXCLUDE_RUNTIME_DATA'
    if Path(path).parts and Path(path).parts[0] in RELEVANT_TOP_LEVEL:
        return 'REPOSITORY_RELEVANT'
    return 'REVIEW_REQUIRED'


def detect(repo: Path) -> dict:
    changes = []
    import subprocess
    result = subprocess.run(['git', 'status', '--porcelain'], cwd=repo, capture_output=True, text=True, check=False)
    for line in result.stdout.splitlines():
        if len(line) >= 4:
            changes.append({'path': line[3:], 'classification': classify_path(line[3:])})
    relevant = [x for x in changes if x['classification'] == 'REPOSITORY_RELEVANT']
    return {'status': 'DETECTED' if relevant else 'NO_REPOSITORY_RELEVANT_CHANGE', 'changes': changes, 'relevant_count': len(relevant)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('repo', nargs='?', default='.')
    args = parser.parse_args()
    print(json.dumps(detect(Path(args.repo).resolve()), indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
