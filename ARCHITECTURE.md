# OMEGA Architecture

## Runtime boundary

The discovered OMEGA implementation is a reversible Python standard-library/SQLite overlay. The installed Hermes runtime remains outside this repository. The mirror contains sanitized source, schemas, tests, generic integration code, and documentation only.

## Components

- **Kernel/state:** validated runtime states and transitions.
- **Persistence/events:** SQLite-backed state, event journal, operation idempotency, and checkpoints. Database contents are excluded from this mirror.
- **Orchestration:** mission/task DAG, task lifecycle, recovery, and resource accounting.
- **Adapters:** model, agent, memory, tool, workflow, cron, evaluation, notification, observability, federation, Agent Reach, and plugin metadata bridges.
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
