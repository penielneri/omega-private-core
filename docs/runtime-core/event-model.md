# Event Model

Every event is an `EventEnvelope` with:

- `event_id`, `event_type`, `timestamp`;
- `run_id`, `trace_id`, optional `mission_id` and `task_id`;
- `source`, `module`, optional `operation_id`;
- sanitized `payload` and `metadata`;
- `architecture_version`.

The journal stores JSON payloads in SQLite. `event_id` is the primary key. `operation_id` is recorded in a separate uniqueness table; re-publishing the same operation returns false and does not create a second row.

Events can be queried by type/run and replayed in timestamp order. Secret-like keys and token-shaped strings are redacted before persistence.

The Agent Reach capability bridge emits `AGENT_REACH_DOCTOR_STARTED` and `AGENT_REACH_DOCTOR_COMPLETED`; the active plugin bridge projects source events as `HERMES_PLUGIN_REGISTERED` and `HERMES_TURN_OBSERVED`. These events contain bounded aggregate metadata/digests, not raw channel diagnostics, prompt text, or credentials. MCP responses carry `integration_id=omega.agent-reach.mcp` for effective-composition verification.

Minimum exercised event types include `SYSTEM_BOOT`, `SYSTEM_READY`, `STATE_CHANGED`, `MISSION_STARTED`, `TASK_STARTED`, `TASK_COMPLETED`, `CHECKPOINT_CREATED`, `RECOVERY_STARTED`, `RECOVERY_COMPLETED`, `MISSION_COMPLETED`, `TOOL_CALL`, and `SECURITY_ALERT`.
