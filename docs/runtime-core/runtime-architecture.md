# Runtime Architecture

## Boundary decision

The installed runtime is `${HERMES_INSTALL_ROOT}`. HOREP-CORE uses `${OMEGA_SOURCE_ROOT}` as a removable Omega overlay; it does not replace or mutate Hermes core. The active Hermes boundary is connected separately through the read-only MCP at `integrations/agent_reach_mcp/server.py` and the enabled `hermes-omega` observer plugin. Plugin state lives outside the source tree at `${HERMES_HOME}/hermes-omega-plugin-state`.

## Layers

```text
HERMESOmegaRuntime
├── RuntimeState + StateTransition table
├── EventBus → SQLite events/operations journal
├── GlobalWorkspace
├── PersistentRegistry × 8
├── OmegaOrchestrator → Mission/Task DAG tables
├── CheckpointManager → checkpoints table
├── RecoveryManager
├── ResourceManager
├── HealthManager
├── AgentReachCapabilityAdapter → bounded `agent-reach doctor --json` observation
├── OmegaFederatedComponentAdapter × 9 → metadata/gate registry for active MCPs/plugins
├── HermesOmegaPluginBridge → immutable, metadata-only projection from `${HERMES_HOME}/hermes-omega-plugin-state`
└── integrations/agent_reach_mcp → active read-only MCP (`status`, `read_url`, `search`, `federation_status`)
```

`HealthManager` executes and records bounded probes for runtime state, SQLite connectivity/integrity, persisted events, workspace serialization, and registry persistence. It reports only `HEALTHY`, `DEGRADED`, `UNAVAILABLE`, `RECOVERING`, or `UNKNOWN`; an unbooted or missing dependency is not silently promoted to healthy.

The overlay uses only Python stdlib and SQLite. The federated adapter registers the four active MCPs and three active plugins, plus two disabled rollback records, as native Hermes boundaries without copying their source, spawning them, or assuming their effects are safe. Agent Reach is referenced as an external pinned capability dependency; its upstream source is not vendored or modified. The active MCP process is lazy-loaded by Hermes and reports `omega.agent-reach.mcp` so the effective implementation root is auditable.

## State ownership

`runtime_state` stores the current global state. Missions and tasks have their own rows. Events are append-oriented and queryable. Checkpoints contain a sanitized runtime-state snapshot and mission/task snapshot. The plugin database is a different schema and different owner under `${HERMES_HOME}/hermes-omega-plugin-state`; `HermesOmegaPluginBridge` reads it immutably instead of opening it as an Omega core database.

The local memory adapter keeps contradiction metadata and treats an identical active `(content, provenance, source)` write as an idempotent replay. It emits only bounded metadata for the deduplication event; private memory content remains outside the mirror.

## Safety boundary

`SAFE_MODE` permits thought/read/research/simulation/draft/recommendation but rejects `REVERSIBLE_WRITE`, `EXTERNAL_WRITE`, and `HIGH_IMPACT_ACTION`. The core suite does not invoke external effects. The Omega federated catalog is metadata-only and exposes no external write scope. Its native components retain their own boundaries: n8n mutators are excluded from the selected Hermes tool surface; gbrain memory/model operations, email IMAP/SMTP, Raft wake/send, and any other external effect require their native authorization gates. The live MCP exposes bounded `status`, `read_url`, `search`, and `federation_status`, never installation or external writes. Omega does not install, configure, retrieve browser cookies, or propagate credential environment variables. The delegated upstream doctor may inspect its own local credential/configuration files according to its documented channel checks, without an external-write scope.
