from __future__ import annotations
from typing import Any

class RecoveryManager:
    def __init__(self, runtime): self.runtime=runtime
    def recover(self) -> dict[str, Any]:
        checkpoint=self.runtime.checkpoints.latest()
        if checkpoint is None: return {"status":"BLOCKED","reason":"no checkpoint"}
        try:
            self.runtime.transition(self.runtime.status_enum.RECOVERING)
        except Exception:
            self.runtime._set_state_status(self.runtime.status_enum.RECOVERING)
        self.runtime.emit("RECOVERY_STARTED", {"checkpoint_id":checkpoint["checkpoint_id"]})
        payload=checkpoint.get("payload",checkpoint)
        state=payload.get("runtime_state")
        if state: self.runtime._restore_state(state)
        self.runtime.state.last_checkpoint=checkpoint["checkpoint_id"]
        self.runtime._persist_state()
        self.runtime._set_state_status(self.runtime.status_enum.READY)
        self.runtime.emit("RECOVERY_COMPLETED", {"checkpoint_id":checkpoint["checkpoint_id"]})
        return {"status":"RECOVERED","checkpoint_id":checkpoint["checkpoint_id"]}
