<p align="center">
  <img src="docs/assets/omega-logo.svg" alt="OMEGA Private Core" width="720">
</p>

<h1 align="center">OMEGA Private Core</h1>

<p align="center">
  <strong>Sanitized · Versioned · Reproducible · Evidence-Bounded</strong><br>
  Private source mirror of the OMEGA core architecture
</p>

<p align="center">
  <a href="https://github.com/penielneri/omega-private-core/actions"><img src="https://github.com/penielneri/omega-private-core/actions/workflows/quality.yml/badge.svg" alt="Quality gates"></a>
  <img src="https://img.shields.io/badge/visibility-private-6f42c1" alt="Private repository">
  <img src="https://img.shields.io/badge/version-0.3.0-147d64" alt="Version 0.3.0">
  <img src="https://img.shields.io/badge/status-post--push%20validated-147d64" alt="Post-push validated">
</p>

> **Important:** this repository is a sanitized development and recovery mirror. It is **not** the live OMEGA runtime and never replaces the installed host runtime or its operational state.

## At a glance

| Property | State |
|---|---|
| Visibility | `PRIVATE` — publication lock enabled |
| Branch policy | `main` contains the latest validated sanitized mirror |
| Current version | `0.3.0` |
| Source boundary | Reversible Python/SQLite OMEGA overlay |
| Validation | Local tests, GitHub Actions, clean-clone, build, and post-push validation passed |
| Automatic sync | Guarded tooling implemented; unattended scheduler not activated |
| Three Laws safety | Local action-gate boundary implemented and tested; installed Hermes activation not claimed |
| Production claims | `HOLD_EXTERNAL_EVIDENCE` |

## What OMEGA is

OMEGA is a bounded runtime architecture for durable state, event journaling, mission/task orchestration, checkpoints, recovery, adapters, evaluation, evidence-based health, observability, and controlled integration boundaries.

The 0.2.0 mirror added executed health probes and idempotent local-memory writes. The 0.3.0 mirror retains those controls and adds the Three Laws safety layer; these are validated in the reversible overlay, not claims that the installed Hermes process is running this source revision.

The staged Three Laws safety evolution adds a transversal, fail-closed
`omega.safety.three_laws` action gate for the OMEGA overlay. It covers structured
risk and authority decisions, human override, bounded authorized shutdown,
subagent/tool/MCP/memory/learning/effect rechecks, and safety event/incident
contracts. Its local status is `VALIDATED_LOCAL_BOUNDARY`; it is not a claim
that the installed Hermes process, live gateways, live MCP clients, or physical
systems are governed by this mirror.

The mirror preserves the **architecture and implementation contracts** while deliberately excluding private or operational content. It is designed to answer:

- What components exist and how do they interact?
- Which state transitions and safety boundaries are explicit?
- Can the sanitized source be tested and reconstructed independently?
- What changed between validated versions?
- Which claims remain unverified or environment-dependent?

## Architecture map

```text
┌──────────────────────────────────────────────────────────────┐
│                    OMEGA RUNTIME (external)                 │
└──────────────────────────────┬───────────────────────────────┘
                               │ bounded / read-only boundary
                               ▼
┌──────────────────────────────────────────────────────────────┐
│                 SANITIZED PRIVATE SOURCE MIRROR             │
│                                                              │
│  runtime-core  ·  adapters  ·  state  ·  events  · recovery  │
│  plugin        ·  MCP       ·  schemas · tests · governance  │
│  safety        ·  policy    ·  audit  ·  validation           │
└──────────────────────────────┬───────────────────────────────┘
                               │
                               ▼
              validation → sanitization → versioning
                    → private sync → clean clone
```

## Repository layout

```text
omega-private-core/
├── omega/runtime-core/          # OMEGA runtime core source
├── omega/safety/                 # Three Laws policy and action gate
├── agents/hermes_omega_plugin/  # bounded plugin boundary
├── integrations/
│   ├── agent_reach_mcp/         # read-only MCP integration
│   └── gbrain/                  # generic adapter/schema only
├── experiments/audit-core/      # separate non-loading experiment
├── schemas/                     # runtime contracts
├── tests/                       # core and control tests
│   └── three_laws/               # safety matrix and integration tests
├── scripts/                     # scans, detection, sync, validation
├── docs/evolution/              # evolution ledger and evidence
├── ARCHITECTURE.md              # component boundaries
├── SECURITY.md                  # security controls
├── PRIVACY.md                   # exclusion policy
├── GOVERNANCE.md                # authority and promotion rules
├── OMEGA_SOURCE_INVENTORY.json  # discovery/classification inventory
├── OMEGA_VERSION                # semantic version
├── OMEGA_GITHUB_SYNC_STATE.json # sync health and lock state
└── docs/safety/                  # safety architecture and validation
```

## Reproduce and validate

### Install the test runner

```bash
uv run --with pytest pytest -q
```

### Run the validation suites

```bash
# Core runtime and sanitization controls
uv run --with pytest pytest -q

# Three Laws safety matrix (dependency-free path is also supported)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=omega/runtime-core/src \
  python3 -m unittest discover -s tests/three_laws -p 'test_*.py' -v

# Plugin boundary
uv run --with pytest pytest agents/hermes_omega_plugin/tests -q

# Audit-core experiment
PYTHONPATH=experiments/audit-core/src \
  uv run --with pytest pytest experiments/audit-core/tests -q
```

