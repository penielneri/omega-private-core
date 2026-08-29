from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

TEXT_EXTENSIONS = {'.py', '.md', '.json', '.yaml', '.yml', '.toml', '.txt', '.ini', '.cfg', '.sh', '.lock'}
SKIP_PARTS = {'.git', '.venv', '__pycache__', '.pytest_cache', '.ruff_cache', 'node_modules'}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<![0-9])(?:\+[0-9][0-9 .()/-]{7,}[0-9]|\([0-9]{2,3}\)[ .-]?[0-9]{4,5}[ .-]?[0-9]{4})(?![0-9])")
CPF = re.compile(r"(?<![0-9])[0-9]{3}[.-][0-9]{3}[.-][0-9]{3}-[0-9]{2}(?![0-9])")


def iter_text(root: Path):
    for path in sorted(root.rglob('*')):
        if path.is_file() and path.suffix.lower() in TEXT_EXTENSIONS and not (set(path.relative_to(root).parts) & SKIP_PARTS):
            yield path


def scan_tree(root: Path) -> dict:
    findings = []
    for path in iter_text(root):
        if path.name == 'OMEGA_SOURCE_INVENTORY.json':
            continue
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
        rel = path.relative_to(root)
        for line_no, line in enumerate(lines, 1):
            for label, pattern in (("PERSONAL_EMAIL", EMAIL), ("PHONE_NUMBER", PHONE), ("CPF_LIKE_IDENTIFIER", CPF)):
                if pattern.search(line) and not (label == 'PERSONAL_EMAIL' and any(domain in line.lower() for domain in ('@example.com', '@example.org', '@localhost'))):
                    # Do not include the matched value in reports.
                    findings.append({'finding': label, 'status': 'CONFIRMED_PII', 'location': f'{rel.as_posix()}:{line_no}'})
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
