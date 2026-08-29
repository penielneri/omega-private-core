from __future__ import annotations
from dataclasses import dataclass
from uuid import uuid4


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"

@dataclass(frozen=True)
class RuntimeIDs:
    run_id: str
    trace_id: str
    mission_id: str
    task_id: str
    event_id: str
    experiment_id: str
    change_id: str
    prompt_id: str
    agent_id: str
    model_id: str
    tool_id: str

    @classmethod
    def create(cls) -> "RuntimeIDs":
        return cls(*(new_id(prefix) for prefix in (
            "run", "trace", "mission", "task", "event", "experiment",
            "change", "prompt", "agent", "model", "tool",
        )))
