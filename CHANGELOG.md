# Changelog

## [0.1.0] - 2026-08-29

### Added

- Sanitized source mirror of the discovered OMEGA runtime core, plugin boundary, read-only MCP integration, generic GBrain adapter, and audit-core experiment.
- Source inventory with file-level classification and SHA-256 provenance.
- Publication lock, secret/PII/private-memory scanning, evolution detection, reconciliation, guarded sync, version manifest, and sync receipt schema.
- Reproducible test and clean-clone workflow.

### Security

- Excluded credentials, secrets, personal data, private memory, runtime databases, logs, caches, and operational artifacts.
- GitHub repository is private; public visibility transitions are blocked by policy.

### Validation

- Initial canary validates sanitized staging, scans, versioning, private push, clean clone, and post-push tests.

### Known Limitations

- Unattended automatic synchronization is not activated in this boot.
- Semantic/external production capability claims remain unvalidated.
