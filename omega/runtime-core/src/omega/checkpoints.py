from __future__ import annotations
from datetime import datetime, timezone
from typing import Any
from .ids import new_id
from .persistence import SQLiteStore
from .sanitize import sanitize_json

class CheckpointManager:
    def __init__(self, store: SQLiteStore): self.store=store
    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        checkpoint={"checkpoint_id":new_id("checkpoint"),"created_at":datetime.now(timezone.utc).isoformat(),"payload":sanitize_json(payload)}
        self.store.save_checkpoint(checkpoint["checkpoint_id"],checkpoint["created_at"],checkpoint["payload"])
        return checkpoint
    def latest(self): return self.store.latest_checkpoint()
