from __future__ import annotations

import argparse
import json
from pathlib import Path

from pii_scan import scan_tree as pii_scan
from private_memory_scan import scan_tree as memory_scan
from secret_scan import scan_tree as secret_scan


def main() -> int:
    parser = argparse.ArgumentParser(description='Run the complete sanitized-mirror gate.')
    parser.add_argument('root', nargs='?', default='.')
    args = parser.parse_args()
    root = Path(args.root).resolve()
    report = {'secret_scan': secret_scan(root), 'pii_scan': pii_scan(root), 'private_memory_scan': memory_scan(root)}
    report['status'] = 'PASS' if all(item['status'] == 'PASS' for item in report.values()) else 'BLOCKED'
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
