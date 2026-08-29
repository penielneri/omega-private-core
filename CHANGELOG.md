# Changelog

## [0.1.2] - 2026-08-29

### Added

- Explicit semantics separating the validated evolution commit from the later sync-receipt bookkeeping commit.

### Validation

- Re-runs the complete local and clean-clone gates after the audit clarification.

## [0.1.1] - 2026-08-29

### Added

- Controlled evolution canary with versioned change set and post-push receipt contract.

### Changed

- Plugin tests no longer require the installed Hermes host package.
- Post-push validation covers core, plugin, audit-core, and privacy/security scans.

### Security

- Publication remains locked to private visibility.

### Validation

- Local gates passed; remote CI and clean-clone post-push validation are recorded by the evolution receipt.

### Known Limitations

- Unattended automatic synchronization is not activated.
- Semantic/external production capability claims remain `HOLD_EXTERNAL_EVIDENCE`.

## [0.1.0] - 2026-08-29

### Added

- Sanitized source mirror of the discovered OMEGA runtime core, plugin boundary, read-only MCP integration, generic GBrain adapter, and audit-core experiment.
- Source inventory with file-level classification and SHA-256 provenance.
- Publication lock, secret/PII/private-memory scanning, evolution detection, reconciliation, guarded sync, version manifest, and sync receipt schema.
- Reproducible test and clean-clone workflow.

### Security

- Excluded credentials, secrets, personal data, private memory, runtime databases, logs, caches, and operational artifacts.

### Validation

- Initial canary validates sanitized staging, scans, versioning, private push, clean clone, and post-push tests.

### Known Limitations

- Unattended automatic synchronization is not activated.
- Semantic and production claims remain `HOLD_EXTERNAL_EVIDENCE`.
