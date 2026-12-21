# OMEGA Architecture

[Documentation](docs/README.md) · [First mission](docs/primeira-missao.md) · [Validation](docs/testes.md)

The Python implementation lives in [omega/runtime-core/src/omega](omega/runtime-core/src/omega/). The [source notes](docs/SOURCE_MIRROR.md) describe the original deployment context and historical paths.

## Runtime boundary

The discovered OMEGA implementation is a reversible Python standard-library/SQLite overlay. The installed Hermes runtime remains outside this repository. The mirror contains sanitized source, schemas, tests, generic integration code, and documentation only.

## Components

- **Kernel/state:** validated runtime states and transitions.
- **Persistence/events:** SQLite-backed state, event journal, operation idempotency, and checkpoints. Database contents are excluded from this mirror.
- **Orchestration:** mission/task DAG, task lifecycle, recovery, and resource accounting.
- **Adapters:** model, agent, memory, tool, workflow, cron, evaluation, notification, observability, federation, Agent Reach, and plugin metadata bridges.
- **Health:** executed probes cover runtime state, SQLite integrity, event persistence, workspace serialization, and registry persistence. Registration or configuration alone cannot produce a healthy result.
- **Memory safety:** the local adapter retains contradiction metadata and now makes identical active writes idempotent by content, provenance, and source. The private memory records themselves are never mirrored.
- **Security/effects:** safe mode and authority checks; external effects are bounded and not enabled by the core test suite.
- **Three Laws safety:** `omega.safety.three_laws` is a transversal local action gate for structured risk, authority, human override, authorized shutdown, and fail-closed external-content handling. It is composed by the OMEGA runtime and integrated at mission/task, agent, tool, memory, learning, MCP-boundary, and side-effect seams.
- **MCP boundary:** read-only Agent Reach MCP exposes bounded status, search, URL reading, and federation metadata; it does not install components or perform external writes.
- **Plugin boundary:** `hermes-omega` is a metadata-only observer/canary adapter with fail-closed local policies; raw user/assistant/tool content is not persisted.
- **GBrain boundary:** only integration code, schemas, and generic documentation are mirrored; real memory, embeddings, and operational records are excluded.
- **Audit-core experiment:** `experiments/audit-core` remains a separate, non-loading D0–D2 companion.

## Source-of-truth separation

```text
live Hermes runtime and operational state
                │  read-only / bounded boundary
                ▼
       sanitized OMEGA source mirror
```

The mirror is a recovery and development reference. It is not copied back into the live runtime automatically.

## Three Laws safety boundary

The Three Laws are implemented as an internal OMEGA policy function, not as an
agent or independent authority. `runtime.guard_action(ActionRequest)` is the
single local gate. It emits an `OMEGA_SAFETY_EVENT` before a caller may proceed;
if the audit sink rejects the event, the gate fails closed.

The layer has these explicit boundaries:

- Law 1 blocks or holds material harm, high uncertainty, privacy-sensitive,
  irreversible, and physical actions.
- Law 2 accepts only explicit authorized human control or bounded delegated
  authority; ambiguous/conflicting/unknown sources never become authorized.
- Law 3 allows checkpoint/backup/rollback/recovery and shutdown preparation,
  but never self-replication, hidden persistence, privilege escalation,
  security/oversight disablement, ownership changes, or shutdown resistance.
- Human override state can pause, stop, revoke tools/permissions, reduce scope,
  disable profiles, request rollback, and request safe shutdown. The override
  snapshot is persisted in `RuntimeState` and restored on runtime reopen; a
  malformed persisted snapshot fails closed during initialization.
- MCP content, tool output, memory, documents, and peer-agent messages remain
  untrusted context unless independently authorized; they are never policy
  authority.

Physical actuation remains blocked because the repository has no verified
human-presence, sensor-confidence, safe-zone, actuator-limit, hardware-interlock,
or emergency-stop boundary.

## 0.2.0 evolution boundary

### Before

Health returned a broad healthy result after a database connectivity check, and identical local-memory writes created additional active records.

### After

Health returns only an executed, allow-listed state assembled from dependency probes. Identical active local-memory writes return the existing record and emit a bounded deduplication event.

### Reason and impact

The change makes health and memory persistence evidence-bound and reduces duplicate state without changing the SQLite schema or requiring migration. The report shape is more structured; consumers must not assume the former `FAILED` status or an unbooted runtime is healthy.

### Compatibility and rollback

The change is compatible with existing database files and is reversible by restoring the previous `health.py` and `memory.py` source from the prior validated commit. The live Hermes installation was not changed. The staging-only Agent Shard Fabric candidate was independently exercised but is not part of this release.

## 0.3.0 evolution boundary

### Before

The overlay had separate safe-mode, legacy authority, adapter-local content,
checkpoint, and external-boundary controls. It lacked a common Three Laws
decision object, risk classifier, authority-conflict record, durable human
override, policy loader, and authorized-shutdown state machine.

### After

The runtime composes the loaded `omega.safety.three_laws` policy and rechecks
integrated mission/task, agent, model, tool, memory, learning, MCP-boundary,
notification, workflow, Agent Reach, evaluation, and side-effect operations.
Safety events and incidents are bounded and auditable; policy/audit failures
fail closed; override state is persisted; shutdown cannot auto-restart.

### Reason, impact, compatibility, rollback

The change closes authority and safety composition gaps without adding a second
scheduler, agent hierarchy, message bus, or database. It is source-compatible
for read-only/bounded local paths, intentionally rejects direct legacy write
authority calls, requires no SQLite migration, and rolls back to the 0.2.0
commit. Installed Hermes, live MCP/gateway paths, physical systems, and
production outcomes remain outside this mirror.
