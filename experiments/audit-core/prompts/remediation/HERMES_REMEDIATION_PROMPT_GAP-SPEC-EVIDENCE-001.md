PROMPT_ID: HERMES_REMEDIATION_PROMPT_GAP-SPEC-EVIDENCE-001
PARENT_GAP: GAP-SPEC-EVIDENCE-001
OBJECTIVE: Implement the smallest local transactional audit core that binds every HERMES 001–018 module claim to versioned implementation files, executed test receipts, SHA-256 evidence and fail-closed promotion state.
ROLE: OMEGA AUDIT LEAD + PLATFORM ENGINEER
INPUTS: protocol.json; architecture/source_catalog.json; parent_regression_baseline.json; evaluator_contract.json; frozen public fixtures.
TOOLS: Python 3 standard library; SQLite; unittest; local read-only source inspection; SHA-256.
CONSTRAINTS: D0–D2 only; write only under ${OMEGA_AUDIT_ROOT}; no provider, network, gateway, messaging, credentials, parent mutation, runtime activation or profile memory write; keep private oracle out of candidate calls.
PROCESS:
1. Verify frozen input hashes.
2. Capture the H-OMEGA-001 baseline without synthesizing missing evidence.
3. Use RED→GREEN tracer bullets for classification, event idempotency, registries, promotion, rollback, workspace, telemetry and CLI.
4. Inventory all 18 modules and recompute every artifact digest.
5. Materialize raw predictions before loading the private oracle.
6. Execute holdout, adversarial invariants, rollback, replication and parent regressions.
7. Emit an evidence graph and a conservative gate decision.
OUTPUT_SCHEMA: {run_id, architecture_manifest, capability_registry, gap_registry, evidence_registry, evidence_graph, event_journal, telemetry, rollback_result, promotion_decision, self_model_update, world_model_update, negative_knowledge}
SUCCESS_CRITERIA: 18/18 evidence-backed inventory rows; 9/9 structural oracle matches; 0 unsupported VALIDATED states; duplicate side effects 0; rollback exact; SQLite integrity ok; parent writes 0; candidate tests 100% pass.
FAILURE_CRITERIA: Any missing module, stale digest, oracle leakage, parent write, malformed gate coercion, unexpected file/symlink, failed rollback, critical security failure or false validation.
TESTS: unittest suite; red-team invariants; two-run replication; SQLite integrity_check; frozen-input sha256sum; runtime before/after hashes; closed-set final manifest.
NEXT_ACTION: Retain locally only if all structural gates pass; keep runtime promotion HOLD until independent semantic/outcome evidence and explicit operator authorization exist.
