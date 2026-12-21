# HERMES Omega Runtime Core

> Historical layout from the original environment. In this repository, use the [current source](../../omega/runtime-core/src/omega/) and [test instructions](../../docs/testes.md).

HOREP-CORE-001 is a local, reversible Python standard-library overlay that provides the smallest executable runtime foundation for HERMES Omega.

## Scope

Implemented locally:

- SQLite persistence;
- global runtime state and validated state transitions;
- persistent event journal and idempotency by `event_id`/`operation_id`;
- global workspace;
- persistent registries;
- deterministic mission/task DAG;
- checkpoints and simulated crash recovery;
- safe mode and authority checks;
- resource measurement and health reporting;
- secret sanitization;
- Agent Reach capability bridge (bounded doctor/health/backend observation; no upstream installation or external writes);
- canonical read-only Agent Reach MCP at `integrations/agent_reach_mcp/`, exposed to the active Hermes profile through `omega-agent-reach`;
- read-only projection bridge from the `hermes-omega` plugin's bounded metadata state into a temporary/local Omega runtime.

The active integration is deliberately split at boundaries: Omega owns the implementation and evidence, the Hermes plugin owns lifecycle observation, and `${HERMES_HOME}/hermes-omega-plugin-state` owns operational plugin state outside the source tree.

The core overlay is not a replacement for the live Hermes process. The read-only MCP and observer plugin are active through their documented boundaries; the core test itself does not invoke model, Telegram, CRON, Phoenix, Temporal, or external writes.

## Historical commands for the original directory layout

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_*.py' -v
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 scripts/omega_core_e2e.py
```

## Decision

`TESTED_LOCAL_OVERLAY` / `PARTIAL` for HOREP Part 1. The runtime is executable and recoverable in its declared SQLite scope, but it is not production-integrated or externally validated.
