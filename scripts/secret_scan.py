from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

TEXT_EXTENSIONS = {'.py', '.md', '.json', '.yaml', '.yml', '.toml', '.txt', '.ini', '.cfg', '.sh', '.lock'}
SKIP_PARTS = {'.git', '.venv', '__pycache__', '.pytest_cache', '.ruff_cache', 'node_modules'}
PRIVATE_VALUE = re.compile(r"^\\s*(?:api[_-]?key|secret|password|token|access[_-]?token|refresh[_-]?token)\\s*[=:]\\s*(?!\\$\\{|<|REDACTED|CHANGE_ME|your-|example)([^#\\s]+)", re.I)
PRIVATE_KEY_MARKER = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
AWS_MARKER = re.compile(r"AKIA[0-9A-Z]{16}")
GITHUB_MARKER = re.compile(r"gh(?:p|o|u|s|r)_[A-Za-z0-9_]{20,}")
OPENAI_MARKER = re.compile(r"sk-[A-Za-z0-9_-]{20,}")
LONG_TOKEN = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9+/=_-]{40,}(?![A-Za-z0-9])")


def iter_text(root: Path):
    for path in sorted(root.rglob('*')):
        if not path.is_file() or path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        if set(path.relative_to(root).parts) & SKIP_PARTS:
            continue
        yield path


def redacted_finding(path: Path, line_no: int, finding: str, status: str) -> dict:
    return {'finding': status, 'kind': finding, 'status': status, 'location': f'{path.as_posix()}:{line_no}'}


def looks_high_entropy(value: str) -> bool:
    if len(value) < 40 or re.fullmatch(r'[0-9a-fA-F]{40,}', value):
        return False
    alphabet = len(set(value))
    counts = {ch: value.count(ch) for ch in set(value)}
    entropy = -sum((n / len(value)) * math.log2(n / len(value)) for n in counts.values())
    return alphabet >= 12 and entropy >= 3.2


def scan_tree(root: Path) -> dict:
    findings = []
    for path in iter_text(root):
        if path.name == 'OMEGA_SOURCE_INVENTORY.json':
            # The inventory contains SHA-256 digests by design; those are not secrets.
            continue
        try:
            lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
        except OSError:
            findings.append(redacted_finding(path.relative_to(root), 0, 'UNREADABLE_FILE', 'CONFIRMED_SECRET'))
            continue
        rel = path.relative_to(root)
        for line_no, line in enumerate(lines, 1):
            if PRIVATE_KEY_MARKER.search(line):
                findings.append(redacted_finding(rel, line_no, 'PRIVATE_KEY', 'CONFIRMED_SECRET'))
            elif AWS_MARKER.search(line):
                findings.append(redacted_finding(rel, line_no, 'AWS_LIKE_SECRET', 'CONFIRMED_SECRET'))
            elif GITHUB_MARKER.search(line):
                findings.append(redacted_finding(rel, line_no, 'GITHUB_LIKE_TOKEN', 'CONFIRMED_SECRET'))
            elif OPENAI_MARKER.search(line):
                findings.append(redacted_finding(rel, line_no, 'OPENAI_LIKE_SECRET', 'CONFIRMED_SECRET'))
            elif PRIVATE_VALUE.search(line):
                findings.append(redacted_finding(rel, line_no, 'CREDENTIAL_ASSIGNMENT', 'LIKELY_SECRET'))
            else:
                candidate = LONG_TOKEN.search(line)
                provenance_line = any(marker in line.lower() for marker in ('sha256', 'digest', 'commit_sha', 'source_id', 'event_id', 'task_id', 'mission_id', 'trace_id', 'request_id', 'operation_id', 'artifact_id', 'run_id', 'uuid', 'hash'))
                if candidate and not provenance_line and looks_high_entropy(candidate.group(0)):
                    findings.append(redacted_finding(rel, line_no, 'HIGH_ENTROPY_CANDIDATE', 'POSSIBLE_SECRET'))
    confirmed = [x for x in findings if x['status'] == 'CONFIRMED_SECRET']
    likely = [x for x in findings if x['status'] == 'LIKELY_SECRET']
    return {'status': 'BLOCKED' if confirmed or likely else 'PASS', 'findings': findings, 'confirmed_count': len(confirmed), 'likely_count': len(likely)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('root', nargs='?', default='.')
    args = parser.parse_args()
    report = scan_tree(Path(args.root).resolve())
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if report['status'] == 'BLOCKED' else 0


if __name__ == '__main__':
    raise SystemExit(main())
