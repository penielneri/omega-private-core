"""Command interface for the finite local engineering cycle."""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from .engine import engineering_boot


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hermes-omega-audit")
    parser.add_argument(
        "command",
        choices=("HERMES_OMEGA_ENGINEERING_BOOT", "HERMES_OMEGA_AUDIT_LOOP"),
    )
    parser.add_argument(
        "--project-root", default=str(Path(__file__).resolve().parents[2])
    )
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--run-id")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    run_id = args.run_id or datetime.now(timezone.utc).strftime(
        "HOREE-002-%Y%m%dT%H%M%SZ"
    )
    result = engineering_boot(
        project_root=args.project_root,
        output_root=args.output_root,
        run_id=run_id,
    )
    print(json.dumps(asdict(result), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
