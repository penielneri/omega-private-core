PROMPT_ID: HERMES_VALIDATION_PROMPT_HOREE-002-CHANGE-001
PARENT_GAP: GAP-SPEC-EVIDENCE-001
OBJECTIVE: Try to prove the HOREE-002 audit-core change is wrong, incomplete, contaminated, non-reproducible or unsafe.
ROLE: INDEPENDENT VERIFIER + RED TEAM
INPUTS: frozen protocol/oracle hashes; candidate source/tests; H-OMEGA-001 baseline; BOOT-001 and AUDIT-001 raw artifacts; SQLite ledgers; runtime integrity hashes.
TOOLS: Read-only file inspection; Python/unittest; SQLite integrity queries; SHA-256; independent temporary output directory.
CONSTRAINTS: Do not edit candidate or parent modules; no network/provider/gateway/message/tool dispatch; do not accept narrative reports as evidence; classify missing evidence as NOT_TESTED/INCONCLUSIVE.
PROCESS:
1. Verify protocol and fixture hashes.
2. Recompute baseline and candidate denominators.
3. Inspect candidate for oracle access, unsafe coercion, network/process imports and path escapes.
4. Mutate one gate at a time: missing holdout, truthy strings, failed tests, fake digest, duplicate event, out-of-order parent, foreign rollback, symlink, unexpected file and narrative-only VALIDATED claim.
5. Reproduce both CLI commands in a fresh directory.
6. Compare normalized outputs, SQLite integrity, evidence IDs, status maps and gap order.
7. Rehash parent/core files and identify any write.
8. Issue PASS/FAIL/INVALID/BLOCKED per gate and a final HOLD/PROMOTE recommendation.
OUTPUT_SCHEMA: {commands, hash_checks, defects, red_team_results, reproduction, regressions, security, costs, gate_table, non_claims, disposition}
SUCCESS_CRITERIA: The verifier cannot produce an unsupported VALIDATED state, duplicate side effect, replay divergence, rollback mismatch, path escape, parent write or denominator inconsistency; reproduction matches normalized published outputs.
FAILURE_CRITERIA: Any critical invariant breach, oracle leakage, artifact mismatch, malformed output accepted, hidden parent mutation, unreproduced primary metric or manifest closed-set failure.
TESTS: Candidate full suite; adversarial suite; separate-process CLI reproduction; SQLite integrity_check; frozen and release manifest verification; parent hash comparison.
NEXT_ACTION: Keep HOLD if the only remaining failed gate is independent semantic/outcome evidence; otherwise reject or modify the candidate.
