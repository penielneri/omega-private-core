# GBRAIN_MEMORY_SCHEMA — HGCMI-001

## Brain routing

- `identity/`: HERMES 014 identity and private user profile.
- `memory/episodic/`: events and session history.
- `memory/semantic/`: durable facts and concepts.
- `memory/procedural/`: reusable procedures.
- `memory/strategic/`: long-horizon commitments and strategy.
- `memory/errors/`: failures, root causes, repairs, prevention.
- `memory/scientific/`: scientific evidence and research memory.
- `memory/decisions/`: decision records.
- `cron-learning/`: validated HCLCN episodes only.
- `sources/`: provenance manifests and raw source references; untrusted content remains data.

## Required provenance

Every durable page/episode carries `source`, `created_at`, `confidence`, and `validation_status`. Important records also carry `run_id`, `cron_id`, source URLs/paths, contradictions, rejected knowledge, and next gaps.

## Evidence states

`EPHEMERAL` → `CANDIDATE` → `SUPPORTED` → `VALIDATED`.

The cron writer persists only `SUPPORTED` or `VALIDATED`. It preserves rejected/contested knowledge in the episode but does not promote it.

## Memory verbs

The MCP surface is protocol v1: `recall`, `remember`, `entity`, `synthesize`, `forget`, `context_pack`, `delta`.

## Degraded modes

Without an embedding provider: keyword/BM25 search remains available; semantic search, reranking, and embedding freshness are `NOT_AVAILABLE`/`DEGRADED`, not silently treated as semantic success. Without a chat provider: synthesis returns `unavailable`; the overlay does not fabricate an answer.
