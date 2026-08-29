# Harness development log

## Protocol 1.0.0 → 1.1.0 (before candidate implementation)

The first frozen protocol described one composite primary metric whose denominator mixed nine structurally labeled fixture cells with 18 real module inventory rows, but supplied expected status labels only for the nine fixture cells. This made the composite status-accuracy metric under-specified.

Correction: preserve `protocol-v1.0.0.json` and `frozen_inputs-v1.0.0.sha256`; split the primary endpoint into (a) structural status accuracy on the nine private-oracle cells and (b) module inventory recall on the 18 frozen catalog rows. No expected label, threshold, fixture, candidate output or observed candidate result was changed. The correction happened before candidate source existed.

## Protocol 1.1.0 → 1.2.0 (before candidate implementation)

The v1.1 metric names still lacked an executable formula for what counts as an evidence-backed module inventory row. Version 1.2 freezes `benchmarks/evaluator_contract.json`: a valid row must bind an exact module ID to existing, re-hashed implementation and evidence paths, explicit integration scope and an allowed status. Bare IDs and narrative health labels do not count. This formula was frozen before candidate source existed; all v1.1 artifacts are preserved.

## Baseline evaluator harness repair

Two pre-candidate evaluator attempts were `INVALID_HARNESS`: the helper-level `read_file` API returned a deduplication sentinel without a `content` field on repeated reads, and the first loader did not handle that contract. No baseline or candidate score was emitted. The harness was corrected to use direct local JSON reads inside the isolated evaluator process while retaining `write_file` for the artifact; the complete baseline was then recomputed. The invalid traces remain in the session tool transcript and are not counted as evidence.

## Candidate red-team repair

A post-implementation adversarial test found that `operator_approved="yes"` was truthy and could produce `PROMOTED` when all metric gates passed. The RED failure is preserved in the tool transcript. Only `PromotionGate` was patched to require strict booleans for `major_change` and `operator_approved`; the frozen protocol, fixtures, oracle and metrics were unchanged. The focused test and full suite passed, and complete BOOT/AUDIT runs were reissued as revision `002`; revision `001` remains preserved as pre-fix evidence.

## Candidate artifact-integrity repair

A second adversarial RED test showed that directory hashing excluded nested symlinks instead of rejecting the artifact. `artifact_sha256` was changed to enumerate and reject any nested symlink before hashing. No protocol, fixture, oracle or metric changed. The focused and full suites passed and complete BOOT/AUDIT runs were reissued as revision `003`; all earlier revisions remain preserved.

## Candidate digest-format repair

A third RED boundary test showed that `EvidenceRegistry` accepted any 64-character string as a SHA-256 digest. The registry now requires exactly 64 lowercase hexadecimal characters. The oracle and metrics were unchanged; focused/full tests passed and BOOT/AUDIT were reissued as revision `004`.

## Candidate event-integrity repair

A fourth RED boundary test modified a persisted event payload while leaving its stored digest unchanged; replay accepted it. `EventJournal.replay` now recomputes and verifies every event digest before returning data. Frozen inputs were unchanged; focused/full tests passed and BOOT/AUDIT were reissued as revision `005`.

## Independent-review remediation — revision 006

The independent review of revision 005 reproduced both CLI paths but invalidated the promotion instrument and identified latent integrity defects. Preserved RED tests then demonstrated: missing strict cell fields (`id`, `evidence_digest`), unresolvable/non-run-specific evidence receipts, duplicate `operation_id` acceptance, forged rollback snapshot IDs, and incidental `AttributeError` on malformed classifier members. Revision 006 fixes each boundary, changes run-local promotion evidence to conservative `false/NOT_ESTABLISHED` where the run cannot ingest an external receipt, corrects archived frozen manifests to point to their archived protocol files, and records baseline structural accuracy as `NOT_TESTED` rather than numeric zero. Frozen v1.2 fixtures/oracle/thresholds were not changed.

## Parent regression baseline

Fresh read-only local execution against Hermes Agent 0.20.4 exercised 234 tests on the base import path: 232 passed and two failed in `/opt/data/hrsiengine/tests/test_async_delegation_resources.py`. Repeating the 137-test shared suite with the pre-existing `/opt/data/hermes-core-overlay` pinned first in `PYTHONPATH` loaded the intended staged sources and passed 137/137. The live gateway/dashboard have no `PYTHONPATH`, so the staged compatibility overlay is not active there. Both results are preserved; no parent or runtime repair is applied in this cycle.
