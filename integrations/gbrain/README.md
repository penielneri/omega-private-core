# HERMES_GBRAIN_MEMORY_GATEWAY

Reversible local overlay between HERMES cognitive modules and GBrain MEMORY_VERBS v1.

## Boundary

- Transport target: local GBrain MCP `serve --surface verbs`.
- Offline adapter path: `gateway.py` invokes `gbrain call <verb> <json>`.
- The adapter never edits Hermes core, model weights, user memory, credentials, or scheduler state.
- It fails closed with `GBRAIN_UNAVAILABLE` when PGlite is locked, the server is down, or a verb returns non-zero.

## Request contract

Every request carries `REQUEST_ID`, `AGENT_ID`, `MISSION_ID`, `QUERY`, `MEMORY_TYPE`, `SCOPE`, `TIME_RANGE`, `MAX_RESULTS`, `TOKEN_BUDGET`, and `REASON`. See `request.schema.json`.

## Response contract

Every response carries status, results, sources, confidence, freshness, contradictions, gaps, a context pack slot, duration, model-call count, token-cost slot, and an explicit error object when blocked.

## Usage

```bash
printf '%s\n' '{"REQUEST_ID":"demo-1","AGENT_ID":"HERMES_014","MISSION_ID":"gbrain-test","MEMORY_OPERATION":"RECALL","QUERY":"dark mode","MEMORY_TYPE":"semantic","SCOPE":"private","TIME_RANGE":null,"MAX_RESULTS":5,"TOKEN_BUDGET":1000,"REASON":"verification"}' \
  | python3 gateway.py
```

Use `--dry-run` for schema/dispatch validation without touching the brain.
