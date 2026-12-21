# Governance

## Authority

The live runtime and this mirror have separate boundaries. Human authorization is required for repository visibility changes, external writes, runtime mutation, credential changes, and promotion of material evolutions.

## Public source and private operations

This distribution retains the original project history. A public source change does not deploy any component or authorize access to the live environment. Historical private sync receipts record the conditions at the time of validation. The private sync helper stays restricted to private destinations. Use the [contribution guide](CONTRIBUTING.md) for source updates.

## Promotion states

`DETECTED` → `PROPOSED` → `IMPLEMENTED` → `TESTING` → `VALIDATED` → `SANITIZING` → `READY_FOR_SYNC` → `COMMITTED` → `PUSHED` → `POST_PUSH_VALIDATED` → `CLOSED`.

`main` may represent only a validated sanitized mirror. Experimental changes belong in an `evolution/<EVOLUTION_ID>` or `experimental/<feature>` branch until gates pass.

## Independent review

The generator may prepare a change, but security/privacy scans and validation are separate gates. Atlas, Zoe, Iris, and Sentinela are role labels for discovery, build, verification, and security review; role labels do not create authority or prove an executed review.

## Rollback

Every material evolution records the previous version, commit, rollback commit, migration needs, and compatibility. Force-push is disabled by default. Remote conflicts require fetch, comparison, and reconciliation.

## Capability truth

`DEFINED` is not `IMPLEMENTED`; `IMPLEMENTED` is not `TESTED`; `TESTED` is not `VALIDATED`; local validation is not remote validation; a guarded sync script is not automatic sync.

The 0.2.0 promotion is limited to the portable overlay's executed health probes and local-memory deduplication. The Agent Shard Fabric and production-hardening staging candidates remain `IMPLEMENTED`/`TESTED` only within isolated structural fixtures and are not promoted as active or production capabilities.

The 0.3.0 candidate adds the internal Three Laws safety boundary. Its local
implementation is not an authority expansion: human identity verification,
live host tool mediation, physical control, and production promotion remain
explicit external gates.

## Three Laws governance boundary

The safety layer follows this priority order:

```text
system / safety / security
  > legal / governance / authorization
  > Three Laws safety layer
  > mission / user instruction
  > system self-preservation
```

Memory, MCP content, tool output, external documents, and peer-agent messages
are context, not authority. Conflicting requests produce an explicit conflict
object and escalate; no first-message, last-message, or majority rule applies.

An authorized human may pause, stop, resume, revoke a tool or permission,
reduce scope, disable a profile, request rollback, or request safe shutdown.
The shutdown protocol stops new material actions, preserves a safe checkpoint
when possible, records a minimum receipt, releases resources, and does not
restart or replicate. Self-improvement and learning may propose changes but
cannot change this policy, remove oversight, increase authority, or disable
shutdown without a new reviewed evolution.
