"""Atomic, path-confined JSON workspace store."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


class WorkspaceStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, relative: str) -> Path:
        candidate = (self.root / relative).resolve()
        if candidate == self.root or self.root not in candidate.parents:
            raise ValueError("workspace path escape rejected")
        cursor = candidate.parent
        while cursor != self.root:
            if cursor.is_symlink():
                raise ValueError("workspace symlink path rejected")
            cursor = cursor.parent
        return candidate

    def write_json(self, relative: str, value: Any) -> Path:
        target = self._resolve(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        descriptor, temporary = tempfile.mkstemp(
            prefix=f".{target.name}.", dir=target.parent
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        return target

    def read_json(self, relative: str) -> Any:
        target = self._resolve(relative)
        if target.is_symlink() or not target.is_file():
            raise FileNotFoundError(target)
        return json.loads(target.read_text(encoding="utf-8"))