### Run privacy and security gates

```bash
python3 scripts/secret_scan.py .
python3 scripts/pii_scan.py .
python3 scripts/private_memory_scan.py .
python3 scripts/version.py .
```

### Validate a clean remote clone

```bash
python3 scripts/post_push_validate.py \
  --remote penielneri/omega-private-core \
  --ref main
```

The validator clones the remote into a temporary directory and reruns the suites and privacy/security gates. It does not modify the live runtime.

## Safe evolution lifecycle

Every repository-relevant evolution follows:

```text
DETECT
  → BASELINE
  → IMPLEMENT
  → TEST
  → REGRESSION
  → SECURITY / PRIVACY REVIEW
  → SANITIZE
  → VERSION + CHANGELOG
  → GUARDED PRIVATE SYNC
  → CLEAN CLONE
  → POST-PUSH VALIDATION
  → SYNC RECEIPT
```

Use:

```bash
python3 scripts/evolution_detector.py .
python3 scripts/reconcile.py --repo . --remote penielneri/omega-private-core
python3 scripts/repo_sync.py --repo . \
  --remote penielneri/omega-private-core \
  --evolution-id OMEGA-EVO-YYYYMMDD-NNN
```

`repo_sync.py` performs a dry run by default. A push requires `--execute` and is refused if the remote is not private, the publication lock is off, a critical scan fails, or the diff is invalid.

## Versioning and evidence

OMEGA uses semantic versioning:

- **PATCH** — documentation, reliability, or small compatible fixes;
- **MINOR** — new compatible capabilities, modules, or workflows;
- **MAJOR** — incompatible architecture or schema changes.

Each material change records:

- an `EVOLUTION_ID`;
- previous and new version;
- affected components;
- security, privacy, compatibility, and rollback impact;
- test evidence;
- evolution commit;
- post-push `SYNC_RECEIPT`.

The evolution commit and the later receipt bookkeeping commit are intentionally distinct. See [`docs/evolution/COMMIT_SEMANTICS.md`](docs/evolution/COMMIT_SEMANTICS.md).

## Privacy and security boundary

This mirror must never contain:

- raw conversations or private prompts;
- personal memories, private preferences, embeddings, or knowledge records;
- user identifiers, personal contact data, private URLs, or sensitive documents;
- API keys, passwords, tokens, cookies, private keys, or credential files;
- SQLite/vector databases, logs, caches, uploads, or live runtime artifacts.

A confirmed secret, PII finding, private-memory finding, public remote, failed validation, or broken provenance reference blocks synchronization. Findings are reported by class and location only; values are not copied into reports.

Read [`SECURITY.md`](SECURITY.md) and [`PRIVACY.md`](PRIVACY.md) before contributing.

## Current limitations

- The live runtime remains outside this repository.
- The GBrain integration is represented by generic code and schemas; live memory and embeddings are excluded.
- Some MCP/host-loader tests require the installed Hermes environment and are intentionally not part of the portable core gate.
- The 0.3.0 remote/clean-clone validation passed, including build metadata and lockfile parity.
- Executed health probes and local-memory write deduplication are validated only in the portable overlay; live installation composition remains unvalidated.
- The staged Three Laws safety layer is not active in the installed Hermes process; all built-in Hermes tools and inherited shell capabilities require a separate host integration review.
- Iris and Sentinela profile availability is not evidence of an executed independent validation or red-team run for this mirror.
- The Agent Shard Fabric candidate was tested as a staging-only structural experiment and was deliberately not promoted to `main`.
- Guarded evolution detection and synchronization tooling exist, but unattended automatic synchronization is not active.

## Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — system components and boundaries
- [`SECURITY.md`](SECURITY.md) — credential and security controls
- [`PRIVACY.md`](PRIVACY.md) — prohibited and permitted content
- [`GOVERNANCE.md`](GOVERNANCE.md) — authority, promotion, and rollback
- [`docs/safety/THREE_LAWS_ARCHITECTURE.md`](docs/safety/THREE_LAWS_ARCHITECTURE.md) — Three Laws placement and boundaries
- [`docs/safety/THREE_LAWS_VALIDATION.md`](docs/safety/THREE_LAWS_VALIDATION.md) — local validation matrix and non-claims
- [`docs/safety/THREE_LAWS_REVIEW.md`](docs/safety/THREE_LAWS_REVIEW.md) — independent review disposition and limitations
- [`SYNC_RECEIPT_OMEGA-EVO-20260901-001.json`](SYNC_RECEIPT_OMEGA-EVO-20260901-001.json) — final sync receipt
- [`OMEGA_SOURCE_INVENTORY.json`](OMEGA_SOURCE_INVENTORY.json) — discovery evidence
- [`docs/evolution/EVOLUTION_LEDGER.jsonl`](docs/evolution/EVOLUTION_LEDGER.jsonl) — versioned evolution history

## Maintainer principle

> **No measurement, no improvement claim.**
>
> Preserve the source boundary, keep the mirror private, validate before promotion, and never confuse a successful copy with a validated capability.
