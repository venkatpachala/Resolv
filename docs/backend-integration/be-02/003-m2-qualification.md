# BE-02.03 M2 implementation and local qualification

Date: 2026-12-31. Branch: `feat/be-02-knowledge-infrastructure`.
Scope: M2 persistence/schema only. Owner review is pending. This report does not authorize M3–M9.

M1 acceptance and the proposed M2 design remain separately committed in `0e04ee5` ([M1 acceptance](003-m1-acceptance.md), [design](003-m2-schema-design.md)). BE-02.02 acceptance/qualification records remain separate and unchanged by M2. This report records implementation refinements and actual evidence; it does not rewrite the historical proposal.

## Implemented checkpoints

- M2-A `a082c85ab7dc077dcd30cf719fc59bd2eaad9bad`: bounded canonical persistence, request reconstruction and float32 codecs.
- M2-B `d37063f966ead0398027e9fdea687ae399f8358c`: six sidecar models, composite ownership and deferred relationships.
- M2-C `db4bc5dc7da52c79f4f39bfe47944b682c2ba2a6`: immutable evidence, authority guards and unconditional execution/readiness prohibitions.
- M2-D: additive migration 007, migration verification, final bounded-parser cases and SQLite/PostgreSQL qualification; see the local commit containing this report for its exact SHA.

## Migration and compatibility

`007_knowledge_processing_ownership` adds these tables:

| Table | Purpose |
| --- | --- |
| `knowledge_processing_requests` | Frozen M1 request, operational policy, canonical TEXT and reconstructed fingerprints. |
| `knowledge_processing_job_state` | Logical-job state mirror, cumulative budget caps/counters and current-attempt pointer. |
| `knowledge_processing_attempts` | Distinct attempt identity, immutable job/source/run/configuration/fence ownership and terminal metadata. |
| `knowledge_index_run_builds` | One run per attempt, frozen input/manifests, actual-count and completion metadata shape. |
| `knowledge_embedding_artifacts` | Authoritative little-endian float32 bytes/hash and pending read-back evidence. |
| `knowledge_processing_budget_reservations` | Future per-operation accounting ledger shape, without dispatch or accounting execution. |

The exact executable columns/types/CHECKs/FKs are in [knowledge_processing_models.py](../../../db/knowledge_processing_models.py); the ER diagram and rationale remain in the [approved design](003-m2-schema-design.md). Migration adds five unique candidate indexes to existing tables, plus sidecar indexes, deferred composite FKs, forced tenant RLS and 30 guards across six sidecars and four derived 006 tables. It changes no old rows or columns. No backfill, fabricated ownership, cleanup, source/publication-pointer change or historical migration edit occurs.

Fresh and upgrade DDL runs inside the migration runner transaction. PostgreSQL uses a transaction advisory lock; SQLite uses `BEGIN IMMEDIATE`. Revision targeting (`through_revision`) allows historical 006 tests to keep their original assertions while new tests qualify 007. It is not a downgrade operation: a database newer than the requested revision is rejected. ORM metadata includes current candidate indexes; the populated PostgreSQL upgrade test explicitly removes them before upgrade to reproduce historical 006.

Origin was fetched immediately before qualification: main moved from `b3983b0` to `e87a4d6`, with six frontend/console/browser-test files changed and no database changes. Migration 007 was absent across all 22 fetched origin refs. No upstream merge/rebase was performed. Recheck numbering and compatibility before any future integration or deployment.

## Authority and invariant boundaries

