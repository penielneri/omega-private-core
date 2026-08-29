from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

SEMVER = re.compile(r'^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$')


def read_version(repo: Path) -> str:
    value = (repo / 'OMEGA_VERSION').read_text(encoding='utf-8').strip()
    if not SEMVER.fullmatch(value):
        raise ValueError('invalid semantic version')
    return value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('repo', nargs='?', default='.')
    args = parser.parse_args()
    version = read_version(Path(args.repo).resolve())
    print(json.dumps({'status': 'VALID', 'omega_version': version}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
