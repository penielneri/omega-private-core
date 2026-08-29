# HERMES OMEGA runtime plugin

A bounded, metadata-only observer that promotes the tested OMEGA audit and observability slice through the real Hermes user-plugin boundary.

## Safety boundary

- registers only `post_llm_call`, `on_session_finalize`, and `on_session_reset`;
- never resolves the host LLM facade;
- never registers or dispatches tools;
- never sends messages or performs network calls;
- stores only hashes, character counts, bounded model/platform labels, plugin version, and process ID;
- never persists raw user or assistant text;
- local persistence is enabled only by `$HERMES_HOME/hermes-omega-runtime/policy.json`;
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

The plugin must also be allowlisted with:

```bash
hermes plugins enable hermes-omega --no-allow-tool-override
```

## Rollback

```bash
hermes plugins disable hermes-omega
```

Reload/restart the consuming Hermes process, verify the plugin inventory is disabled, then optionally archive the separate runtime-state directory.
