# State Machine

Valid runtime states:

```text
BOOTING INITIALIZING READY OBSERVING RETRIEVING RESEARCHING LEARNING
REASONING PLANNING DECIDING EXECUTING VERIFYING CONSOLIDATING WAITING
DEGRADED RECOVERING BLOCKED SAFE_MODE FAILED SHUTTING_DOWN
```

The implementation also keeps `COMPLETED` as a non-transition target for explicit invalid-transition tests; mission completion is represented by the mission status while runtime returns to `READY`.

Key transitions:

```text
BOOTING → INITIALIZING → READY
READY → EXECUTING → VERIFYING → READY
EXECUTING → RECOVERING → READY
READY/BOOTING → SAFE_MODE
SAFE_MODE → RECOVERING/READY/SHUTTING_DOWN
FAILED/BLOCKED/DEGRADED → RECOVERING/SAFE_MODE/SHUTTING_DOWN
```

Unknown transitions raise `StateTransitionError`. Every accepted transition emits `STATE_CHANGED` and persists state in the same SQLite transaction as the event insert.
