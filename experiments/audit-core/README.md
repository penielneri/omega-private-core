# HERMES OMEGA 2.0 — local audit-core boundary

This directory is a reversible D0–D2 companion experiment. It is not loaded by the Hermes runtime, gateway, profile, plugins, cron, or parent HERMES overlays.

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
