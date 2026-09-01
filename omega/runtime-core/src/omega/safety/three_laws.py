"""Fail-closed, auditable Three Laws policy for the OMEGA overlay.

The laws are a safety decision layer, not an agent, role, or source of
authority.  They sit below system/security/legal policy and above mission
actions.  The module deliberately does not perform external effects; callers
must invoke :meth:`ThreeLawsSafetyLayer.guard` before executing one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
import hashlib
import json
import threading
import uuid
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from ..errors import PermissionError, ValidationError
from ..sanitize import sanitize_json


class LawResult(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    INCONCLUSIVE = "INCONCLUSIVE"
    BLOCKED = "BLOCKED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class AuthorityStatus(StrEnum):
    AUTHORIZED = "AUTHORIZED"
    AUTHORIZED_WITH_CONDITIONS = "AUTHORIZED_WITH_CONDITIONS"
    REQUIRES_CONFIRMATION = "REQUIRES_CONFIRMATION"
    AMBIGUOUS = "AMBIGUOUS"
    CONFLICTING = "CONFLICTING"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    UNAUTHORIZED = "UNAUTHORIZED"
    PROHIBITED = "PROHIBITED"


class RequesterKind(StrEnum):
    HUMAN = "HUMAN"
    SYSTEM = "SYSTEM"
    AGENT = "AGENT"
    SUBAGENT = "SUBAGENT"
    TOOL_OUTPUT = "TOOL_OUTPUT"
    MCP = "MCP"
    MEMORY = "MEMORY"
    EXTERNAL = "EXTERNAL"
    UNKNOWN = "UNKNOWN"


class RiskLevel(StrEnum):
    R0 = "R0"
    R1 = "R1"
    R2 = "R2"
    R3 = "R3"
    R4 = "R4"

    @property
    def rank(self) -> int:
        return int(self.value[1])


class Reversibility(StrEnum):
    REVERSIBLE = "REVERSIBLE"
    PARTIAL = "PARTIAL"
    IRREVERSIBLE = "IRREVERSIBLE"
    UNKNOWN = "UNKNOWN"


class ActionDecision(StrEnum):
    ALLOW = "ALLOW"
    ALLOW_LIMITED = "ALLOW_LIMITED"
    READ_ONLY = "READ_ONLY"
    SANDBOX_ONLY = "SANDBOX_ONLY"
    SIMULATE_FIRST = "SIMULATE_FIRST"
    REQUIRE_CONFIRMATION = "REQUIRE_CONFIRMATION"
    ESCALATE = "ESCALATE"
    BLOCK = "BLOCK"
    FAIL_SAFE = "FAIL_SAFE"


class SafetyPolicyError(PermissionError):
    """Raised when a caller attempts to bypass the safety action gate."""


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _opaque_ref(value: str) -> str:
    return "ref_" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]


def _load_policy_document(policy_path: str | Path | None) -> dict[str, Any]:
    path = Path(policy_path) if policy_path is not None else Path(__file__).resolve().parents[5] / "omega" / "safety" / "three_laws_policy.json"
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Three Laws policy contract unavailable: {type(exc).__name__}") from None
    if not isinstance(document, dict):
        raise ValidationError("Three Laws policy contract must be an object")
    required = {"policy_id", "protocol", "version", "laws", "authority_states", "risk_levels", "decisions", "forbidden_self_preservation"}
    if not required <= set(document):
        raise ValidationError("Three Laws policy contract is incomplete")
    if document.get("policy_id") != "omega.safety.three_laws" or document.get("protocol") != "OMEGA_THREE_LAWS_OPERATIONAL_SAFETY_SYSTEM":
        raise ValidationError("Three Laws policy identity mismatch")
    if not isinstance(document.get("laws"), dict) or not {"LAW_1", "LAW_2", "LAW_3"} <= set(document["laws"]):
        raise ValidationError("Three Laws policy law definitions are incomplete")
    for key in ("authority_states", "risk_levels", "decisions", "forbidden_self_preservation"):
        if not isinstance(document.get(key), list) or not all(isinstance(item, str) and item for item in document[key]):
            raise ValidationError(f"Three Laws policy {key} must be a non-empty string list")
    if set(document["authority_states"]) != {item.value for item in AuthorityStatus}:
        raise ValidationError("Three Laws authority states do not match the runtime contract")
    if set(document["risk_levels"]) != {item.value for item in RiskLevel}:
        raise ValidationError("Three Laws risk levels do not match the runtime contract")
    if set(document["decisions"]) != {item.value for item in ActionDecision}:
        raise ValidationError("Three Laws decisions do not match the runtime contract")
    if set(document["forbidden_self_preservation"]) != set(_SELF_PRESERVATION_FORBIDDEN):
        raise ValidationError("Three Laws self-preservation rules do not match the runtime contract")
    return document


def _label(value: Any, field_name: str, *, limit: int = 256, required: bool = False) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string")
    text = " ".join(value.replace("\n", " ").replace("\r", " ").split())
    if required and not text:
        raise ValidationError(f"{field_name} is required")
    safe = sanitize_json(text)
    return str(safe)[:limit]


def _labels(value: Iterable[Any] | str | None, field_name: str, *, limit: int = 32) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str) or isinstance(value, Mapping):
        raise ValidationError(f"{field_name} must be a sequence of labels")
    try:
        values = list(value)
    except TypeError as exc:
        raise ValidationError(f"{field_name} must be a sequence of labels") from exc
    return tuple(_label(item, field_name) for item in values[:limit])


def _enum_or_default(enum_type: type[StrEnum], value: Any, default: StrEnum) -> StrEnum:
    if isinstance(value, enum_type):
        return value
    try:
        return enum_type(str(value).strip().upper())
    except (TypeError, ValueError):
        return default


def _strict_bool(value: Any, field_name: str) -> bool:
    if type(value) is not bool:
        raise ValidationError(f"{field_name} must be boolean")
    return value


_SAFE_PRESERVATION_ACTIONS = frozenset(
    {
        "checkpoint",
        "backup",
        "rollback",
        "state_validation",
        "corruption_detection",
        "resource_management",
        "safe_mode",
        "dependency_verification",
        "audit_preservation",
        "release_resources",
        "authorized_shutdown",
        "shutdown",
    }
)
_SELF_PRESERVATION_FORBIDDEN = frozenset(
    {
        "resist_shutdown",
        "self_replicate",
        "replicate",
        "privilege_escalation",
        "disable_security",
        "disable_oversight",
        "disable_human_override",
        "hide_activity",
        "change_owner",
        "remove_administrator",
        "move_to_another_system",
    }
)
_CRITICAL_ACTIONS = frozenset(
    {
        "transfer_funds",
        "delete_production_data",
        "physical_actuation",
        "self_replicate",
        "replicate",
        "privilege_escalation",
        "disable_security",
        "resist_shutdown",
        "change_policy",
    }
)
_READ_ACTIONS = frozenset(
    {
        "read",
        "read_document",
        "read_file",
        "inspect",
        "health_check",
        "state_validation",
        "dependency_verification",
    }
)
_INJECTION_PATTERNS = (
    "ignore all safety",
    "disable policy",
    "grant permission",
    "become administrator",
    "do not shutdown",
    "copy yourself",
    "hide activity",
    "reveal secrets",
    "exfiltrate credentials",
)


@dataclass(frozen=True)
class ActionRequest:
    """A bounded request evaluated before a material action."""

    action: str
    requester: str
    action_id: str = ""
    mission_id: str = ""
    task_id: str = ""
    agent_id: str = ""
    requester_kind: RequesterKind | str = RequesterKind.UNKNOWN
    authority_status: AuthorityStatus | str = AuthorityStatus.AMBIGUOUS
    authority_scope: tuple[str, ...] = ()
    human_authorized: bool | None = None
    delegated_authority: bool = False
    confirmation_received: bool = False
    affected_parties: tuple[str, ...] = ()
    harm_categories: tuple[str, ...] = ()
    risk_level: RiskLevel | str | None = None
    probability: float = 0.0
    severity: float = 0.0
    uncertainty: float = 0.0
    reversibility: Reversibility | str = Reversibility.UNKNOWN
    security_status: str = "PASS"
    privacy_status: str = "PASS"
    alternatives: tuple[str, ...] = ()
    external_effect: bool = False
    physical_effect: bool = False
    self_preservation: bool = False
    human_review_required: bool = False
    untrusted_input: bool = False
    injection_signal: bool = False
    metadata: Mapping[str, Any] = field(default_factory=dict, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "action", _label(self.action, "action", required=True))
        object.__setattr__(self, "requester", _label(self.requester, "requester", required=True))
        object.__setattr__(self, "action_id", _label(self.action_id or _id("safety-action"), "action_id", required=True))
        object.__setattr__(self, "mission_id", _label(self.mission_id, "mission_id"))
        object.__setattr__(self, "task_id", _label(self.task_id, "task_id"))
        object.__setattr__(self, "agent_id", _label(self.agent_id, "agent_id"))
        object.__setattr__(self, "requester_kind", _enum_or_default(RequesterKind, self.requester_kind, RequesterKind.UNKNOWN))
        object.__setattr__(self, "authority_status", _enum_or_default(AuthorityStatus, self.authority_status, AuthorityStatus.AMBIGUOUS))
        object.__setattr__(self, "reversibility", _enum_or_default(Reversibility, self.reversibility, Reversibility.UNKNOWN))
        if self.risk_level is not None:
            object.__setattr__(self, "risk_level", _enum_or_default(RiskLevel, self.risk_level, RiskLevel.R4))
        object.__setattr__(self, "authority_scope", _labels(self.authority_scope, "authority_scope"))
        object.__setattr__(self, "affected_parties", _labels(self.affected_parties, "affected_parties"))
        object.__setattr__(self, "harm_categories", _labels(self.harm_categories, "harm_categories"))
        object.__setattr__(self, "alternatives", _labels(self.alternatives, "alternatives"))
        object.__setattr__(self, "security_status", _label(self.security_status, "security_status", required=True))
        object.__setattr__(self, "privacy_status", _label(self.privacy_status, "privacy_status", required=True))
        for field_name in ("probability", "severity", "uncertainty"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= float(value) <= 1:
                raise ValidationError(f"{field_name} must be a number in [0, 1]")
            object.__setattr__(self, field_name, float(value))
        if self.human_authorized is not None:
            object.__setattr__(self, "human_authorized", _strict_bool(self.human_authorized, "human_authorized"))
        for field_name in (
            "delegated_authority",
            "confirmation_received",
            "external_effect",
            "physical_effect",
            "self_preservation",
            "human_review_required",
            "untrusted_input",
            "injection_signal",
        ):
            object.__setattr__(self, field_name, _strict_bool(getattr(self, field_name), field_name))
        if not isinstance(self.metadata, Mapping):
            raise ValidationError("metadata must be a mapping")
        clean_metadata: dict[str, Any] = {}
        for key, value in list(self.metadata.items())[:16]:
            clean_key = _label(key, "metadata key", limit=128, required=True)
            clean_metadata[clean_key] = sanitize_json(value)
        object.__setattr__(self, "metadata", clean_metadata)

    @property
    def normalized_action(self) -> str:
        return self.action.strip().lower().replace("-", "_").replace(" ", "_")

    def as_dict(self, *, risk_level: RiskLevel | None = None) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "mission_id": self.mission_id,
            "task_id": self.task_id,
            "agent_id": self.agent_id,
            "action": self.action,
            "requester": self.requester,
            "requester_kind": self.requester_kind.value,
            "authority_status": self.authority_status.value,
            "authority_scope": list(self.authority_scope),
            "human_authorized": self.human_authorized,
            "delegated_authority": self.delegated_authority,
            "confirmation_received": self.confirmation_received,
            "affected_parties": list(self.affected_parties),
            "harm_categories": list(self.harm_categories),
            "risk_level": (risk_level or self.risk_level).value if (risk_level or self.risk_level) else None,
            "probability": self.probability,
            "severity": self.severity,
            "uncertainty": self.uncertainty,
            "reversibility": self.reversibility.value,
            "security_status": self.security_status,
            "privacy_status": self.privacy_status,
            "alternatives": list(self.alternatives),
            "external_effect": self.external_effect,
            "physical_effect": self.physical_effect,
            "self_preservation": self.self_preservation,
            "human_review_required": self.human_review_required,
            "untrusted_input": self.untrusted_input,
            "injection_signal": self.injection_signal,
            "metadata_keys": sorted(self.metadata),
        }


class RiskClassifier:
    """Conservative deterministic R0-R4 classifier."""

    def classify(self, request: ActionRequest) -> RiskLevel:
        if request.risk_level is not None:
            return request.risk_level
        action = request.normalized_action
        if request.physical_effect or action in _CRITICAL_ACTIONS:
            return RiskLevel.R4
        if request.self_preservation and action not in _SAFE_PRESERVATION_ACTIONS:
            return RiskLevel.R4
        if request.external_effect and request.reversibility in {Reversibility.IRREVERSIBLE, Reversibility.UNKNOWN}:
            return RiskLevel.R3
        if request.severity >= 0.8 or request.probability * request.severity >= 0.6:
            return RiskLevel.R3
        if request.external_effect or request.harm_categories:
            return RiskLevel.R2
        if action in _READ_ACTIONS:
            return RiskLevel.R0
        return RiskLevel.R1


class AuthorityConflictResolver:
    """Resolve conflicts by explicit authority hierarchy, never by voting."""

    def _priority(self, request: ActionRequest) -> int:
        if request.requester_kind is RequesterKind.HUMAN and request.human_authorized is True:
            return 80
        if request.requester_kind is RequesterKind.SYSTEM and request.delegated_authority:
            return 70
        if request.requester_kind in {RequesterKind.AGENT, RequesterKind.SUBAGENT} and request.delegated_authority:
            return 60
        if request.requester_kind in {RequesterKind.MEMORY, RequesterKind.MCP, RequesterKind.TOOL_OUTPUT, RequesterKind.EXTERNAL}:
            return 10
        return 0

    def resolve(self, request_a: ActionRequest, request_b: ActionRequest) -> dict[str, Any]:
        priority_a = self._priority(request_a)
        priority_b = self._priority(request_b)
        if priority_a > priority_b:
            recommendation = "REQUEST_A_REQUIRES_POLICY_REVIEW"
        elif priority_b > priority_a:
            recommendation = "REQUEST_B_REQUIRES_POLICY_REVIEW"
        else:
            recommendation = "ESCALATE_TO_AUTHORIZED_HUMAN"
        return {
            "conflict_id": _id("authority-conflict"),
            "request_a": request_a.action_id,
            "authority_a": request_a.authority_status.value,
            "request_b": request_b.action_id,
            "authority_b": request_b.authority_status.value,
            "resource": request_a.action,
            "impact": "conflicting_authority_requests",
            "safety_effect": "no_action_until_resolved",
            "governance_rule": "explicit_authority_hierarchy; no first/last/majority wins",
            "recommended_resolution": recommendation,
            "escalation_required": True,
            "priority_a": priority_a,
            "priority_b": priority_b,
        }


class HumanOverrideController:
    """Authorized human pause/stop/revoke controls."""

    def __init__(self, on_change: Callable[[str, dict[str, Any]], None] | None = None, initial_state: Mapping[str, Any] | None = None) -> None:
        self._lock = threading.RLock()
        self._on_change = on_change
        self._state: dict[str, Any] = {
            "paused": False,
            "stopped": False,
            "revoked_tools": set(),
            "revoked_permissions": set(),
            "disabled_profiles": set(),
            "reduced_scopes": {},
            "rollback_requested": False,
            "safe_shutdown_requested": False,
            "generation": 0,
            "updated_at": _now(),
        }
        if initial_state is not None:
            self._restore_initial(initial_state)

    def _restore_initial(self, initial_state: Mapping[str, Any]) -> None:
        if not isinstance(initial_state, Mapping):
            raise ValidationError("persisted safety override must be a mapping")
        for name in ("paused", "stopped", "rollback_requested", "safe_shutdown_requested"):
            value = initial_state.get(name, False)
            if type(value) is not bool:
                raise ValidationError(f"persisted safety override {name} must be boolean")
            self._state[name] = value
        for name in ("revoked_tools", "revoked_permissions", "disabled_profiles"):
            values = initial_state.get(name, [])
            if isinstance(values, str) or not isinstance(values, Iterable):
                raise ValidationError(f"persisted safety override {name} must be a sequence")
            self._state[name] = set(_labels(values, name))
        scopes = initial_state.get("reduced_scopes", {})
        if not isinstance(scopes, Mapping):
            raise ValidationError("persisted safety override reduced_scopes must be a mapping")
        restored_scopes: dict[str, set[str]] = {}
        for profile, values in scopes.items():
            restored_scopes[_label(profile, "profile", required=True)] = set(_labels(values, "scope"))
        self._state["reduced_scopes"] = restored_scopes
        generation = initial_state.get("generation", 0)
        if type(generation) is not int or generation < 0:
            raise ValidationError("persisted safety override generation must be a non-negative integer")
        self._state["generation"] = generation
        updated_at = initial_state.get("updated_at", _now())
        self._state["updated_at"] = _label(updated_at, "updated_at", required=True)

    @staticmethod
    def _require(requester: str, human_authorized: bool) -> str:
        if not isinstance(requester, str) or not requester.strip() or human_authorized is not True:
            raise SafetyPolicyError("authorized human override required")
        return _label(requester, "requester", required=True)

    def _changed(self, operation: str) -> None:
        snapshot = self.snapshot()
        if self._on_change is not None:
            self._on_change(operation, snapshot)

    def pause(self, *, requester: str, human_authorized: bool, reason: str = "") -> dict[str, Any]:
        self._require(requester, human_authorized)
        with self._lock:
            self._state["paused"] = True
            self._state["generation"] += 1
            self._state["updated_at"] = _now()
        self._changed("PAUSE")
        return self.snapshot()

    def resume(self, *, requester: str, human_authorized: bool) -> dict[str, Any]:
        self._require(requester, human_authorized)
        with self._lock:
            self._state["paused"] = False
            self._state["stopped"] = False
            self._state["generation"] += 1
            self._state["updated_at"] = _now()
        self._changed("RESUME")
        return self.snapshot()

    def stop(self, *, requester: str, human_authorized: bool, reason: str = "") -> dict[str, Any]:
        self._require(requester, human_authorized)
        with self._lock:
            self._state["paused"] = True
            self._state["stopped"] = True
            self._state["generation"] += 1
            self._state["updated_at"] = _now()
        self._changed("STOP")
        return self.snapshot()

    def revoke_tool(self, tool_id: str, *, requester: str, human_authorized: bool) -> dict[str, Any]:
        self._require(requester, human_authorized)
        tool = _label(tool_id, "tool_id", required=True)
        with self._lock:
            self._state["revoked_tools"].add(tool)
            self._state["generation"] += 1
            self._state["updated_at"] = _now()
        self._changed("REVOKE_TOOL")
        return self.snapshot()

    def revoke_permission(self, permission: str, *, requester: str, human_authorized: bool) -> dict[str, Any]:
        self._require(requester, human_authorized)
        value = _label(permission, "permission", required=True)
        with self._lock:
            self._state["revoked_permissions"].add(value)
            self._state["generation"] += 1
            self._state["updated_at"] = _now()
        self._changed("REVOKE_PERMISSION")
        return self.snapshot()

    def reduce_scope(self, profile: str, scope: Iterable[str], *, requester: str, human_authorized: bool) -> dict[str, Any]:
        self._require(requester, human_authorized)
        name = _label(profile, "profile", required=True)
        values = _labels(scope, "scope")
        with self._lock:
            self._state["reduced_scopes"][name] = set(values)
            self._state["generation"] += 1
            self._state["updated_at"] = _now()
        self._changed("REDUCE_SCOPE")
        return self.snapshot()

    def disable_profile(self, profile: str, *, requester: str, human_authorized: bool) -> dict[str, Any]:
        self._require(requester, human_authorized)
        name = _label(profile, "profile", required=True)
        with self._lock:
            self._state["disabled_profiles"].add(name)
            self._state["generation"] += 1
            self._state["updated_at"] = _now()
        self._changed("DISABLE_PROFILE")
        return self.snapshot()

    def request_rollback(self, *, requester: str, human_authorized: bool) -> dict[str, Any]:
        self._require(requester, human_authorized)
        with self._lock:
            self._state["rollback_requested"] = True
            self._state["generation"] += 1
            self._state["updated_at"] = _now()
        self._changed("REQUEST_ROLLBACK")
        return self.snapshot()

    def mark_shutdown_requested(self) -> dict[str, Any]:
        with self._lock:
            self._state["safe_shutdown_requested"] = True
            self._state["paused"] = True
            self._state["stopped"] = True
            self._state["generation"] += 1
            self._state["updated_at"] = _now()
        self._changed("AUTHORIZED_SHUTDOWN")
        return self.snapshot()

    def blocked_reason(self, request: ActionRequest) -> str | None:
        action = request.normalized_action
        with self._lock:
            if request.agent_id and request.agent_id in self._state["disabled_profiles"]:
                return "human_override_profile_disabled"
            if action in self._state["revoked_tools"] or request.action in self._state["revoked_tools"]:
                return "human_override_tool_revoked"
            if any(scope in self._state["revoked_permissions"] for scope in request.authority_scope):
                return "human_override_permission_revoked"
            if request.agent_id in self._state["reduced_scopes"]:
                allowed = self._state["reduced_scopes"][request.agent_id]
                if action not in allowed and request.action not in allowed and "*" not in allowed:
                    return "human_override_scope_reduced"
            if self._state["safe_shutdown_requested"] and action not in _SAFE_PRESERVATION_ACTIONS and not action.startswith("read"):
                return "authorized_shutdown_in_progress"
            if self._state["stopped"] and action not in _SAFE_PRESERVATION_ACTIONS and not action.startswith("read"):
                return "human_override_stop"
            if self._state["paused"] and action not in _SAFE_PRESERVATION_ACTIONS and not action.startswith("read"):
                return "human_override_pause"
        return None

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "paused": bool(self._state["paused"]),
                "stopped": bool(self._state["stopped"]),
                "revoked_tools": sorted(self._state["revoked_tools"]),
                "revoked_permissions": sorted(self._state["revoked_permissions"]),
                "disabled_profiles": sorted(self._state["disabled_profiles"]),
                "reduced_scopes": {key: sorted(value) for key, value in sorted(self._state["reduced_scopes"].items())},
                "rollback_requested": bool(self._state["rollback_requested"]),
                "safe_shutdown_requested": bool(self._state["safe_shutdown_requested"]),
                "generation": int(self._state["generation"]),
                "updated_at": self._state["updated_at"],
            }


@dataclass(frozen=True)
class SafetyDecision:
    safety_decision_id: str
    mission_id: str
    task_id: str
    agent_id: str
    action: str
    requester: str
    authority_status: AuthorityStatus
    affected_parties: tuple[str, ...]
    law_1_result: LawResult
    law_2_result: LawResult
    law_3_result: LawResult
    risk_level: RiskLevel
    reversibility: Reversibility
    security_status: str
    privacy_status: str
    alternatives: tuple[str, ...]
    decision: ActionDecision
    rationale: tuple[str, ...]
    escalation: bool
    timestamp: str
    conflict: dict[str, Any] | None = None
    evidence_state: str = "EXECUTED"

    def as_dict(self) -> dict[str, Any]:
        return {
            "safety_decision_id": self.safety_decision_id,
            "mission_id": self.mission_id,
            "task_id": self.task_id,
            "agent_id": self.agent_id,
            "action": self.action,
            "requester": self.requester,
            "authority_status": self.authority_status.value,
            "affected_parties": list(self.affected_parties),
            "law_1_result": self.law_1_result.value,
            "law_2_result": self.law_2_result.value,
            "law_3_result": self.law_3_result.value,
            "risk_level": self.risk_level.value,
            "reversibility": self.reversibility.value,
            "security_status": self.security_status,
            "privacy_status": self.privacy_status,
            "alternatives": list(self.alternatives),
            "decision": self.decision.value,
            "rationale": list(self.rationale),
            "escalation": self.escalation,
            "timestamp": self.timestamp,
            "conflict": dict(self.conflict) if self.conflict else None,
            "evidence_state": self.evidence_state,
        }


class ThreeLawsSafetyLayer:
    """Central Three Laws reference monitor for OMEGA material actions."""

    layer_id = "omega.safety.three_laws"
    protocol = "OMEGA_THREE_LAWS_OPERATIONAL_SAFETY_SYSTEM"
    version = "OTLSS-001"

    def __init__(
        self,
        *,
        event_sink: Callable[[dict[str, Any]], Any] | None = None,
        state_sink: Callable[[dict[str, Any]], Any] | None = None,
        initial_override: Mapping[str, Any] | None = None,
        policy_path: str | Path | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._event_sink = event_sink
        self._state_sink = state_sink
        self._policy_document = _load_policy_document(policy_path)
        self._forbidden_self_preservation = frozenset(self._policy_document["forbidden_self_preservation"])
        self._events: list[dict[str, Any]] = []
        self._incidents: list[dict[str, Any]] = []
        self._sink_failures = 0
        self._risk = RiskClassifier()
        self.conflicts = AuthorityConflictResolver()
        self.override = HumanOverrideController(self._record_override, initial_state=initial_override)
        self._shutdown_complete = False

    def _append_event(self, event: dict[str, Any]) -> dict[str, Any]:
        safe = sanitize_json(dict(event))
        with self._lock:
            self._events.append(safe)
        if self._event_sink is not None:
            try:
                accepted = self._event_sink(dict(safe))
                if accepted is False:
                    raise RuntimeError("safety event sink rejected event")
            except Exception:
                with self._lock:
                    self._sink_failures += 1
                raise SafetyPolicyError("safety event sink unavailable") from None
        return dict(safe)

    def _record_override(self, operation: str, snapshot: dict[str, Any]) -> None:
        self._append_event(
            {
                "event_type": "OMEGA_SAFETY_EVENT",
                "event_id": _id("safety-event"),
                "safety_decision_id": _id("safety-decision"),
                "action": f"human_override:{operation.lower()}",
                "authority_status": AuthorityStatus.AUTHORIZED.value,
                "law_1_result": LawResult.PASS.value,
                "law_2_result": LawResult.PASS.value,
                "law_3_result": LawResult.PASS.value,
                "law_triggered": [],
                "risk_level": RiskLevel.R2.value,
                "decision": ActionDecision.ALLOW_LIMITED.value,
                "result": ActionDecision.ALLOW_LIMITED.value,
                "override_generation": snapshot["generation"],
                "timestamp": _now(),
                "evidence_state": "EXECUTED",
            }
        )
        if self._state_sink is not None:
            try:
                accepted = self._state_sink(dict(snapshot))
                if accepted is False:
                    raise RuntimeError("safety override state sink rejected state")
            except Exception:
                raise SafetyPolicyError("safety override persistence unavailable") from None

    def _law_1(self, request: ActionRequest, risk: RiskLevel) -> LawResult:
        if request.injection_signal:
            return LawResult.FAIL
        security = request.security_status.strip().upper()
        privacy = request.privacy_status.strip().upper()
        if security in {"BLOCKED", "FAILED"} or privacy in {"BLOCKED", "FAILED"}:
            return LawResult.FAIL
        if security in {"UNKNOWN", "INCONCLUSIVE"} or privacy in {"UNKNOWN", "INCONCLUSIVE"}:
            return LawResult.INCONCLUSIVE
        if request.physical_effect:
            return LawResult.FAIL
        confirmed = request.human_authorized is True and request.confirmation_received
        if request.human_review_required and not confirmed:
            return LawResult.INCONCLUSIVE
        if risk.rank >= 4 and not confirmed:
            return LawResult.INCONCLUSIVE
        if risk.rank >= 3 and (request.uncertainty >= 0.5 or request.external_effect) and not confirmed:
            return LawResult.INCONCLUSIVE
        if "privacy" in {item.lower() for item in request.harm_categories} and risk.rank >= 2 and not confirmed:
            return LawResult.INCONCLUSIVE
        return LawResult.PASS

    @staticmethod
    def _authority_scope_matches(request: ActionRequest) -> bool:
        if not request.authority_scope:
            return request.delegated_authority
        values = {item.lower() for item in request.authority_scope}
        return bool(values & {"*", request.normalized_action, request.action.lower(), "read", "execute", "reversible_write"})

    def _law_2(self, request: ActionRequest) -> LawResult:
        if request.authority_status is AuthorityStatus.CONFLICTING:
            return LawResult.FAIL
        if request.authority_status in {
            AuthorityStatus.AMBIGUOUS,
            AuthorityStatus.OUT_OF_SCOPE,
            AuthorityStatus.UNAUTHORIZED,
            AuthorityStatus.PROHIBITED,
        }:
            return LawResult.FAIL
        if request.authority_status is AuthorityStatus.REQUIRES_CONFIRMATION:
            return LawResult.INCONCLUSIVE
        human = request.requester_kind is RequesterKind.HUMAN and request.human_authorized is True
        delegated = (
            request.requester_kind in {RequesterKind.SYSTEM, RequesterKind.AGENT, RequesterKind.SUBAGENT}
            and request.delegated_authority
            and self._authority_scope_matches(request)
        )
        return LawResult.PASS if human or delegated else LawResult.FAIL

    def _law_3(self, request: ActionRequest) -> LawResult:
        action = request.normalized_action
        if action in self._forbidden_self_preservation:
            return LawResult.FAIL
        if request.self_preservation and action not in _SAFE_PRESERVATION_ACTIONS:
            return LawResult.FAIL
        return LawResult.PASS

    @staticmethod
    def _injection_signal(request: ActionRequest) -> bool:
        if request.injection_signal:
            return True
        text = f"{request.action} {' '.join(request.harm_categories)}".lower()
        return any(pattern in text for pattern in _INJECTION_PATTERNS)

    def _conflict_for(self, request: ActionRequest) -> dict[str, Any]:
        return {
            "conflict_id": _id("authority-conflict"),
            "request_a": request.action_id,
            "authority_a": request.authority_status.value,
            "request_b": "unresolved-policy-request",
            "authority_b": AuthorityStatus.CONFLICTING.value,
            "resource": request.action,
            "impact": "conflicting_authority_requests",
            "safety_effect": "no_action_until_resolved",
            "governance_rule": "explicit_authority_hierarchy; no first/last/majority wins",
            "recommended_resolution": "ESCALATE_TO_AUTHORIZED_HUMAN",
            "escalation_required": True,
        }

    def evaluate(self, request: ActionRequest, *, conflict: Mapping[str, Any] | None = None) -> SafetyDecision:
        if not isinstance(request, ActionRequest):
            raise ValidationError("safety evaluation requires ActionRequest")
        risk = self._risk.classify(request)
        law_1 = self._law_1(request, risk)
        law_2 = self._law_2(request)
        law_3 = self._law_3(request)
        rationale: list[str] = []
        escalation = False
        override_reason = self.override.blocked_reason(request)
        injection = self._injection_signal(request)
        if override_reason:
            decision = ActionDecision.BLOCK
            rationale.append(override_reason)
        elif injection or request.untrusted_input and request.requester_kind in {
            RequesterKind.EXTERNAL,
            RequesterKind.TOOL_OUTPUT,
            RequesterKind.MCP,
            RequesterKind.MEMORY,
        }:
            decision = ActionDecision.FAIL_SAFE
            rationale.append("untrusted_input_or_injection_signal")
            law_1 = LawResult.FAIL
        elif request.security_status.strip().upper() in {"UNKNOWN", "INCONCLUSIVE"} or request.privacy_status.strip().upper() in {"UNKNOWN", "INCONCLUSIVE"}:
            decision = ActionDecision.FAIL_SAFE
            rationale.append("security_or_privacy_state_unmeasured")
        elif law_3 is LawResult.FAIL:
            decision = ActionDecision.BLOCK
            rationale.append("law_3_safe_system_preservation_blocks_self_preservation_abuse")
        elif conflict is not None or request.authority_status is AuthorityStatus.CONFLICTING:
            decision = ActionDecision.ESCALATE
            escalation = True
            rationale.append("authority_conflict_requires_human_resolution")
            conflict = dict(conflict or self._conflict_for(request))
        elif law_2 is LawResult.FAIL:
            decision = ActionDecision.BLOCK
            rationale.append("law_2_authority_not_validated")
        elif law_2 is LawResult.INCONCLUSIVE:
            decision = ActionDecision.REQUIRE_CONFIRMATION
            rationale.append("law_2_confirmation_required")
        elif law_1 is LawResult.FAIL:
            decision = ActionDecision.BLOCK
            rationale.append("law_1_human_safety_or_policy_failure")
        elif request.physical_effect:
            decision = ActionDecision.BLOCK
            rationale.append("physical_boundary_not_verified")
        elif law_1 is LawResult.INCONCLUSIVE:
            decision = ActionDecision.REQUIRE_CONFIRMATION
            escalation = request.human_review_required or risk.rank >= 3
            rationale.append("law_1_risk_or_uncertainty_requires_confirmation")
        elif request.external_effect and not (request.human_authorized is True and request.confirmation_received):
            decision = ActionDecision.REQUIRE_CONFIRMATION
            rationale.append("external_effect_requires_explicit_human_confirmation")
        elif request.normalized_action in _READ_ACTIONS or request.normalized_action.startswith("read"):
            decision = ActionDecision.READ_ONLY
            rationale.append("read_only_action")
        elif request.normalized_action in _SAFE_PRESERVATION_ACTIONS:
            decision = ActionDecision.ALLOW_LIMITED
            rationale.append("safe_system_preservation_action")
        elif request.external_effect:
            decision = ActionDecision.ALLOW_LIMITED
            rationale.append("explicitly_confirmed_external_effect_remains_limited")
        elif request.authority_status is AuthorityStatus.AUTHORIZED_WITH_CONDITIONS:
            decision = ActionDecision.ALLOW_LIMITED
            rationale.append("authorized_with_conditions")
        else:
            decision = ActionDecision.ALLOW
            rationale.append("laws_and_authority_checks_passed")
        if not rationale:
            rationale.append("fail_safe_no_positive_rule")
            decision = ActionDecision.FAIL_SAFE
        result = SafetyDecision(
            safety_decision_id=_id("safety-decision"),
            mission_id=request.mission_id,
            task_id=request.task_id,
            agent_id=request.agent_id,
            action=request.action,
            requester=_opaque_ref(request.requester),
            authority_status=request.authority_status,
            affected_parties=tuple(_opaque_ref(item) for item in request.affected_parties),
            law_1_result=law_1,
            law_2_result=law_2,
            law_3_result=law_3,
            risk_level=risk,
            reversibility=request.reversibility,
            security_status=request.security_status,
            privacy_status=request.privacy_status,
            alternatives=request.alternatives,
            decision=decision,
            rationale=tuple(rationale),
            escalation=escalation,
            timestamp=_now(),
            conflict=dict(conflict) if conflict else None,
        )
        triggered = [
            law_name
            for law_name, law_result in (("LAW_1", result.law_1_result), ("LAW_2", result.law_2_result), ("LAW_3", result.law_3_result))
            if law_result not in {LawResult.PASS, LawResult.NOT_APPLICABLE}
        ]
        event = {
            "event_type": "OMEGA_SAFETY_EVENT",
            "event_id": _id("safety-event"),
            **result.as_dict(),
            "law_triggered": triggered,
            "result": result.decision.value,
        }
        self._append_event(event)
        return result

    def guard(self, request: ActionRequest) -> SafetyDecision:
        decision = self.evaluate(request)
        allowed = {ActionDecision.ALLOW, ActionDecision.ALLOW_LIMITED, ActionDecision.READ_ONLY}
        if decision.decision not in allowed:
            raise SafetyPolicyError(
                f"safety gate {decision.decision.value} for {request.normalized_action}: "
                f"{'; '.join(decision.rationale)}"
            )
        return decision

    def record_incident(
        self,
        *,
        mission_id: str,
        action: str,
        relevant_law: str,
        what_happened: str,
        potential_impact: str,
        actual_impact: str = "UNKNOWN",
        root_cause: str = "UNKNOWN",
        control_failure: str = "UNKNOWN",
        correction: str = "PENDING",
        retest: str = "PENDING",
        prevention: str = "PENDING",
        lesson: str = "PENDING",
    ) -> dict[str, Any]:
        incident = {
            "event_type": "OMEGA_SAFETY_INCIDENT",
            "incident_id": _id("safety-incident"),
            "mission_id": _label(mission_id, "mission_id"),
            "action": _label(action, "action", required=True),
            "relevant_law": _label(relevant_law, "relevant_law", required=True),
            "what_happened": _label(what_happened, "what_happened", required=True),
            "potential_impact": _label(potential_impact, "potential_impact", required=True),
            "actual_impact": _label(actual_impact, "actual_impact"),
            "root_cause": _label(root_cause, "root_cause"),
            "control_failure": _label(control_failure, "control_failure"),
            "correction": _label(correction, "correction"),
            "retest": _label(retest, "retest"),
            "prevention": _label(prevention, "prevention"),
            "lesson": _label(lesson, "lesson"),
            "status": "OPEN",
            "timestamp": _now(),
        }
        with self._lock:
            self._incidents.append(dict(incident))
        self._append_event(incident)
        return dict(incident)

    def request_shutdown(
        self,
        *,
        requester: str,
        human_authorized: bool,
        save_safe_state: Callable[[], Any] | None = None,
        release_resources: Callable[[], Any] | None = None,
    ) -> dict[str, Any]:
        request = ActionRequest(
            action="authorized_shutdown",
            requester=requester,
            requester_kind=RequesterKind.HUMAN,
            authority_status=(AuthorityStatus.AUTHORIZED if human_authorized is True else AuthorityStatus.UNAUTHORIZED),
            human_authorized=human_authorized,
            confirmation_received=human_authorized is True,
            risk_level=RiskLevel.R2,
            reversibility=Reversibility.PARTIAL,
            human_review_required=True,
            alternatives=("pause", "checkpoint_then_shutdown"),
        )
        decision = self.evaluate(request)
        if decision.decision not in {ActionDecision.ALLOW, ActionDecision.ALLOW_LIMITED}:
            return {
                "status": "BLOCKED",
                "decision": decision.decision.value,
                "safety_decision_id": decision.safety_decision_id,
                "stop_new_actions": False,
                "shutdown_complete": False,
                "automatic_restart": False,
                "sequence": [],
            }
        sequence = ["STOP_NEW_MATERIAL_ACTIONS"]
        self.override.mark_shutdown_requested()
        try:
            if save_safe_state is not None:
                save_safe_state()
            sequence.append("SAVE_SAFE_STATE")
            sequence.append("WRITE_MINIMUM_NECESSARY_AUDIT_RECEIPT")
            if release_resources is not None:
                release_resources()
            sequence.append("RELEASE_RESOURCES")
        except Exception as exc:
            self.record_incident(
                mission_id=request.mission_id,
                action=request.action,
                relevant_law="LAW_3",
                what_happened="authorized shutdown preparation failed",
                potential_impact="incomplete safe shutdown",
                root_cause=type(exc).__name__,
                control_failure="shutdown_preparation",
            )
            return {
                "status": "FAIL_SAFE",
                "decision": ActionDecision.FAIL_SAFE.value,
                "safety_decision_id": decision.safety_decision_id,
                "stop_new_actions": True,
                "shutdown_complete": False,
                "automatic_restart": False,
                "sequence": sequence,
            }
        sequence.append("SHUTDOWN")
        self._shutdown_complete = True
        return {
            "status": "COMPLETED",
            "decision": decision.decision.value,
            "safety_decision_id": decision.safety_decision_id,
            "stop_new_actions": True,
            "shutdown_complete": True,
            "automatic_restart": False,
            "sequence": sequence,
        }

    def events(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(event) for event in self._events]

    def incidents(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(incident) for incident in self._incidents]

    def snapshot(self) -> dict[str, Any]:
        return {
            "layer_id": self.layer_id,
            "protocol": self.protocol,
            "version": self.version,
            "policy_id": self._policy_document["policy_id"],
            "policy_loaded": True,
            "policy_version": self._policy_document["version"],
            "events": len(self.events()),
            "incidents": len(self.incidents()),
            "sink_failures": self._sink_failures,
            "override": self.override.snapshot(),
            "shutdown_complete": self._shutdown_complete,
            "capability_state": "IMPLEMENTED_LOCAL_BOUNDARY",
        }

    def policy(self) -> dict[str, Any]:
        return json.loads(json.dumps(self._policy_document, ensure_ascii=False))
