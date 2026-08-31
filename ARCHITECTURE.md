# OMEGA Architecture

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

## 0.2.0 evolution boundary

### Before

Health returned a broad healthy result after a database connectivity check, and identical local-memory writes created additional active records.

### After

Health returns only an executed, allow-listed state assembled from dependency probes. Identical active local-memory writes return the existing record and emit a bounded deduplication event.

### Reason and impact

The change makes health and memory persistence evidence-bound and reduces duplicate state without changing the SQLite schema or requiring migration. The report shape is more structured; consumers must not assume the former `FAILED` status or an unbooted runtime is healthy.

### Compatibility and rollback

The change is compatible with existing database files and is reversible by restoring the previous `health.py` and `memory.py` source from the prior validated commit. The live Hermes installation was not changed. The staging-only Agent Shard Fabric candidate was independently exercised but is not part of this release.
