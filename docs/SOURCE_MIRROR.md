# OMEGA mirror source notes

[Documentation](README.md) · [History](evolution/README.md) · [Architecture](../ARCHITECTURE.md)

The name `omega-private-core` is retained for compatibility with existing links. The versioned source can be tested independently. Dates, paths, historical schedules and integration states describe earlier observations of a separate deployment. They are not installation instructions.

The executable Python source is in [omega/runtime-core/src/omega](../omega/runtime-core/src/omega/). The smaller [source/runtime-core](../source/runtime-core/) directory preserves the original packaging notes. Follow the [tested commands](testes.md) from the repository root.

The source copy was created from the working tree of the discovered runtime overlay, not from the installed Hermes process. The original runtime remains outside this repository and was not modified.

The complete portable source classification is in `OMEGA_SOURCE_INVENTORY.json` (inventory v2). It records relative paths, file sizes, SHA-256 hashes, and redacted classifications without embedding host-absolute paths or private values. Runtime state, generated reports, and evolving sync metadata are outside this closed source set.
