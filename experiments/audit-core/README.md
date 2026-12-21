# HERMES OMEGA 2.0 — local audit-core boundary

This directory is a reversible D0–D2 companion experiment. It is not loaded by the Hermes runtime, gateway, profile, plugins, cron, or parent HERMES overlays.

## Reproducing the experiment

The [nine expected classifications](benchmarks/holdout/private_oracle.json) are published as synthetic regression examples. Their historical filename is retained to preserve the frozen input manifests. Use a fresh, independent set for an unseen evaluation.

The portable unit tests run as described in the [test guide](../../docs/testes.md). Reproducing the entire historical experiment also requires the external source roots below and the original `artifacts/baselines/parent_regression_baseline.json` file.

## Immutable parents

- `${HERMES_INSTALL_ROOT}` — read-only installed runtime
- `/opt/data/experiments/hck-001-20260811-01`
- `/opt/data/experiments/hams-001-20260811-01`
- `/opt/data/hrsiengine`
- `/opt/data/hmacn`, `/opt/data/hwmci`, `/opt/data/hgat`
- `/opt/data/aeros-01/hermes007_overlay`
- `/opt/data/hapeg-*`, `/opt/data/hpsfi-*`
- `/opt/data/hermes010_overlay` through `/opt/data/hermes018_overlay`

Only this directory may be written. Rollback is non-loading plus deletion of this directory or restoration of its local SQLite snapshot.