| Enforcement | Qualified scope |
| --- | --- |
| SQL PK/UQ/deferred FKs | Exact tenant/source/job/attempt/run/configuration associations, one run per attempt, current pointer generation/attempt identity and complete graph at commit. |
| SQL CHECKs | Required/null metadata shapes, bounded integers/text/JSON object sizes, digest syntax, vector byte lengths, structural retry/cancellation/terminal timestamps and row budget ceilings. |
| Guards | Immutable ownership/request/binary/manifest evidence, rejection of retrospective legacy adoption, owner-only PostgreSQL graph mutation, SQLite FK-on admission, closure/legacy immutability, disabled success/ready/completion/read-back verification/accounting/dispatch. |
| Pure codec | Bounded duplicate-aware raw JSON admission, exact canonical DTO reconstruction, fingerprint/typed-column matching, finite nonzero float32 preimages and exact-or-signed-zero-only read-back comparison. |
| Future services/migrations | Transactional lease authority/current-state consistency, authenticated tenant binding, aggregate ledger reconciliation, finalizer completeness/actual counts, normalized original-source provenance and purge/lifecycle coordination. |

Runtime grants are deliberately **SELECT-only** on all six sidecars, refining the design's preliminary SELECT/INSERT proposal in response to owner requirements. Runtime INSERT/UPDATE/DELETE/TRUNCATE/REFERENCES/TRIGGER are denied. Existing 006 grants are unchanged, but guards deny graph mutation by nonowners. Owner qualification fixtures may construct synthetic graphs only. They are not job repositories, workers or an execution path. PostgreSQL owner/superuser DDL can replace constraints/guards; M2 does not claim protection from a privileged schema administrator.

Current-attempt FKs prove matching identifiers and generations. They do not implement the complete bidirectional active-state invariant or lease/fence state machine. Those paths remain unavailable to runtime roles until later authority/grant review. Reservations have durable schema but do not reserve/charge budget counters in M2. Logical-job caps do not reset for retries; atomic aggregate enforcement remains future work.

Canonical SQL JSON checks do not reject duplicates, reproduce SHA256 preimages or validate full Pydantic semantics. Only trusted pure codecs do that. Owner-written SQL can bypass codec checks. No ordinary runtime write path exists; future persistence/claim/finalizer services must revalidate canonical records before use. Typed JSONB projections are not authoritative. The operational envelope uses `contract_version=1` (the proposal called this `schema_version`); accepted M1 fields, domains and fingerprints remain unchanged.

Tenant RLS was tested with missing context and two distinct contexts, using both an independently authenticated synthetic login and separately `SET LOCAL ROLE`. **This is context-scoped RLS, not authenticated tenant binding**: the test login can set its own tenant GUC. M3 must qualify the stronger authenticated identity-to-tenant restriction; these tests do not establish that a malicious login cannot select another tenant context.

## Qualification results

Commands run from the repository root with `uv run --frozen --no-sync`. All new PostgreSQL work used only owner-provisioned `resolv_be02_m2_fresh` and `resolv_be02_m2_upgrade` on local port 55432, PostgreSQL 18.7 / pgvector 0.8.1. Synthetic runtime password is supplied only by `BE02_M2_RUNTIME_PASSWORD`; no credential is stored in source or this report.

1. M1 regression:

   ```bash
   uv run --frozen --no-sync pytest tests/platform/test_knowledge_processing_contracts.py tests/platform/test_knowledge_processing_embeddings.py tests/platform/test_knowledge_processing_isolation.py -q
   ```

   **87 passed in 1.15s**, including offline isolation and the original M1 vector validation cases.

2. M2 pure/SQLite:

   ```bash
   uv run --frozen --no-sync pytest tests/platform/test_knowledge_processing_persistence_codec.py tests/platform/test_knowledge_processing_models.py tests/platform/test_knowledge_processing_guards.py tests/platform/test_knowledge_processing_migration.py -q
   ```

   **105 passed in 4.99s**. Includes escaped duplicate keys at every permitted object nesting depth; pre-`json.loads` byte/depth/node/string limits; Unicode UTF-8 bounds; canonical/fingerprint mismatch; relational cycles; incomplete-graph rollback; historical fence retention; legacy preservation; FK-off rejection; fresh/replay/concurrent SQLite migrations; immutable and premature-transition denial.

