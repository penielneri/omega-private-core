from __future__ import annotations
from contextlib import closing
from typing import Any
from .errors import PermissionError

class HealthManager:
    def __init__(self, runtime): self.runtime=runtime
    def health(self) -> dict[str, Any]:
        try:
            with closing(self.runtime.db.connect()) as conn: conn.execute("SELECT 1").fetchone()
            regs={name:reg.health() for name,reg in self.runtime.registries.items()}
            return {"status":"HEALTHY","runtime":self.runtime.state.status.value,"database":"HEALTHY","event_bus":"HEALTHY","workspace":"HEALTHY","registries":regs}
        except Exception as exc:
            return {"status":"FAILED","error":f"{type(exc).__name__}: {exc}"}
