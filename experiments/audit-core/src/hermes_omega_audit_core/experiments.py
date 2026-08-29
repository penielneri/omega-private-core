"""Immutable experiment preregistration ledger."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any

from .store import AuditStore


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


@dataclass(frozen=True)
class ExperimentRecord:
    experiment_id: str
    gap_id: str
    root_cause_hypothesis: str
    baseline_version: str
    change_hypothesis: str
    primary_metric: str
    secondary_metrics: tuple[str, ...]
    guardrails: tuple[str, ...]
    test_data: tuple[str, ...]
    holdout_policy: str
    expected_effect: str
    failure_threshold: str
    rollback_plan: str

    def __post_init__(self) -> None:
        for name, value in asdict(self).items():
            if isinstance(value, str) and not value:
                raise ValueError(f"{name} must not be empty")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def digest(self) -> str:
        return hashlib.sha256(_canonical(self.to_dict()).encode()).hexdigest()


class ExperimentRegistry:
    def __init__(self, store: AuditStore) -> None:
        self.store = store

    def preregister(self, record: ExperimentRecord) -> bool:
        existing = self.store.connection.execute(
            "SELECT protocol_digest FROM experiments WHERE experiment_id = ?",
            (record.experiment_id,),
        ).fetchone()
        if existing is not None:
            if existing["protocol_digest"] != record.digest():
                raise ValueError("preregistered experiment is immutable")
            return False
        with self.store.connection:
            self.store.connection.execute(
                """
                INSERT INTO experiments
                    (experiment_id, protocol_json, protocol_digest, state)
                VALUES (?, ?, ?, 'PREREGISTERED')
                """,
                (
                    record.experiment_id,
                    _canonical(record.to_dict()),
                    record.digest(),
                ),
            )
        return True

    def get(self, experiment_id: str) -> ExperimentRecord:
        row = self.store.connection.execute(
            "SELECT protocol_json FROM experiments WHERE experiment_id = ?",
            (experiment_id,),
        ).fetchone()
        if row is None:
            raise KeyError(experiment_id)
        payload = json.loads(row["protocol_json"])
        for field in ("secondary_metrics", "guardrails", "test_data"):
            payload[field] = tuple(payload[field])
        return ExperimentRecord(**payload)
