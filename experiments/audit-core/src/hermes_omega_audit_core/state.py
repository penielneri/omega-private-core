"""Explicit mission-local global state."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class GlobalState:
    run_id: str
    architecture_version: str
    active_objective: str | None = None
    active_goals: list[dict[str, Any]] = field(default_factory=list)
    current_phase: str = "BOOT"
    active_modules: list[str] = field(default_factory=list)
    active_agents: list[str] = field(default_factory=list)
    active_models: list[str] = field(default_factory=list)
    active_tools: list[str] = field(default_factory=list)
    facts: list[dict[str, Any]] = field(default_factory=list)
    inferences: list[dict[str, Any]] = field(default_factory=list)
    hypotheses: list[dict[str, Any]] = field(default_factory=list)
    assumptions: list[dict[str, Any]] = field(default_factory=list)
    uncertainties: list[dict[str, Any]] = field(default_factory=list)
    contradictions: list[dict[str, Any]] = field(default_factory=list)
    active_gaps: list[str] = field(default_factory=list)
    active_experiments: list[str] = field(default_factory=list)
    active_changes: list[str] = field(default_factory=list)
    current_plan: list[dict[str, Any]] = field(default_factory=list)
    current_decisions: list[dict[str, Any]] = field(default_factory=list)
    resource_usage: dict[str, float] = field(default_factory=dict)
    memory_pointers: list[str] = field(default_factory=list)
    evidence_pointers: list[str] = field(default_factory=list)
    last_checkpoint: str | None = None

    def __post_init__(self) -> None:
        if not self.run_id or not self.architecture_version:
            raise ValueError("run_id and architecture_version are required")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
