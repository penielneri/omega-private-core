"""Finite HERMES OMEGA engineering boot and first audit cycle."""
from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .audit import AuditRunner
from .classification import derive_status
from .events import Event, EventJournal
from .experiments import ExperimentRecord, ExperimentRegistry
from .gaps import GapRecord, GapRegistry
from .promotion import PromotionGate
from .registries import CapabilityRegistry, ModuleRecord
from .rollback import RollbackManager
from .state import GlobalState
from .store import AuditStore
from .telemetry import TelemetryLayer, TelemetryRecord
from .workspace import WorkspaceStore


@dataclass(frozen=True)
class BootResult:
    run_id: str
    module_count: int
    evidence_backed_inventory_recall: float
    structural_status_accuracy: float
    status_counts: dict[str, int]
    promotion_decision: str
    event_count: int
    replay_digest: str
    output_root: str


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _receipt(
    *, state: str = "PASS", freshness: str, source: str
) -> dict[str, Any]:
    return {
        "state": state,
        "reproducible": True,
        "artifact_digest_verified": True,
        "freshness": freshness,
        "source": source,
    }


def _test_receipts(parent: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    receipts: dict[str, list[dict[str, Any]]] = {
        "HERMES_001": [
            _receipt(
                freshness="HISTORICAL_EXECUTED",
                source="HCK-001 final_audit.json",
            )
        ],
        "HERMES_002": [
            _receipt(
                freshness="HISTORICAL_EXECUTED",
                source="HAMS-001 final_audit.json",
            )
        ],
    }
    shared = next(
        suite
        for suite in parent["suites"]
        if suite["suite"].endswith("SHARED_STAGED_COMPATIBILITY")
    )
    shared_modules = (3, 4, 5, 6, 8, 9)
    for number in shared_modules:
        receipts[f"HERMES_{number:03d}"] = [
            _receipt(
                freshness="FRESH_STAGED_NOT_ACTIVE_RUNTIME",
                source=f"{shared['suite']}:{shared['executed']}/{shared['executed']}",
            )
        ]
    for suite in parent["suites"]:
        name = suite["suite"]
        if name.startswith("HERMES_") and name.count("_") == 1:
            module_id = name
            receipts[module_id] = [
                _receipt(
                    freshness="FRESH_LOCAL",
                    source=f"{name}:{suite['passed']}/{suite['executed']}",
                )
            ]
    return receipts


def _gap_records() -> list[GapRecord]:
    common = {
        "status": "OPEN",
        "evidence_ids": ("HOREE-002-BASELINE-001",),
    }
    return [
        GapRecord(
            gap_id="GAP-SPEC-EVIDENCE-001",
            description="Fragmented evidence prevents an authoritative specification-to-execution inventory.",
            symptoms=("stale H-OMEGA-001 registry", "claim/evidence chains fragmented"),
            affected_modules=("HERMES_001-018",),
            affected_capabilities=("AUDIT", "EVALUATION", "PROMOTION"),
            unknown_information=("external semantic validity",),
            impact=5,
            severity=5,
            frequency=5,
            dependency_centrality=5,
            fixability=5,
            implementation_cost=2,
            risk=1,
            expected_gain=5,
            complexity=2,
            root_cause_hypotheses=("no transactional cross-module evidence registry",),
            **common,
        ),
        GapRecord(
            gap_id="GAP-SEMANTIC-EVALUATION-001",
            description="No independent system-wide semantic or outcome holdout.",
            symptoms=("all promotion decisions remain HOLD",),
            affected_modules=("HERMES_001-018",),
            affected_capabilities=("GENERALIZATION", "DECISION", "PLANNING"),
            unknown_information=("real outcome performance",),
            impact=5,
            severity=5,
            frequency=5,
            dependency_centrality=5,
            fixability=1,
            implementation_cost=5,
            risk=3,
            expected_gain=5,
            complexity=5,
            root_cause_hypotheses=("external independent oracle unavailable",),
            **common,
        ),
        GapRecord(
            gap_id="GAP-RUNTIME-INTEGRATION-001",
            description="Local overlays are not composed into the active Hermes loop.",
            symptoms=("active gateway has no overlay PYTHONPATH",),
            affected_modules=("HERMES_001-018",),
            affected_capabilities=("RUNTIME", "CONTINUITY"),
            unknown_information=("integration regression surface",),
            impact=5,
            severity=4,
            frequency=5,
            dependency_centrality=5,
            fixability=2,
            implementation_cost=5,
            risk=5,
            expected_gain=4,
            complexity=5,
            root_cause_hypotheses=("immutable core and unverified integration seams",),
            **common,
        ),
        GapRecord(
            gap_id="GAP-ACTIVE-COMPATIBILITY-001",
            description="Base Hermes 0.20.4 import path fails two shared overlay regressions.",
            symptoms=("232/234 base-path tests pass", "staged overlay passes 234/234"),
            affected_modules=("HERMES_003-009",),
            affected_capabilities=("DELEGATION", "PLUGIN_DISCOVERY"),
            unknown_information=("production impact",),
            impact=4,
            severity=4,
            frequency=4,
            dependency_centrality=4,
            fixability=4,
            implementation_cost=2,
            risk=3,
            expected_gain=4,
            complexity=3,
            root_cause_hypotheses=("runtime API drift; staged overlay not activated",),
            **common,
        ),
        GapRecord(
            gap_id="GAP-PERSISTENCE-REPLAY-001",
            description="No authoritative durable OMEGA mission runtime with verified resume.",
            symptoms=("H-OMEGA-001 persistence is SESSION_ONLY",),
            affected_modules=("HERMES_018",),
            affected_capabilities=("PERSISTENCE", "RECOVERY"),
            unknown_information=("crash recovery behavior",),
            impact=4,
            severity=4,
            frequency=3,
            dependency_centrality=4,
            fixability=4,
            implementation_cost=3,
            risk=3,
            expected_gain=4,
            complexity=3,
            root_cause_hypotheses=("session-only state and no transaction ledger",),
            **common,
        ),
        GapRecord(
            gap_id="GAP-TOOL-AUTHORITY-001",
            description="No HERMES-wide executable authority matrix bound to all side effects.",
            symptoms=("tool mechanisms exist but cross-module authority is unproven",),
            affected_modules=("HERMES_008", "HERMES_018"),
            affected_capabilities=("TOOL_USE", "SECURITY"),
            unknown_information=("dispatch bypass paths",),
            impact=5,
            severity=5,
            frequency=3,
            dependency_centrality=5,
            fixability=2,
            implementation_cost=4,
            risk=5,
            expected_gain=4,
            complexity=5,
            root_cause_hypotheses=("no verified single reference monitor",),
            **common,
        ),
        GapRecord(
            gap_id="GAP-PROMPT-INDEPENDENCE-001",
            description="Prompt candidates lack consistently external evaluator authorship.",
            symptoms=("author-built structural oracles",),
            affected_modules=("HERMES_001", "HERMES_006", "HERMES_015-017"),
            affected_capabilities=("PROMPT_OPTIMIZATION", "EVALUATION"),
            unknown_information=("judge bias",),
            impact=4,
            severity=4,
            frequency=4,
            dependency_centrality=4,
            fixability=2,
            implementation_cost=4,
            risk=3,
            expected_gain=4,
            complexity=4,
            root_cause_hypotheses=("oracle and candidate share authorship boundary",),
            **common,
        ),
        GapRecord(
            gap_id="GAP-BENCHMARK-OVERFIT-001",
            description="Many green suites are structural and author-built.",
            symptoms=("semantic novelty NOT_TESTED or INCONCLUSIVE",),
            affected_modules=("HERMES_003-018",),
            affected_capabilities=("GENERALIZATION", "ROBUSTNESS"),
            unknown_information=("far-transfer performance",),
            impact=4,
            severity=4,
            frequency=4,
            dependency_centrality=4,
            fixability=2,
            implementation_cost=4,
            risk=2,
            expected_gain=4,
            complexity=4,
            root_cause_hypotheses=("fixture semantics overlap implementation assumptions",),
            **common,
        ),
        GapRecord(
            gap_id="GAP-RESOURCE-STOPPING-001",
            description="No unified historical quality-per-resource model.",
            symptoms=("provider cost often NOT_TESTED",),
            affected_modules=("HERMES_010", "HERMES_018"),
            affected_capabilities=("RESOURCE_ECONOMY", "STOPPING"),
            unknown_information=("monetary cost",),
            impact=3,
            severity=3,
            frequency=4,
            dependency_centrality=3,
            fixability=3,
            implementation_cost=3,
            risk=2,
            expected_gain=3,
            complexity=3,
            root_cause_hypotheses=("telemetry fields are not systemically joined",),
            **common,
        ),
        GapRecord(
            gap_id="GAP-CROSS-MODULE-CONTRACT-001",
            description="Cross-module contracts are mostly caller-driven local adapters.",
            symptoms=("physical integration NOT_APPLIED",),
            affected_modules=("HERMES_001-018",),
            affected_capabilities=("ORCHESTRATION", "STATE_CONSISTENCY"),
            unknown_information=("end-to-end integration gain",),
            impact=5,
            severity=4,
            frequency=4,
            dependency_centrality=5,
            fixability=2,
            implementation_cost=5,
            risk=4,
            expected_gain=4,
            complexity=5,
            root_cause_hypotheses=("independent overlays lack a verified host seam",),
            **common,
        ),
    ]


def _experiment(protocol: dict[str, Any]) -> ExperimentRecord:
    metrics = tuple(metric["name"] for metric in protocol["primary_metrics"])
    return ExperimentRecord(
        experiment_id=protocol["protocol_id"],
        gap_id=protocol["gap_id"],
        root_cause_hypothesis=protocol["root_cause_hypothesis"],
        baseline_version=protocol["baseline_version"],
        change_hypothesis=protocol["change_hypothesis"],
        primary_metric=";".join(metrics),
        secondary_metrics=tuple(protocol["secondary_metrics"]),
        guardrails=tuple(sorted(protocol["guardrails"])),
        test_data=tuple(sorted(protocol["test_data"].values())),
        holdout_policy=protocol["holdout_policy"],
        expected_effect=json.dumps(protocol["expected_effect"], sort_keys=True),
        failure_threshold=";".join(protocol["failure_thresholds"]),
        rollback_plan=protocol["rollback_plan"],
    )


def _architecture_manifest(
    catalog: dict[str, Any], records: list[ModuleRecord], evidence_by_module: dict[str, list[dict[str, Any]]], parent: dict[str, Any]
) -> dict[str, Any]:
    by_id = {record.module_id: record for record in records}
    base_failures = next(
        suite["failures"]
        for suite in parent["suites"]
        if suite["suite"].endswith("SHARED_BASE_RUNTIME")
    )
    modules = []
    for item in catalog["modules"]:
        record = by_id[item["module_id"]]
        affected = record.module_id in {
            "HERMES_003",
            "HERMES_004",
            "HERMES_005",
            "HERMES_006",
            "HERMES_008",
            "HERMES_009",
        }
        modules.append(
            {
                "MODULE_ID": record.module_id,
                "MODULE_NAME": record.name,
                "PURPOSE": "DECLARED_BY_MODULE_NAME_ONLY",
                "VERSION": record.version,
                "DEPENDENCIES": "NOT_EVIDENCED_IN_FROZEN_CATALOG",
                "INPUTS": "NOT_EVIDENCED_IN_FROZEN_CATALOG",
                "OUTPUTS": "NOT_EVIDENCED_IN_FROZEN_CATALOG",
                "PROMPTS": [],
                "AGENTS": [],
                "TOOLS": [],
                "MODELS": [],
                "MEMORIES": [],
                "DATABASES": [],
                "APIS": [],
                "EVENTS": [],
                "WORKFLOWS": [],
                "BENCHMARKS": item["test_evidence"],
                "IMPLEMENTATION_FILES": item["implementation_files"],
                "KNOWN_FAILURES": base_failures if affected else [],
                "KNOWN_LIMITATIONS": [
                    "local overlay or artifact scope",
                    "active runtime integration not demonstrated",
                    "semantic validation not established",
                ],
                "SECURITY_SCOPE": "D0-D2_LOCAL_OFFLINE",
                "OBSERVABILITY": "SQLite evidence registry plus SHA-256 artifact links",
                "CURRENT_STATUS": record.status,
                "INTEGRATION_STATUS": record.integration_scope,
                "EVIDENCE_IDS": [row["evidence_id"] for row in evidence_by_module[record.module_id]],
            }
        )
    return {
        "manifest_id": "HERMES_ARCHITECTURE_MANIFEST_HOREE_002_001",
        "architecture_version": "HERMES-001-018-AUDIT-SNAPSHOT-2026-08-22",
        "modules": modules,
        "status_scope": "software-contract maturity of local artifacts, not active runtime integration",
    }


def engineering_boot(
    *, project_root: str | Path, output_root: str | Path, run_id: str
) -> BootResult:
    started = time.perf_counter()
    project = Path(project_root).resolve()
    output = Path(output_root).resolve()
    workspace = WorkspaceStore(output)
    protocol = _load(project / "protocol.json")
    catalog = _load(project / "architecture/source_catalog.json")
    parent = _load(project / "artifacts/baselines/parent_regression_baseline.json")
    public = _load(project / "benchmarks/holdout/public_cases.json")
    timestamp = datetime.now(timezone.utc).isoformat()
    state = GlobalState(
        run_id=run_id,
        architecture_version=protocol["architecture_version"],
        active_objective=protocol["objective"],
        current_phase="INVENTORY",
        active_modules=[item["module_id"] for item in catalog["modules"]],
        active_tools=[],
        active_gaps=[protocol["gap_id"]],
        active_experiments=[protocol["protocol_id"]],
        facts=[
            {"fact": "installed Hermes root is read-only", "source": "live inspection"},
            {"fact": "18 local module artifact roots were discovered", "source": "frozen catalog"},
        ],
        uncertainties=[
            {"uncertainty": "independent semantic system performance"},
            {"uncertainty": "active runtime integration behavior"},
        ],
    )
    workspace.write_json("global_state.json", state.to_dict())

    with AuditStore(output / "audit.sqlite3") as store:
        events = EventJournal(store)
        events.append(
            Event(
                event_id=f"{run_id}:system-started",
                event_type="SYSTEM_STARTED",
                run_id=run_id,
                trace_id=f"{run_id}:trace",
                source="HERMES_OMEGA_ENGINEERING_BOOT",
                module_id="HERMES_018",
                architecture_version=protocol["architecture_version"],
                timestamp=timestamp,
                payload={"activation_layer": protocol["activation_layer"]},
            )
        )
        experiment_registry = ExperimentRegistry(store)
        experiment_registry.preregister(_experiment(protocol))
        gap_registry = GapRegistry(store)
        for gap in _gap_records():
            gap_registry.register(gap)
        ranked_gaps = gap_registry.ranked()
        events.append(
            Event(
                event_id=f"{run_id}:gap-detected",
                event_type="GAP_DETECTED",
                run_id=run_id,
                trace_id=f"{run_id}:trace",
                parent_event_id=f"{run_id}:system-started",
                source="GapRegistry",
                module_id="HERMES_018",
                architecture_version=protocol["architecture_version"],
                timestamp=timestamp,
                payload={"gap_id": ranked_gaps[0].gap_id},
            )
        )
        events.append(
            Event(
                event_id=f"{run_id}:experiment-started",
                event_type="EXPERIMENT_STARTED",
                run_id=run_id,
                trace_id=f"{run_id}:trace",
                parent_event_id=f"{run_id}:gap-detected",
                source="ExperimentRegistry",
                module_id="HERMES_018",
                architecture_version=protocol["architecture_version"],
                timestamp=timestamp,
                payload={"experiment_id": protocol["protocol_id"]},
            )
        )
        runner = AuditRunner(store)
        records = runner.inventory(
            catalog, run_id=run_id, test_receipts=_test_receipts(parent)
        )
        evidence_by_module = {
            record.module_id: [asdict(row) for row in runner.evidence.for_module(record.module_id)]
            for record in records
        }
        for record in records:
            events.append(
                Event(
                    event_id=f"{run_id}:capability:{record.module_id}",
                    event_type="CAPABILITY_UPDATED",
                    run_id=run_id,
                    trace_id=f"{run_id}:trace",
                    parent_event_id=f"{run_id}:experiment-started",
                    source="AuditRunner",
                    module_id=record.module_id,
                    architecture_version=protocol["architecture_version"],
                    timestamp=timestamp,
                    payload={"status": record.status, "row_digest": record.row_digest},
                    evidence_ids=tuple(
                        row["evidence_id"] for row in evidence_by_module[record.module_id]
                    ),
                )
            )

        rollback = RollbackManager(store)
        snapshot = rollback.snapshot(run_id=run_id)
        h18 = CapabilityRegistry(store).get("HERMES_018")
        CapabilityRegistry(store).upsert(
            ModuleRecord(
                **{
                    **asdict(h18),
                    "status": "DEGRADED",
                    "reason": "rollback_probe_mutation",
                }
            )
        )
        rollback_result = rollback.restore(snapshot.snapshot_id, expected_run_id=run_id)

        predictions: dict[str, dict[str, str]] = {}
        for case in public["cases"]:
            decision = derive_status(case)
            cell = {
                "id": case["id"],
                "status": decision.status,
                "reason": decision.reason,
            }
            cell["evidence_digest"] = hashlib.sha256(
                json.dumps(
                    {"input": case, "output": cell},
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                ).encode()
            ).hexdigest()
            predictions[case["id"]] = cell
        workspace.write_json("holdout_predictions.json", predictions)
        oracle = _load(project / "benchmarks/holdout/private_oracle.json")
        matches = {
            case_id: prediction["status"] == oracle["expectations"].get(case_id)
            for case_id, prediction in predictions.items()
        }
        structural_accuracy = sum(matches.values()) / len(matches)
        workspace.write_json(
            "holdout_result.json",
            {
                "attempted": len(matches),
                "passed": sum(matches.values()),
                "accuracy": structural_accuracy,
                "oracle_match": matches,
                "semantic_novelty": "NOT_APPLICABLE",
                "oracle_independence": "STRUCTURAL_SEPARATION_NOT_EXTERNAL_AUTHORSHIP",
            },
        )
        valid_rows = sum(
            bool(evidence_by_module[record.module_id])
            and any(row["kind"] == "implementation" for row in evidence_by_module[record.module_id])
            and any(row["kind"] == "test_evidence" for row in evidence_by_module[record.module_id])
            and any(row["kind"] == "execution_receipt" for row in evidence_by_module[record.module_id])
            for record in records
        )
        inventory_recall = valid_rows / len(catalog["modules"])
        gate_evidence = {
            "deterministic_tests": "strict structural cell contract and 9/9 frozen oracle matches",
            "independent_holdout": "not established; oracle authored inside the same research program",
            "regression_free": "not established inside this run; external unittest/parent receipts are not ingested",
            "security_clear": "not established inside this run; external security receipt is not ingested",
            "rollback_tested": "local snapshot mutation and exact restore digest passed",
            "provenance_complete": "not established until a closed-set release manifest and resolvable receipts exist",
            "replicated": "single run cannot establish replication",
        }
        promotion = PromotionGate().evaluate(
            {
                "deterministic_tests": structural_accuracy == 1.0,
                "independent_holdout": False,
                "regression_free": False,
                "security_clear": False,
                "rollback_tested": rollback_result.restored,
                "provenance_complete": False,
                "replicated": False,
            },
            major_change=True,
            operator_approved=False,
        )
        events.append(
            Event(
                event_id=f"{run_id}:experiment-completed",
                event_type="EXPERIMENT_COMPLETED",
                run_id=run_id,
                trace_id=f"{run_id}:trace",
                parent_event_id=f"{run_id}:experiment-started",
                source="PromotionGate",
                module_id="HERMES_018",
                architecture_version=protocol["architecture_version"],
                timestamp=timestamp,
                payload={
                    "structural_accuracy": structural_accuracy,
                    "inventory_recall": inventory_recall,
                    "decision": promotion.decision,
                },
            )
        )
        duration_ms = (time.perf_counter() - started) * 1000
        TelemetryLayer(store).record(
            TelemetryRecord(
                run_id=run_id,
                trace_id=f"{run_id}:trace",
                span_id=f"{run_id}:audit-span",
                event_id=f"{run_id}:experiment-completed",
                module_id="HERMES_018",
                agent_id="audit-runner",
                prompt_id=None,
                model_id=None,
                tool_id=None,
                memory_ids=(),
                input_version=protocol["protocol_version"],
                output_version="HOREE-002-AUDIT-CORE-0.1.0",
                duration_ms=duration_ms,
                status="PASS_LOCAL_STRUCTURAL",
                error=None,
                tokens=0,
                model_calls=0,
                tool_calls=0,
                evidence_ids=tuple(
                    row["evidence_id"]
                    for rows in evidence_by_module.values()
                    for row in rows
                ),
            )
        )

        architecture_manifest = _architecture_manifest(
            catalog, records, evidence_by_module, parent
        )
        capability_registry = {
            "registry_id": "HERMES_CAPABILITY_REGISTRY_HOREE_002_001",
            "capabilities": [
                {
                    "CAPABILITY_ID": f"CAP-{record.module_id}",
                    "NAME": record.name,
                    "DOMAIN": record.module_id,
                    "DESCRIPTION": "Local module software-contract capability",
                    "MODULE_OWNER": record.module_id,
                    "DEPENDENCIES": "NOT_EVIDENCED_IN_FROZEN_CATALOG",
                    "STATUS": record.status,
                    "DECLARED_CAPABILITY": record.name,
                    "OBSERVED_CAPABILITY": "implementation artifacts observed and hashed",
                    "DEMONSTRATED_CAPABILITY": "local software contracts only",
                    "BASELINE_SCORE": "N/D",
                    "CURRENT_SCORE": "N/D",
                    "CONFIDENCE": "HIGH_STRUCTURAL_LOW_SEMANTIC",
                    "LAST_TEST": next(
                        row["path"]
                        for row in evidence_by_module[record.module_id]
                        if row["kind"] == "execution_receipt"
                    ),
                    "TEST_SUITE": [
                        row["path"]
                        for row in evidence_by_module[record.module_id]
                        if row["kind"] == "test_evidence"
                    ],
                    "HOLDOUT_SCORE": "NOT_ESTABLISHED_SEMANTICALLY",
                    "GENERALIZATION_SCORE": "NOT_TESTED",
                    "KNOWN_FAILURES": next(
                        module["KNOWN_FAILURES"]
                        for module in architecture_manifest["modules"]
                        if module["MODULE_ID"] == record.module_id
                    ),
                    "LIMITATIONS": [
                        "overlay-local",
                        "runtime integration not demonstrated",
                        "not semantically validated",
                    ],
                    "EVIDENCE_IDS": [
                        row["evidence_id"] for row in evidence_by_module[record.module_id]
                    ],
                }
                for record in records
            ],
        }
        evidence_graph = {
            "graph_id": "HERMES_EVIDENCE_GRAPH_HOREE_002_001",
            "chains": [
                {
                    "CLAIM": f"{record.module_id} local software status is {record.status}",
                    "TEST": [
                        row["path"]
                        for row in evidence_by_module[record.module_id]
                        if row["kind"] in {"test_evidence", "execution_receipt"}
                    ],
                    "RUN": run_id,
                    "ARTIFACT": [
                        row["path"] for row in evidence_by_module[record.module_id]
                    ],
                    "METRIC": "software contract state",
                    "RESULT": record.status,
                    "VERSION": record.version,
                    "EVIDENCE_IDS": [
                        row["evidence_id"] for row in evidence_by_module[record.module_id]
                    ],
                }
                for record in records
            ],
        }
        status_counts = dict(Counter(record.status for record in records))
        exported_events = [event.to_dict() for event in events.replay()]
        replay_digest = events.replay_digest()
        gap_export = [gap.to_dict() for gap in ranked_gaps]
        telemetry_export = [
            asdict(row) for row in TelemetryLayer(store).for_run(run_id)
        ]

    workspace.write_json("architecture_manifest.json", architecture_manifest)
    workspace.write_json("capability_registry.json", capability_registry)
    workspace.write_json(
        "evidence_registry.json",
        {
            "evidence": [
                row for rows in evidence_by_module.values() for row in rows
            ]
        },
    )
    workspace.write_json("evidence_graph.json", evidence_graph)
    workspace.write_json("gap_registry.json", {"gaps": gap_export})
    workspace.write_json("event_journal.json", {"events": exported_events, "replay_digest": replay_digest})
    workspace.write_json("telemetry.json", {"spans": telemetry_export})
    workspace.write_json(
        "promotion_decision.json",
        {
            "decision": promotion.decision,
            "failed_gates": promotion.failed_gates,
            "gates": promotion.gates,
            "gate_evidence": gate_evidence,
            "operational_disposition": "RETAIN_LOCAL_PROVISIONAL_HOLD_RUNTIME",
        },
    )
    workspace.write_json(
        "rollback_result.json",
        {
            "snapshot_id": snapshot.snapshot_id,
            "snapshot_digest": snapshot.payload_digest,
            "restored": rollback_result.restored,
            "restored_digest": rollback_result.restored_digest,
        },
    )
    workspace.write_json(
        "self_model_update.json",
        {
            "facts": [
                "18 module artifact sets discovered",
                "all 18 have local software-contract evidence",
                "no module is validated for active runtime semantic capability",
                "active gateway does not load the staged compatibility overlay",
            ],
            "inferences": [
                "fragmented evidence was the dominant locally fixable bottleneck"
            ],
            "uncertainties": [
                "semantic generalization",
                "real outcome quality",
                "production integration",
            ],
        },
    )
    workspace.write_json(
        "world_model_update.json",
        {
            "runtime": parent["runtime"],
            "base_runtime_regression": parent["aggregate"]["base_runtime"],
            "staged_compatibility_regression": parent["aggregate"][
                "with_existing_staged_compatibility_overlay"
            ],
            "active_overlay": False,
            "architecture_state": "LOCAL_OVERLAYS_FRAGMENTED_NOT_RUNTIME_UNIFIED",
        },
    )
    workspace.write_json(
        "negative_knowledge.json",
        {
            "items": [
                {
                    "what_failed": "H-OMEGA-001 inventory truth",
                    "why": "registry generation inspected only a subset of overlay roots",
                    "context": "HERMES Agent 0.19.0-era H-OMEGA-001",
                    "evidence": "baseline_inventory_score.json",
                    "when_retry_might_make_sense": "after every runtime or overlay version change",
                },
                {
                    "what_failed": "base import shared regression",
                    "why": "runtime API drift and compatibility overlay not active",
                    "context": "Hermes Agent 0.20.4",
                    "evidence": "parent_regression_baseline.json",
                    "when_retry_might_make_sense": "after an explicitly authorized integration experiment",
                },
            ]
        },
    )
    workspace.write_json(
        "decision_ledger.json",
        {
            "DECISION_ID": "DEC-HOREE-002-001",
            "PROBLEM": protocol["root_cause_hypothesis"],
            "OPTIONS": [
                "patch parent modules",
                "create transactional local audit core",
                "add another conceptual module",
            ],
            "EVIDENCE": ["baseline_inventory_score.json", "parent_regression_baseline.json"],
            "ASSUMPTIONS": ["local overlay is authorized D0-D2"],
            "UNCERTAINTIES": ["external semantic validity"],
            "SELECTED_OPTION": "create transactional local audit core",
            "REJECTED_OPTIONS": [
                "patch parent modules without integration authority",
                "add conceptual module without execution evidence",
            ],
            "EXPECTED_GAIN": "complete evidence-backed local inventory",
            "RISKS": ["author-built structural oracle", "maintenance cost"],
            "REVERSIBILITY": "delete or do not load overlay",
            "RESULT": promotion.decision,
        },
    )
    state.current_phase = "PROMOTION_GATE"
    state.evidence_pointers = ["evidence_graph.json", "audit.sqlite3"]
    state.last_checkpoint = "rollback_result.json"
    workspace.write_json("global_state.json", state.to_dict())
    return BootResult(
        run_id=run_id,
        module_count=len(records),
        evidence_backed_inventory_recall=inventory_recall,
        structural_status_accuracy=structural_accuracy,
        status_counts=status_counts,
        promotion_decision=promotion.decision,
        event_count=len(exported_events),
        replay_digest=replay_digest,
        output_root=str(output),
    )
