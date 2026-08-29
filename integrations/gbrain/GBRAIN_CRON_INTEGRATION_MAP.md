# GBRAIN_CRON_INTEGRATION_MAP — HGCMI-001

| HERMES component | GBrain interaction | Status |
|---|---|---|
| HCLCN 23 — Knowledge Consolidation | validated episode → `cron_memory_writer.py` → private page → `gbrain sync --no-pull --no-embed` | PROMPT BRIDGE CONFIGURED; scheduled write not yet observed |
| HCLCN 24 — Meta Learning | same route; proposals remain `PROPOSED_NOT_APPLIED` | PROMPT BRIDGE CONFIGURED; scheduled write not yet observed |
| HCLCN 25 — System Self-Audit | same route for validated operational findings only | PROMPT BRIDGE CONFIGURED; scheduled write not yet observed |
| HERMES_GBRAIN_DREAM | 02:00 script-only runner | ENABLED; returns `DEGRADED_SINGLE_WRITER` while MCP serve owns PGlite |
| HERMES_CRON_GBRAIN_HEALTH | 03:00 script-only health monitor | ENABLED; returns `DEGRADED`/`HEALTHY` explicitly |

## Write invariant

Cron jobs must not start `gbrain serve`, direct-open PGlite concurrently, or call direct CLI `remember/recall` while the shared MCP server is active. They create a validated episode and use the delegated sync path. `WRITTEN_AND_SYNCED` is the only write success.

## Scheduler safety

The existing HCLCN jobs remain twice weekly on Tuesday/Friday. Dream/health are outside the HCLCN window. No cron self-modifies its own schedule.
