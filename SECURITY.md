# Security Policy

## Controls

- `PUBLICATION_LOCK` is always true and remote visibility must be verified as private before sync.
- Secrets, credentials, private keys, high-entropy candidates, and credential assignments are scanned before staging and push.
- PII and private-memory scans are separate gates.
- Runtime databases, logs, caches, memory stores, and generated artifacts are excluded.
- External-effect scripts are review-gated and are not included in the initial source mirror.
- Health status is derived from executed dependency probes and is fail-closed for missing, degraded, or unknown dependencies.
- Local-memory writes are gated by validation state, reject instruction-like content, preserve contradiction signals, and deduplicate identical active records.
- Git force-push is disabled by policy.
- The live OMEGA runtime is not modified by mirror construction.

## Findings

A confirmed secret, PII, private-memory record, public remote, failed test, or failed provenance check blocks commit/push. Reports contain redacted locations and categories, never secret values.

The Agent Shard Fabric and production-hardening candidates observed during this audit remain outside `main`: their structural tests passed, but canonical live integration and independent external evidence were not established. No fan-out or external authority is promoted by this release.

## Credential handling

Credentials are supplied by the environment or native GitHub credential helper. They are never stored in this repository, manifests, receipts, workflows, or logs. `.env.example` contains placeholders only.

## Incident response

Stop synchronization, preserve a redacted finding, rotate/revoke exposed credentials as appropriate, audit history, and repair the sanitized staging copy. Do not rely on deleting a later commit to erase a secret from Git history.
