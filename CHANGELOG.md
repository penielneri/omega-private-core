# Changelog

## [0.2.0] - 2026-08-31

### Added

- Executed health probes for runtime state, SQLite integrity, event persistence, workspace serialization, and registry persistence.
- Idempotent local-memory writes keyed by active content, provenance, and source, with a bounded `MEMORY_DEDUPLICATED` event.

### Changed

- Health now returns only allow-listed evidence states and reports probe execution explicitly.
- Existing resource-health coverage now boots the runtime before asserting healthy state.

### Fixed

- Duplicate active local-memory writes no longer create redundant records.

### Security

- Preserved fail-closed instruction-like memory rejection and contradiction metadata while preventing duplicate active records.
- No live runtime state, private memory, credentials, databases, logs, caches, or staging-only shard-fabric code was promoted.

### Removed

- None.

### Deprecated

- The former broad, unexecuted health summary is no longer a valid capability claim.

### Validation

- Targeted RED/GREEN test for both promoted behaviors passed.
- Full clean-staging validation: core/control 51 passed, plugin 17 passed, audit-core 29 passed.
- Independent code review: PASS; non-blocking follow-up suggestions retained.
- Remote baseline at `400b4861b12073676da19c95543a989877c737ed`: 47 passed.
- Post-push clean clone and `post_push_validate.py`: PASS.
- Production, provider, semantic-quality, and live Hermes integration claims remain `HOLD_EXTERNAL_EVIDENCE`.

### Known Limitations

- The installed Hermes process and active plugin were not changed by this mirror update.
- Agent Shard Fabric structural fixtures were tested but rejected for promotion because canonical live integration was not validated.

## [0.1.3] - 2026-08-29

### Added

- Professional README portal with OMEGA architecture map, status, validation, security, privacy, and evolution sections.
- Original vector logo at `docs/assets/omega-logo.svg`.

### Changed

- Improved repository discoverability and safe reproduction instructions.

### Validation

- Documentation-only evolution; full test and scan gates are required before promotion.

## [0.1.2] - 2026-08-29

### Added

- Explicit semantics separating the validated evolution commit from the later sync bookkeeping commit.

### Validation

- Complete local and clean-clone gates passed.

## [0.1.1] - 2026-08-29

### Added

- Controlled evolution canary with versioned change set and post-push receipt contract.

### Changed

- Plugin tests no longer require the installed Hermes host package.
- Post-push validation covers core, plugin, audit-core, and privacy/security scans.

## [0.1.0] - 2026-08-29

### Added

- Sanitized source mirror of the discovered OMEGA runtime core, plugin boundary, read-only MCP integration, generic GBrain adapter, and audit-core experiment.
- Source inventory, publication lock, security scans, evolution detection, reconciliation, guarded sync, version manifest, and reproducible clone workflow.

### Security

- Excluded credentials, secrets, personal data, private memory, runtime databases, logs, caches, and operational artifacts.
