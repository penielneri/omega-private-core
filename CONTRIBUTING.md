# Contributing to OMEGA Private Core

1. Discover the real runtime boundary before editing.
2. Work only in isolated staging or a branch named `evolution/<EVOLUTION_ID>`.
3. Never copy raw runtime state, private memory, conversations, logs, caches, credentials, or databases.
4. Add a RED test before new control behavior; then implement the smallest GREEN slice.
5. Run the full suite and all privacy/security scans.
6. Update `OMEGA_VERSION`, its manifest, the changelog, and the evolution ledger for material changes.
7. Use `scripts/repo_sync.py` only after validation; `--execute` is required to push.
8. Keep `main` as the latest validated sanitized mirror. Force-push is prohibited.

A guarded sync script is not proof that unattended automatic synchronization is active.
