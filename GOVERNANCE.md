# Governance

## Authority

The live runtime and this mirror have separate boundaries. Human authorization is required for repository visibility changes, external writes, runtime mutation, credential changes, and promotion of material evolutions.

## Promotion states

`DETECTED` → `PROPOSED` → `IMPLEMENTED` → `TESTING` → `VALIDATED` → `SANITIZING` → `READY_FOR_SYNC` → `COMMITTED` → `PUSHED` → `POST_PUSH_VALIDATED` → `CLOSED`.

`main` may represent only a validated sanitized mirror. Experimental changes belong in an `evolution/<EVOLUTION_ID>` or `experimental/<feature>` branch until gates pass.

## Independent review

The generator may prepare a change, but security/privacy scans and validation are separate gates. Atlas, Zoe, Iris, and Sentinela are role labels for discovery, build, verification, and security review; role labels do not create authority or prove an executed review.

## Rollback

Every material evolution records the previous version, commit, rollback commit, migration needs, and compatibility. Force-push is disabled by default. Remote conflicts require fetch, comparison, and reconciliation.

## Capability truth

`DEFINED` is not `IMPLEMENTED`; `IMPLEMENTED` is not `TESTED`; `TESTED` is not `VALIDATED`; local validation is not remote validation; a guarded sync script is not automatic sync.

The 0.2.0 promotion is limited to the portable overlay's executed health probes and local-memory deduplication. The Agent Shard Fabric and production-hardening staging candidates remain `IMPLEMENTED`/`TESTED` only within isolated structural fixtures and are not promoted as active or production capabilities.
