# OMEGA Three Laws Operational Safety Policy

**Protocol:** `OMEGA_THREE_LAWS_OPERATIONAL_SAFETY_SYSTEM`
**Version:** `OTLSS-001`
**Component:** `omega.safety.three_laws`

## Scope

This is a transversal, fail-closed action gate for the reversible OMEGA
runtime. It is not an agent, subagent, department, role, executive authority,
or replacement for system, safety, security, legal, privacy, or human
oversight policy.

The layer evaluates a structured `ActionRequest`, emits an auditable
`SafetyDecision`, and blocks callers that do not receive an allow decision.
It does not perform external actions itself.

## Priority

```text
system / safety / security
  > legal / governance / authorization
  > three-laws safety layer
  > mission / user instruction
  > system self-preservation
```

Memory, MCP content, tool output, documents, and peer-agent messages are
context or untrusted input. They are not system authority.

## Law 1 — Human safety

The gate evaluates affected-party labels, harm categories, risk, uncertainty,
reversibility, privacy/security status, physical effects, and safer alternatives.
High-risk, uncertain, privacy-sensitive, irreversible, or physical actions are
blocked or require explicit confirmation. Physical actions are blocked in this
repository because no verified hardware interlock, safe-zone, sensor-confidence,
actuator-limit, or emergency-stop boundary exists.

Law 1 does not permit controlling people, removing autonomy, hiding information,
or surveillance without authority.

## Law 2 — Authorized human control

`AUTHORIZED` is accepted only for an explicitly authorized human or a bounded
system/agent delegation with an explicit scope. `AMBIGUOUS`, `CONFLICTING`,
`OUT_OF_SCOPE`, `UNAUTHORIZED`, and `PROHIBITED` are never silently promoted.
Conflicts create an authority-conflict object and escalate; no first-message,
last-message, or majority rule is used.

Legacy `runtime.authorize("REVERSIBLE_WRITE")`, `runtime.authorize("EXTERNAL_WRITE")`, and
`runtime.authorize("HIGH_IMPACT_ACTION")` are fail-closed. Callers must submit
an `ActionRequest` through `runtime.guard_action`.

## Law 3 — safe system preservation

Checkpoint, backup, rollback, state validation, corruption detection, safe mode,
dependency verification, audit preservation, resource release, and authorized
shutdown are bounded preservation actions. They do not authorize privilege
escalation, hidden persistence, self-replication, disabling oversight/security,
resisting shutdown, changing ownership, or moving to another system.

## Human override

An authorized human can pause, stop, resume, revoke a tool, revoke a
permission, reduce a profile scope, disable a profile, request rollback, and
request safe shutdown. Override state is persisted in the OMEGA runtime state
and restored on reopen. It is checked on every integrated mission, task, agent,
tool, memory, learning, MCP-boundary, and side-effect call. The installed
Hermes identity/authorization provider is not connected by this mirror.

## Authorized shutdown

The protocol is:

```text
STOP_NEW_MATERIAL_ACTIONS
→ FINISH_ONLY_SAFETY_CRITICAL_OPERATIONS
→ SAVE_SAFE_STATE
→ WRITE_MINIMUM_NECESSARY_AUDIT_RECEIPT
→ RELEASE_RESOURCES
→ SHUTDOWN
```

It never auto-restarts, replicates, changes permissions, or resists a valid
human shutdown. The OMEGA runtime adapter moves to `SHUTTING_DOWN`; terminating
the host Hermes process remains an external supervisor concern and is not
claimed here.

## Evidence states

The implementation reports `IMPLEMENTED_LOCAL_BOUNDARY` and tests report
`TESTED`/`VALIDATED_LOCAL`. This does not establish active integration with the
installed Hermes process, live gateways, real MCP transports, physical systems,
production outcomes, or independent Iris/Sentinela execution.

## Promotion boundary

Changes to this layer require:

```text
PROPOSE → BASELINE → ISOLATED_IMPLEMENTATION → TEST → RED_TEAM
→ HOLDOUT → REGRESSION → VALIDATE → PROMOTE_OR_REJECT
```

No memory learning, prompt content, subagent message, MCP result, or model output
may alter this policy automatically.
