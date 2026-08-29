# GBRAIN_ROLLBACK_PLAN — HGCMI-001

## Backups

- `BACKUP_ID`: `GBRAIN_PREINSTALL_20260824T215933Z`
- Archive: `/opt/data/backups/GBRAIN_PREINSTALL_20260824T215933Z.tar.gz`
- SHA-256: `8d48a120830068a63f3d02078dad981f63a3dc484898bc95a5fc07e0e71edb53`
- Scope: Hermes config, cron jobs, selected memory ledgers, reopenable `state.db` copy.
- Excluded: `.env`, `auth.json`, provider tokens, gateway credentials.

Additional GBrain path snapshots were created before path normalization and database-path repair under `/opt/data/backups/GBRAIN_PATH_PRENORMALIZATION_*.tar.gz` and `/opt/data/backups/GBRAIN_PRE_PATH_FIX_*.tar.gz`.

## Restore

1. Remove/disable the `gbrain` MCP entry with `hermes mcp remove gbrain` and stop only its stdio server.
2. Preserve the current GBrain directory before rollback.
3. Restore the desired backup archive to a temporary directory and verify SHA-256/manifest first.
4. Restore `/opt/data/config.yaml` and `/opt/data/cron/jobs.json` only if the integration change itself must be reverted.
5. Restore `state.db.sqlite3` only with Hermes stopped; run `hermes doctor` afterward.
6. For GBrain database rollback, restore the selected PGlite directory while no `gbrain serve` process owns its lock, then run `gbrain doctor --json` and `gbrain stats`.
7. Re-register MCP only after the restored brain passes schema/round-trip checks.

No destructive rollback has been applied. The current overlay is removable without changing HERMES core or model weights.
