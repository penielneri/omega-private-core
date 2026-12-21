# Security Policy

## Reporting a concern

Keep sensitive details out of public issues, pull requests and test logs. Use private vulnerability reporting on GitHub if enabled, or an established private channel with the maintainer. Share a minimal reproduction with synthetic data and the affected version. Never include a working credential or a copy of an operational database.

## Scope

Public review covers the versioned source and synthetic examples. The original private synchronization controls remain in place to keep host data out of this distribution. Historical receipts describe the repository at the time of each check.

## Controls

- The private sync helper requires `PUBLICATION_LOCK` and a verified private destination. It refuses public destinations. Use the [contribution process](CONTRIBUTING.md) for reviewed source changes.
- Secrets, credentials, private keys, high-entropy candidates, and credential assignments are scanned before staging and push.
- PII and private-memory scans are separate gates.
- Runtime databases, logs, caches, memory stores, and generated artifacts are excluded.
- External-effect scripts are review-gated and are not included in the initial source mirror.
- Health status is derived from executed dependency probes and is fail-closed for missing, degraded, or unknown dependencies.
- Local-memory writes are gated by validation state, reject instruction-like content, preserve contradiction signals, and deduplicate identical active records.
- `omega.safety.three_laws` is the local transversal action gate. Material integrated paths must submit a structured request; legacy write and high-impact authority strings fail closed.
- Risk levels, authority states, external-content trust, human override, and authorized shutdown are explicit and auditable. Audit-sink failure blocks the guarded action.
- Subagent, tool, memory, learning, MCP federation, mission/task, and side-effect boundaries re-evaluate the same safety layer; adapter-local checks remain defense in depth.
- Self-preservation is limited to checkpoint, backup, rollback, recovery, safe mode, dependency verification, audit preservation, resource release, and authorized shutdown. Replication, privilege escalation, hidden persistence, oversight/security disablement, and shutdown resistance are blocked.
- Git force-push is disabled by policy.
- The live OMEGA runtime is not modified by mirror construction.

## Findings

A confirmed secret, PII, private-memory record, public remote, failed test, or failed provenance check blocks commit/push. Reports contain redacted locations and categories, never secret values.

The Agent Shard Fabric and production-hardening candidates observed during this audit remain outside `main`: their structural tests passed, but canonical live integration and independent external evidence were not established. No fan-out or external authority is promoted by this release.

The Three Laws implementation is validated only at the OMEGA overlay boundary.
It does not establish enforcement over the installed Hermes process, every
inherited Hermes tool, live MCP transport, gateway, physical actuator, or
production outcome.

## Credential handling

Credentials are supplied by the environment or native GitHub credential helper. They are never stored in this repository, manifests, receipts, workflows, or logs. `.env.example` contains placeholders only.

## Incident response

Stop synchronization, preserve a redacted finding, rotate/revoke exposed credentials as appropriate, audit history, and repair the sanitized staging copy. Do not rely on deleting a later commit to erase a secret from Git history.
