# Recovery

Recovery is deliberately bounded:

1. A completed task persists before its checkpoint is created.
2. The checkpoint stores sanitized runtime and mission/task state.
3. A new process opens the same SQLite database.
4. `RecoveryManager.recover()` emits `RECOVERY_STARTED`, restores the checkpoint, marks the runtime `READY`, and emits `RECOVERY_COMPLETED`.
5. The orchestrator skips completed tasks and continues only dependency-ready tasks.

The E2E test simulates a crash after T1, restarts, restores, and completes T2/T3. This proves local SQLite recovery for the overlay. It does not prove process-supervisor restart, distributed durability, external side-effect reconciliation, or production crash semantics.
