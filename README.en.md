# OMEGA

[Português](README.md) · [Architecture](ARCHITECTURE.md) · [Version history](CHANGELOG.md) · [Security](SECURITY.md)

OMEGA coordinates multi-step work for AI agents. It records task results and authorization decisions in SQLite so that a caller can resume work after an interruption between steps. The core uses the Python standard library.

## Start locally

Use Python 3.11 through 3.13. From a fresh checkout, run the following command at the repository root.

```bash
PYTHONPATH=omega/runtime-core/src python3 -m omega --db omega-demo.sqlite3 --boot
```

The command creates a local demonstration database. Look for `READY` and `HEALTHY` in the returned JSON. The check inspects local state, SQLite integrity, the event journal, the workspace and registries. It needs no provider credentials or Hermes installation.

## Follow a mission

1. Define a mission, its tasks and their dependencies in [the orchestrator](omega/runtime-core/src/omega/orchestrator.py).
2. Supply one handler per task. OMEGA selects a ready task by priority and checks authorization before running it.
3. On success, OMEGA records the result and writes a checkpoint. The [recovery example](docs/primeira-missao.md) demonstrates reopening the same database after a controlled interruption.
4. Validate the actual outcome in your handler. Raise an error if a required check fails. The completion status alone only records that the workflow finished.

## Boundaries

| Area | Available here | What still depends on the host |
| --- | --- | --- |
| [Runtime](docs/runtime-core/runtime-architecture.md) | Events, local memory, checkpoints and resource counters | Distributed restarts and reconciliation of external actions |
| [Safety](docs/safety/THREE_LAWS_ARCHITECTURE.md) | Local action checks, pause, revocation and shutdown state | Human authentication and enforcement across host tools |
| [Hermes](agents/hermes_omega_plugin/README.md) | Metadata observer and opt-in test mission | Installed plugin, policies and live provider |
| [Agent Reach](integrations/agent_reach_mcp/README.md) | Read-only MCP endpoints | Network access and supported backends |
| [GBrain](integrations/gbrain/README.md) | Adapter, request format and historical tests | Memory store and retrieval quality |
| [Audit experiment](experiments/audit-core/README.md) | Evidence classification and local tests | External artifacts from the original 18 modules |

## Run checks

Use an isolated environment with pytest installed. Run each suite separately from the root.

```bash
python3 -m pytest -q
python3 -m pytest agents/hermes_omega_plugin/tests -q
python3 -m pytest experiments/audit-core/tests -q
python3 scripts/sanitize.py .
python3 scripts/version.py .
```

See [continuous integration](.github/workflows/quality.yml) and the [validation record](docs/evolution/receipts/SYNC_RECEIPT_OMEGA-EVO-20260901-001.json). A passing test suite covers the local implementation. Production behavior and autonomous improvement remain unverified.

## Project history

The repository retains its original name for link stability. Older [receipts](docs/evolution/README.md) describe a private source mirror. Operational databases, secrets and personal memories belong outside version control. The original private synchronization helper rejects public destinations. Submit reviewed changes through pull requests as described in [the contribution guide](CONTRIBUTING.md).
