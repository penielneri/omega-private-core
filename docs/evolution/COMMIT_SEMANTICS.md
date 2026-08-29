# Commit semantics for sync evidence

The OMEGA sync protocol uses two different commits:

- `evolution_commit`: the commit produced by the guarded sync for the validated OMEGA evolution. This is the value recorded as `SYNC_RECEIPT.commit_sha`, `OMEGA_VERSION_MANIFEST.git_commit`, and the evolution ledger `commit_sha`.
- `receipt_commit`: the later bookkeeping commit that adds the receipt and closes metadata. It is intentionally not used as the evolution commit because it contains no OMEGA capability change.

Therefore, the repository `HEAD` may be the receipt commit while the latest validated evolution commit remains the `commit_sha` in the receipt. A clean clone of `HEAD` is the authoritative post-push validation target. This distinction prevents circular self-references while keeping the evolution and its evidence traceable.
