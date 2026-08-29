"""Closed-set SHA-256 manifest utilities."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Mapping


@dataclass(frozen=True)
class ManifestResult:
    missing: tuple[str, ...]
    mismatched: tuple[str, ...]
    unexpected: tuple[str, ...]
    invalid: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not (self.missing or self.mismatched or self.unexpected or self.invalid)


def _valid_relative(path: str) -> bool:
    pure = PurePosixPath(path)
    return bool(path) and not pure.is_absolute() and ".." not in pure.parts


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _files(root: Path, excluded: set[str]) -> tuple[dict[str, Path], list[str]]:
    files: dict[str, Path] = {}
    invalid: list[str] = []
    for item in sorted(root.rglob("*")):
        relative = item.relative_to(root).as_posix()
        if relative in excluded or any(
            relative == prefix or relative.startswith(prefix.rstrip("/") + "/")
            for prefix in excluded
        ):
            continue
        if item.is_symlink():
            invalid.append(relative)
            continue
        if item.is_file():
            files[relative] = item
    return files, invalid


def build_manifest(
    root: str | Path, *, exclude: tuple[str, ...] = ()
) -> dict[str, str]:
    base = Path(root).resolve()
    files, invalid = _files(base, set(exclude))
    if invalid:
        raise ValueError(f"symlinks are not allowed: {invalid}")
    return {relative: _sha(path) for relative, path in files.items()}


def verify_manifest(
    root: str | Path,
    manifest: Mapping[str, str],
    *,
    exclude: tuple[str, ...] = (),
) -> ManifestResult:
    base = Path(root).resolve()
    invalid_entries = sorted(
        path
        for path, digest in manifest.items()
        if not _valid_relative(path)
        or not isinstance(digest, str)
        or len(digest) != 64
        or any(character not in "0123456789abcdef" for character in digest)
    )
    files, symlinks = _files(base, set(exclude))
    declared = {path for path in manifest if path not in invalid_entries}
    actual = set(files)
    missing = sorted(declared - actual)
    unexpected = sorted(actual - declared)
    mismatched = sorted(
        path
        for path in declared & actual
        if _sha(files[path]) != manifest[path]
    )
    return ManifestResult(
        missing=tuple(missing),
        mismatched=tuple(mismatched),
        unexpected=tuple(unexpected),
        invalid=tuple(sorted(set(invalid_entries + symlinks))),
    )
