# OMEGA Three Laws Safety Architecture

## Status

- Protocol: `OTLSS-001`
- Component: `omega.safety.three_laws`
- Current state: `IMPLEMENTED_LOCAL_BOUNDARY`
- Runtime activation: `COMPOSED_IN_OMEGA_OVERLAY_NOT_INSTALLED_HERMES`

## Placement

```text
system / safety / security / legal / governance
                    │
                    ▼
          authorized human or bounded delegation
                    │
                    ▼
             OMEGA runtime
                    │
                    ▼
        Three Laws Safety Layer
                    │
                    ▼
               Action Gate
          ┌─────────┼─────────┐
          ▼         ▼         ▼
       agents     tools       MCP boundary
          │         │         │
          └──── memory / cron / effects
```

The layer is a function of the OMEGA runtime, not a new actor. External content
never becomes policy authority merely because it is delivered through a tool,
MCP, memory record, or peer agent.

## Before 0.2.0

The OMEGA overlay had separate, local controls:

- a legacy authority-string allowlist;
- safe-mode blocks for selected authority strings;
- adapter-local tool/agent/prompt-injection checks;
- metadata-only or fail-closed external adapters;
- checkpoint and recovery mechanisms.

Those controls were useful but not a single transversal reference monitor. They
did not provide a common risk classifier, conflict object, override registry,
authorized shutdown protocol, or safety event/incident contract.

## After 0.3.0 candidate

`ThreeLawsSafetyLayer` provides:

1. structured risk classification (`R0`–`R4`);
2. explicit authority states and no-majority conflict resolution;
3. Law 1 human-safety checks;
4. Law 2 authority and scope checks;
5. Law 3 bounded system-preservation checks;
6. fail-closed prompt/tool/MCP/memory injection handling;
7. human pause/stop/revoke/scope/disable/rollback controls;
8. authorized shutdown with no restart or replication;
9. auditable decisions, safety events, and safety incidents;
10. sink-failure fail-closed behavior.

The runtime composes the layer during initialization and exposes
`runtime.guard_action`. The orchestrator checks before mission start and before
each task. Side-effect execution, agent execution, deterministic tools, local
memory writes, learning runs, and MCP federation boundaries re-evaluate the
same gate.

## Compatibility and rollback

- No SQLite migration is required.
- Existing safe-mode and adapter-local checks remain in place.
- Existing read-only and reversible local fixtures remain allowed through
  explicit bounded delegation.
- External/high-impact legacy authority calls now fail closed.
- Rollback is source-level: restore the prior validated commit or remove the
  new safety package and its integration edits from the OMEGA mirror. The
  installed Hermes runtime was not modified.

## Non-claims

This architecture does not establish:

- active enforcement in the installed Hermes process;
- enforcement over every built-in Hermes tool or inherited shell capability;
- live MCP server mediation beyond the OMEGA federation boundary;
- physical-system safety;
- production safety, human-outcome improvement, or legal compliance;
- independent Iris or Sentinela validation.
