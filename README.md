# OMEGA Private Core

Sanitized, versioned, reproducible private mirror of the OMEGA core architecture. This repository is **not** the live runtime and is never a substitute for `/opt/hermes` or local operational state.

## Status

- Mirror state: sanitized source baseline.
- Runtime source: the reversible Python/SQLite overlay represented by `omega/runtime-core`.
- Active boundaries: read-only Agent Reach MCP and bounded `hermes-omega` observer/plugin adapter.
- `main`: latest locally validated sanitized mirror only.
- Publication lock: enabled; no automation may change the GitHub repository to public.
- Automatic evolution sync: implemented as a guarded tool, not activated as an unattended scheduler in this boot.

## Layout

- `omega/runtime-core/` — sanitized OMEGA runtime core source.
- `agents/hermes_omega_plugin/` — sanitized plugin boundary and tests.
- `integrations/agent_reach_mcp/` — read-only MCP integration.
- `integrations/gbrain/` — generic integration code and schema only; live memory is excluded.
- `experiments/audit-core/` — separate OMEGA 2 audit-core experiment, not active runtime.
- `schemas/`, `docs/`, `tests/`, `scripts/` — contracts, architecture, controls, and verification.
- `OMEGA_SOURCE_INVENTORY.json` — discovery and classification ledger.
- `docs/evolution/EVOLUTION_LEDGER.jsonl` — append-only sanitized evolution records.

## Reproduce locally

```bash
uv run --with pytest pytest -q
PYTHONPATH=omega/runtime-core/src python3 -m unittest discover -s tests/runtime-core -p 'test_*.py' -v
PYTHONPATH=experiments/audit-core/src python3 -m unittest discover -s experiments/audit-core/tests -p 'test_*.py' -v
python3 scripts/secret_scan.py .
python3 scripts/pii_scan.py .
python3 scripts/private_memory_scan.py .
python3 scripts/reconcile.py --repo . --remote penielneri/omega-private-core
```

## Safe evolution flow

```text
change detected
→ baseline captured
→ tests and regression
→ secret/PII/private-memory scans
→ sanitized diff review
→ version + changelog
→ guarded private-remote sync
→ clean clone
→ post-push tests
→ sync receipt
```

Use `scripts/evolution_detector.py` to classify changes. Use `scripts/repo_sync.py` only after local validation and explicit operational authorization; it refuses public remotes, failed scans, dirty preconditions, or missing lock state. `--execute` is required for a push.

## What is excluded

Raw conversations, personal memories, live runtime state, SQLite/vector databases, logs, caches, credentials, private keys, operational artifacts, and unreviewed external-effect scripts are excluded or classified for review. See `PRIVACY.md` and the inventory.

## Limitations

This mirror proves a sanitized source snapshot and its tests. It does not prove production integration, semantic generalization, AGI/ASI capability, external effect safety beyond the listed gates, or continuous sync activation. Automatic sync remains `IMPLEMENTED_NOT_ACTIVE` until an explicitly authorized scheduler or event hook is installed and independently tested.