3. Initial PostgreSQL migration gates (requires newly provisioned empty databases):

   ```bash
   BE02_M2_PG=1 uv run --frozen --no-sync pytest tests/platform/test_knowledge_processing_postgres.py -q -k 'test_00 or test_01'
   ```

   Both gates **passed**: fresh injected rollback to no tables, two-connection serialization/replay, populated-006 upgrade, injected-upgrade rollback to six revisions, preserved legacy rows/vectors/source history, no fabricated sidecars and final seven-revision schema verification. These successful cases were part of the recorded 8-pass/1-failure run; the unrelated guard-drift test failure was corrected and passed separately. They were not rerun against now-populated databases.

   Initial qualification exposed a psycopg2 percent-placeholder bug in a verifier query; switching that query to SQLAlchemy `text` fixed it. The upgrade test resumed only the exact two-tenant seeded-006 fixture after this failure, checking ledger and fixture IDs; no database was dropped, recreated or cleared. A later drift test attempted ALTER while deferred trigger events were pending; forcing FK validation before the test DDL fixed the test. No guard was disabled outside its rolled-back savepoint.

4. Repeatable PostgreSQL cases on the qualified databases:

   ```bash
   # BE02_M2_RUNTIME_PASSWORD must already be supplied in the environment.
   BE02_M2_PG=1 uv run --frozen --no-sync pytest tests/platform/test_knowledge_processing_postgres.py -q -k 'not test_00 and not test_01'
   ```

   **8 passed, 2 deselected in 2.48s**. Together with the two migration gates, **all 10 M2 PostgreSQL cases passed**. These eight cover deferred ownership/FK rejection, uniqueness, three actual float32 read-back cases, independent TCP login, separate SET ROLE, readiness/accounting/success denial, guard drift and synthetic storage. New runtime fixture rows remain only in the fresh disposable database; upgrade retains its original synthetic legacy records.

   Independent TCP authentication verified both `current_user` and `session_user` equal `resolv_be02_m2_runtime`, NOSUPERUSER/NOBYPASSRLS, inability to switch to `venkat`, no public-schema CREATE, and no sidecar mutation grants. Separate SET ROLE used session user `venkat` and current user `d2c_test_app`. Neither substitutes for production runtime credentials/pooling or M3 authentication review.

5. Full Python regression:

   ```bash
   uv run --frozen --no-sync pytest -q
   ```

   **902 passed, 21 skipped in 49.94s**. The skips are 11 existing PostgreSQL opt-in cases and all 10 new M2 PostgreSQL cases (passed separately above).

   PostgreSQL opt-in gates are reported separately; existing lab/schema-test gates were left disabled to preserve those databases. Existing datetime deprecation warnings remain; no warning-free claim is made.

## Float32 evidence

Typed pgvector Python reads were bit-exact for all three tested vectors: mixed signed zeros, minimum subnormals, maximum finite float32, adjacent values around one and a large exactly representable integer. Text/JSON reads lost negative-zero signs in two cases; other components were exact.

For `(-0.,1.,2.,3.)`, original M1 hash is `726c3439241b91c21dd1f01097885bcbfbe74482d1a156a444ebdfe567733ae9`; text/JSON observed hash is `8741b26816795159abf0da399e56d2480c630246c3e4cab3ab245b7d979a2d57`. Only zero sign bits may differ under `f32-exact-or-signed-zero-v1`; any nonzero bit change or dimension change is rejected. Original BYTEA and hash are never replaced. Stored `readback_status` remains `pending`, even after successful qualification comparisons. This is storage evidence for these local versions, not a runtime finalizer or universal driver guarantee.

## Synthetic storage and provisional limits

A 1,000-chunk repeated-text fixture contains 64,000 raw text bytes. Its canonical chunk plan is **796,388 bytes** and embedding manifest **212,012 bytes**. One 1,536-dimensional authoritative binary is **6,144 bytes**, adding **6,144,000 bytes** of uncompressed binary payload per 1,000 vectors alongside vector storage. No payload is truncated.

