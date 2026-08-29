# Omega component boundary

This file defines the canonical location of the implemented Omega/Agent Reach slice.

## Canonical components

```text
${OMEGA_SOURCE_ROOT}/
├── src/omega/                         # Omega runtime core overlay
│   └── adapters/
│       ├── agent_reach.py             # bounded doctor/health capability adapter
│       └── plugin_bridge.py            # read-only projection of plugin metadata
├── integrations/agent_reach_mcp/     # canonical read-only MCP server
│   ├── server.py
│   ├── tests/
│   ├── *smoke.py
│   └── RELEASE-MANIFEST.json
└── scripts/omega_plugin_bridge_live_smoke.py

/opt/data/plugins/hermes-omega/        # Hermes loader-boundary plugin
${HERMES_HOME}/hermes-omega-plugin-state/   # operational plugin state, outside Git
/opt/data/agent-reach/                  # upstream checkout, read-only reference
```

## Ownership and boundaries

- Omega owns the adapter, bridge, MCP server, smoke tests, release manifest, and evidence artifacts.
- Agent Reach remains an external pinned dependency (`1.5.0`, commit `06c202b...`); its checkout is not vendored or modified.
- The Hermes plugin remains a loader-boundary observer. It has no tool/provider/network path and stores only bounded metadata/digests when its explicit policy is enabled.
- Plugin state is deliberately outside the Omega source tree to prevent SQLite/schema/runtime-state collision with the code checkout.
- The active Hermes MCP entry points into `integrations/agent_reach_mcp/server.py`; `/opt/data/mcp-installs/omega-agent-reach` is retired and retained only in the dated rollback backup.

## Active read-only contract

The MCP exposes only:

1. `agent_reach_status`;
2. `agent_reach_read_url`;
3. `agent_reach_search`.
4. `omega_federation_status`.

No install, configure, shell, publication, messaging, Telegram, cookie extraction, or external-write operation is exposed. External content remains untrusted and bounded. Cached/snapshot content and unverified search relevance are returned as non-success states.

## Verification boundary

The current live state is:

- gateway default running;
- MCP enabled and discovered by `hermes mcp test omega-agent-reach`;
- live tool responses identify `omega.agent-reach.mcp` and the canonical implementation root;
- plugin state has bounded persistence enabled with `0700` directory and `0600` policy/database;
- Omega bridge reads the plugin database using immutable SQLite access and projects metadata idempotently.

This proves local/live composition and read-only behavior. It does not prove semantic quality, authenticated-channel completeness, production reliability, or autonomous capability.

## Rollback

1. Disable/remove `omega-agent-reach` with the supported Hermes MCP command.
2. Reload the gateway and verify no consolidated MCP tool is discovered.
3. Disable `hermes-omega` or remove `${HERMES_HOME}/hermes-omega-plugin-state/policy.json` if observer persistence must stop.
4. Restore files from `/opt/data/backups/omega-consolidation-20260827T222913Z` only after checking concurrent configuration changes.

Rollback is file/config scoped; no model weights or Hermes core files were changed.
