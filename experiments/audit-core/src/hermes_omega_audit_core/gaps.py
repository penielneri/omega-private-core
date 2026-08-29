"""Comparative, explicitly non-calibrated gap registry."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any

from .store import AuditStore


@dataclass(frozen=True)
class GapRecord:
    gap_id: str
    description: str
    symptoms: tuple[str, ...]
    affected_modules: tuple[str, ...]
    affected_capabilities: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    unknown_information: tuple[str, ...]
    impact: int
    severity: int
    frequency: int
    dependency_centrality: int
    fixability: int
    implementation_cost: int
    risk: int
    expected_gain: int
    complexity: int
    root_cause_hypotheses: tuple[str, ...]
    status: str

    def __post_init__(self) -> None:
        dimensions = (
            "impact",
            "severity",
            "frequency",
            "dependency_centrality",
            "fixability",
            "implementation_cost",
            "risk",
            "expected_gain",
            "complexity",
        )
        for name in dimensions:
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= 5:
                raise ValueError(f"{name} must be an integer in [1, 5]")
        if not self.gap_id or not self.description or not self.status:
            raise ValueError("gap identity, description and status are required")

    @property
    def priority_index(self) -> int:
        leverage = (
            self.impact
            + self.severity
            + self.frequency
            + self.dependency_centrality
            + self.fixability
            + self.expected_gain
        )
        burden = self.implementation_cost + self.risk + self.complexity
        return leverage - burden

    @property
    def priority_band(self) -> str:
        if self.priority_index >= 15:
            return "HIGH"
        if self.priority_index >= 7:
            return "MEDIUM"
        return "LOW"

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["priority_index"] = self.priority_index
        payload["priority_band"] = self.priority_band
        payload["priority_semantics"] = "COMPARATIVE_NOT_CALIBRATED"
        return payload


class GapRegistry:
    def __init__(self, store: AuditStore) -> None:
        self.store = store

    def register(self, gap: GapRecord) -> None:
        payload = json.dumps(
            gap.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        with self.store.connection:
            self.store.connection.execute(
                """
                INSERT INTO gaps
                    (gap_id, payload_json, priority_index, priority_band, status)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(gap_id) DO UPDATE SET
                    payload_json=excluded.payload_json,
                    priority_index=excluded.priority_index,
                    priority_band=excluded.priority_band,
                    status=excluded.status,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (
                    gap.gap_id,
                    payload,
                    gap.priority_index,
                    gap.priority_band,
                    gap.status,
                ),
            )

    def ranked(self) -> list[GapRecord]:
        rows = self.store.connection.execute(
            "SELECT payload_json FROM gaps ORDER BY priority_index DESC, gap_id ASC"
        ).fetchall()
        records: list[GapRecord] = []
        tuple_fields = {
            "symptoms",
            "affected_modules",
            "affected_capabilities",
            "evidence_ids",
            "unknown_information",
            "root_cause_hypotheses",
        }
        for row in rows:
            payload = json.loads(row["payload_json"])
            payload.pop("priority_index", None)
            payload.pop("priority_band", None)
            payload.pop("priority_semantics", None)
            for field in tuple_fields:
                payload[field] = tuple(payload[field])
            records.append(GapRecord(**payload))
        return records