Temporary PostgreSQL round-trips reproduced exact plan, manifest and authoritative bytes. For this highly repetitive fixture, `pg_column_size` reported plan 14,271 bytes, manifest 8,971, binary 94 and vector 6,148. These reflect local compression/storage choices; they are not complete heap/TOAST/index/WAL costs or a capacity forecast. Real varied embeddings/text will compress differently.

Provisional caps: request 65,536 bytes; policy 8,192; normalized artifact identity 16,384; chunk plan 64 MiB; embedding manifest 4 MiB; 5,000 items; 16,000 dimensions; parser depth 32, one million nodes and 512 KiB encoded string budget. Codec tests reject over-budget input before recursive JSON decoding; schema byte-length checks complement codec bounds. The 1,000-item synthetic qualification does not establish safe RSS, timeout, throughput, maximum-production-size or concurrency defaults. Measurement at scale remains required before worker enablement.

## Complete file inventory

Paths below are relative to the repository root. M1 acceptance/design documentation is in the separate documentation commit, not the implementation commits.

| File | Change |
| --- | --- |
| `controlplane/knowledge_processing/canonical.py` | New M2 domains, with existing M1 semantics intact. |
| `controlplane/knowledge_processing/persistence_codec.py` | Bounded duplicate-aware codec, operational policy, reconstruction, manifests, float32 bytes/hash comparison. |
| `db/knowledge_processing_models.py` | Six sidecars, candidate keys, deferred constraints and indexes. |
| `db/knowledge_processing_guards.py` | Owner-only graph mutation, immutable/legacy evidence and disabled execution states. |
| `db/migrations_v7.py` | Additive installation, RLS/grants and schema verification. |
| `db/migrate.py` | Register 007 and explicit historical revision targeting. |
| `db/models.py` | Register sidecar metadata and candidate indexes. |
| `tests/knowledge_processing_schema_fixtures.py` | Controlled synthetic owner graphs. |
| `tests/platform/test_knowledge_processing_persistence_codec.py` | Pure codec, nested duplicates, bounds, manifests and binary cases. |
| `tests/platform/test_knowledge_processing_models.py` | Relational/CHECK/deferred graph tests. |
| `tests/platform/test_knowledge_processing_guards.py` | Immutable/disabled authority-path tests. |
| `tests/platform/test_knowledge_processing_migration.py` | SQLite fresh/006 upgrade/replay/rollback/concurrency/preservation. |
| `tests/platform/test_knowledge_processing_postgres.py` | Guarded local PostgreSQL migration, authentication, RLS, vector and storage tests. |
| `tests/platform/test_knowledge_infrastructure.py` | Pin existing 006 assertions to historical revision. |
| `tests/platform/test_knowledge_infrastructure_postgres.py` | Pin existing 006 gate to historical revision; it was not executed against preserved databases. |
| `docs/backend-integration/be-02/003-m2-qualification.md` | This implementation qualification record. |

No other runtime/lifecycle/frontend/Shopify/policy/provider changes are part of M2.

## Preservation and remaining limits

SHA256 comparison against the pre-M2 preservation record verified unchanged migrations 001–006, `data/d2c_agent.db` and the owner's untracked `tests/api/test_be02_embedding_baseline.py`. The diagnostic remains untracked and excluded from commits. Existing `resolv_be02_lab` remains at 005 and `resolv_be02_schema_test` at 006; qualification did not run migrations or DML on either. No hosted Supabase or production credentials were accessed.

No M3–M9 implementation, worker/provider execution, real embedding quality, publication/serving activation, deployment, push or merge occurred. Existing unowned derived rows remain readable and immutable; they cannot be adopted or silently cleaned up. Deletion/purge of the derived graph is deliberately blocked pending reviewed purge authority. **Purge and source-lifecycle integration are prerequisites to production worker enablement.** Existing ingestion routes are not qualified by M2. Later readiness requires a reviewed finalizer/migration, exact persisted count/manifests, source provenance, current lease/fence/cancellation validation and immutable closed artifacts. Production performance, Windows/container compatibility, authenticated tenant binding and pooled runtime behavior remain unqualified.

Stop for owner review. The next milestone requires separate authorization.
