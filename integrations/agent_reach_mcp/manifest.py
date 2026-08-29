#!/usr/bin/env python3
"""Closed-set release manifest for the Omega Agent Reach MCP server."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parent
MANIFEST_NAME = "RELEASE-MANIFEST.json"
RELEASE_FILES = (
    "README.md",
    "active_exa_smoke.py",
    "active_status_smoke.py",
    "external_smoke.py",
    "manifest.py",
    "omega_federation_catalog.json",
    "protocol_smoke.py",
    "semantic_eval.py",
    "semantic_holdout.py",
    "semantic_holdout_inputs_v1.json",
    "server.py",
    "tests/test_manifest.py",
    "tests/test_semantic_holdout.py",
    "tests/test_server.py",
    "youtube_smoke.py",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_relative(path: str) -> bool:
    candidate = PurePosixPath(path)
    return bool(path) and "\\" not in path and not candidate.is_absolute() and "." not in candidate.parts and ".." not in candidate.parts


def _actual_files() -> tuple[set[str], list[str]]:
    files: set[str] = set()
    invalid: list[str] = []
    for path in sorted(ROOT.rglob("*")):
        relative = path.relative_to(ROOT).as_posix()
        if relative == MANIFEST_NAME:
            continue
        if "__pycache__" in path.relative_to(ROOT).parts and path.is_file() and not path.is_symlink() and path.suffix in {".pyc", ".pyo"}:
            continue
        if path.is_symlink():
            invalid.append(relative)
        elif path.is_file():
            files.add(relative)
    return files, invalid


def build_manifest() -> dict[str, Any]:
    entries = []
    for relative in sorted(RELEASE_FILES):
        path = ROOT / relative
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"missing or symlinked release file: {relative}")
        entries.append({"path": relative, "bytes": path.stat().st_size, "sha256": _sha256(path)})
    return {
        "schema_version": 1,
        "manifest_filename": MANIFEST_NAME,
        "source": {
            "name": "Agent Reach",
            "url": "https://github.com/Panniantong/agent-reach",
            "version": "1.5.0",
            "commit": "06c202b03400a7d31886bf4399213706da1a0324",
        },
        "entries": entries,
    }


def verify_manifest(value: Any) -> dict[str, Any]:
    invalid: list[str] = []
    declared: dict[str, dict[str, Any]] = {}
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        return {"ok": False, "missing": [], "mismatched": [], "unexpected": [], "invalid": ["schema"]}
    if value.get("manifest_filename") != MANIFEST_NAME:
        invalid.append("manifest_filename")
    entries = value.get("entries")
    if not isinstance(entries, list):
        return {"ok": False, "missing": [], "mismatched": [], "unexpected": [], "invalid": invalid + ["entries"]}
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict) or set(entry) != {"path", "bytes", "sha256"}:
            invalid.append(f"entry:{index}")
            continue
        relative = entry.get("path")
        size = entry.get("bytes")
        digest = entry.get("sha256")
        if not isinstance(relative, str) or not _safe_relative(relative) or relative == MANIFEST_NAME:
            invalid.append(f"path:{index}")
            continue
        if relative in declared:
            invalid.append(f"duplicate:{relative}")
            continue
        if type(size) is not int or size < 0:
            invalid.append(f"bytes:{relative}")
            continue
        if not isinstance(digest, str) or len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            invalid.append(f"sha256:{relative}")
            continue
        declared[relative] = entry

    actual, symlinks = _actual_files()
    invalid.extend(f"symlink:{path}" for path in symlinks)
    missing = sorted(set(declared) - actual)
    unexpected = sorted(actual - set(declared))
    mismatched = sorted(
        relative
        for relative in set(declared) & actual
        if declared[relative]["bytes"] != (ROOT / relative).stat().st_size
        or declared[relative]["sha256"] != _sha256(ROOT / relative)
    )
    return {"ok": not (missing or mismatched or unexpected or invalid), "missing": missing, "mismatched": mismatched, "unexpected": unexpected, "invalid": sorted(invalid)}


def main() -> int:
    output = ROOT / MANIFEST_NAME
    output.write_text(json.dumps(build_manifest(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    result = verify_manifest(json.loads(output.read_text(encoding="utf-8")))
    if not result["ok"]:
        raise SystemExit(json.dumps(result, ensure_ascii=False))
    print(json.dumps({"status": "PASS", "manifest": str(output), "entries": len(RELEASE_FILES)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
