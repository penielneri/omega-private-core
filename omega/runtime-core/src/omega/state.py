from __future__ import annotations
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

class RuntimeStatus(str, Enum):
    BOOTING="BOOTING"; INITIALIZING="INITIALIZING"; READY="READY"; OBSERVING="OBSERVING"
    RETRIEVING="RETRIEVING"; RESEARCHING="RESEARCHING"; LEARNING="LEARNING"; REASONING="REASONING"
    PLANNING="PLANNING"; DECIDING="DECIDING"; EXECUTING="EXECUTING"; VERIFYING="VERIFYING"
    CONSOLIDATING="CONSOLIDATING"; WAITING="WAITING"; DEGRADED="DEGRADED"; RECOVERING="RECOVERING"
    BLOCKED="BLOCKED"; SAFE_MODE="SAFE_MODE"; FAILED="FAILED"; SHUTTING_DOWN="SHUTTING_DOWN"
    COMPLETED="COMPLETED"

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

@dataclass
class GlobalWorkspace:
    objective: str = ""
    current_context: str = ""
    relevant_facts: list[Any] = field(default_factory=list)
    hypotheses: list[Any] = field(default_factory=list)
    assumptions: list[Any] = field(default_factory=list)
    questions: list[Any] = field(default_factory=list)
    risks: list[Any] = field(default_factory=list)
    plan: list[Any] = field(default_factory=list)
    decision: Any = None
    next_action: str = ""

@dataclass
class RuntimeState:
    system_id: str
    runtime_version: str
    architecture_version: str
    run_id: str = ""
    trace_id: str = ""
    status: RuntimeStatus = RuntimeStatus.BOOTING
    started_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)
    active_mission: str | None = None
    active_task: str | None = None
    active_objective: str = ""
    active_agents: list[str] = field(default_factory=list)
    active_models: list[str] = field(default_factory=list)
    active_tools: list[str] = field(default_factory=list)
    workspace: GlobalWorkspace = field(default_factory=GlobalWorkspace)
    facts: list[Any] = field(default_factory=list)
    hypotheses: list[Any] = field(default_factory=list)
    assumptions: list[Any] = field(default_factory=list)
    uncertainties: list[Any] = field(default_factory=list)
    contradictions: list[Any] = field(default_factory=list)
    current_plan: list[Any] = field(default_factory=list)
    current_decisions: list[Any] = field(default_factory=list)
    resource_usage: dict[str, Any] = field(default_factory=dict)
    memory_references: list[str] = field(default_factory=list)
    evidence_references: list[str] = field(default_factory=list)
    safety_override: dict[str, Any] = field(default_factory=dict)
    last_checkpoint: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RuntimeState":
        data = dict(data)
        data["status"] = RuntimeStatus(data.get("status", RuntimeStatus.BOOTING.value))
        data["workspace"] = GlobalWorkspace(**(data.get("workspace") or {}))
        return cls(**data)
