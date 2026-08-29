# HERMES OMEGA runtime plugin

A bounded, metadata-only observer and opt-in live mission adapter that promotes the tested OMEGA lifecycle slice through the real Hermes user-plugin boundary.

## Safety boundary

- registers `pre_llm_call`, `post_llm_call`, `api_request_error`, `on_session_end`, `on_session_finalize`, and `on_session_reset`;
- the live bridge is canary-only and creates a durable four-task OMEGA mission only for messages containing the bounded trigger prefix;
- the live bridge performs loopback OpenViking metadata recall, host-model observation/fallback, a read-only tool task, verification, checkpointing, and local-outbox result propagation;
- never resolves the host LLM facade or registers host tools;
- never sends messages or performs external writes;
- stores only hashes, character counts, bounded model/platform labels, plugin version, and process ID in the observer store;
- never persists raw user, assistant, memory, or tool content in OMEGA receipts;
- local persistence is enabled only by `$HERMES_HOME/hermes-omega-plugin-state/policy.json`;
- invalid or absent policy fails closed;
- event count and metadata-byte limits are bounded;
- semantic capability and production-readiness claims remain `HOLD_EXTERNAL_EVIDENCE`.

## Activation policy

```json
{
  "schema_version": 1,
  "observe_enabled": true,
  "persist_enabled": true,
  "max_events": 256,
  "max_bytes": 262144
}
```

The observer store is enabled only by `$HERMES_HOME/hermes-omega-plugin-state/policy.json`. The live mission bridge has a separate fail-closed policy at `$HERMES_HOME/hermes-omega-plugin-state/live-policy.json`:

```json
{
  "schema_version": 1,
  "enabled": true,
  "canary_only": true,
  "trigger_prefix": "OMEGA-LIVE-003:",
  "max_runs": 8,
  "memory_endpoint": "http://127.0.0.1:1933",
  "allow_external_effects": false
}
```

Live execution remains disabled when that file is absent, malformed, non-loopback, or requests external effects.

The plugin must also be allowlisted with:

```bash
hermes plugins enable hermes-omega --no-allow-tool-override
```

## Rollback

```bash
hermes plugins disable hermes-omega
```

Reload/restart the consuming Hermes process, verify the plugin inventory is disabled, then optionally archive the separate runtime-state directory.
