# BE-02.03 M1 acceptance record

Owner acceptance: 2026-12-31, **local pure-contract qualification only**, at commit `2c7b4974b5787fd9da0f6ba62d11eb0f80d6f5e0` on `feat/be-02-knowledge-infrastructure`.

Owner independently reproduced:

- All **87 focused contract, embedding and isolation tests passed in 1.47 seconds**.
- Shared embedding-space identity with distinct document/query input fingerprints.
- All **27 embedding validation cases** collected and passed within the focused run; these are a subset of 87, not additional tests to sum.
- Branch inventory; only the previously existing untracked diagnostic file remained.

Implementation/agent evidence remains separately recorded in [003-m1-contracts.md](003-m1-contracts.md): 87 focused tests passed in 1.65 seconds; full Python run 797 passed / 11 explicit PostgreSQL gates skipped; isolated execution without service imports, network, filesystem writes or provider secrets; documented offline example executed. The owner's timing and independent run are recorded separately, not substituted for the implementation run.

## Accepted scope and retained limits

Accepted: strict immutable DTOs, explicit configuration, versioned domain-separated fingerprints, processor/provider protocols, offline deterministic mock embeddings and pure output/association/numeric/budget validation.

Acceptance does **not** qualify real embedding quality, database persistence, worker execution, existing ingestion routes, source extraction fidelity, production performance, real-provider behavior, publication/serving activation or tenant-authenticated worker security. Static limits are provisional configuration bounds, not measured production defaults. Actual cumulative resource enforcement and lease semantics remain deferred.

M1 canonical JSON generation does not itself provide duplicate-key rejection for incoming raw JSON; M2 must specify that admission boundary before persisting request/manifests. M1 stored float32 hashes preserve signed-zero bits; their relationship to pgvector read-back must be explicitly designed and tested. Neither requirement changes M1's accepted local scope retroactively.

BE-02.02 acceptance remains in [002-acceptance.md](002-acceptance.md). This record is documentation only; it changes no code, migrations, data or test expectations.

## Next authorization boundary

The owner authorized **M2 schema design and review only**; see [003-m2-schema-design.md](003-m2-schema-design.md). No M2 migration implementation/execution, M3–M9, provider calls, lifecycle/frontend changes, push, merge or deployment are authorized by this acceptance.
