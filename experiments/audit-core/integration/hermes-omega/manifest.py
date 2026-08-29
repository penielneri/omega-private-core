"""Closed-set release manifest for the HERMES OMEGA plugin."""
from __future__ import annotations

import hashlib
from pathlib import Path, PurePosixPath
from typing import Any, Iterable


MANIFEST_NAME = "RELEASE-MANIFEST.json"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _safe_path(value: str) -> bool:
    if not value or "\\" in value:
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and "." not in path.parts and ".." not in path.parts


def _ignored(path: Path, root: Path) -> bool:
    relative = path.relative_to(root)
    if relative.as_posix() == MANIFEST_NAME:
        return True
    return (
        "__pycache__" in relative.parts
        and path.is_file()
        and not path.is_symlink()
        and path.suffix in {".pyc", ".pyo"}
    )


def _actual(root: Path) -> tuple[dict[str, Path], list[str]]:
    files: dict[str, Path] = {}
    invalid: list[str] = []
    for path in sorted(root.rglob("*")):
        if _ignored(path, root):
            continue
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            invalid.append(relative)
        elif path.is_file():
            files[relative] = path
    return files, invalid


def build_manifest(root: str | Path) -> dict[str, Any]:
    base = Path(root).resolve()
    files, invalid = _actual(base)
    if invalid:
        raise ValueError(f"symlinks are not allowed: {invalid}")
    return {
        "schema_version": 1,
        "manifest_filename": MANIFEST_NAME,
        "entries": [
            {"path": relative, "bytes": path.stat().st_size, "sha256": _sha(path)}
            for relative, path in files.items()
        ],
    }


def verify_manifest(root: str | Path, value: Any) -> dict[str, Any]:
    base = Path(root).resolve()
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
        if not isinstance(relative, str) or not _safe_path(relative) or relative == MANIFEST_NAME:
            invalid.append(f"path:{index}")
            continue
        if relative in declared:
            invalid.append(f"duplicate:{relative}")
            continue
        if type(size) is not int or size < 0:
            invalid.append(f"bytes:{relative}")
            continue
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(char not in "0123456789abcdef" for char in digest)
        ):
            invalid.append(f"sha256:{relative}")
            continue
        declared[relative] = entry
    actual, symlinks = _actual(base)
    invalid.extend(f"symlink:{path}" for path in symlinks)
    missing = sorted(set(declared) - set(actual))
    unexpected = sorted(set(actual) - set(declared))
    mismatched = sorted(
        relative
        for relative in set(declared) & set(actual)
        if declared[relative]["bytes"] != actual[relative].stat().st_size
        or declared[relative]["sha256"] != _sha(actual[relative])
    )
    return {
        "ok": not (missing or mismatched or unexpected or invalid),
        "missing": missing,
        "mismatched": mismatched,
        "unexpected": unexpected,
        "invalid": sorted(invalid),
    }
