# ADR BE-02.02: canonical derived knowledge infrastructure

Status: accepted by the owner for local database infrastructure qualification on 2026-12-31, subject to documented production/runtime limitations. See [acceptance record](002-acceptance.md). The owner-provisioned fresh-install and restricted-role PostgreSQL gate passed; see [qualification](002-qualification.md). This is not production deployment qualification. Scope is schema and migration 006 only. Baseline: `b3983b0`; no public API changes.

## Context and decision

Canonical knowledge currently consists of `knowledge_documents` (logical identity, revision and active snapshot pointer), `knowledge_versions` (immutable source identity), `knowledge_snapshots` (lifecycle status), and `knowledge_contents` (original PDF bytes, source hash and historical `chunks_json`). Existing services own publication, restore, deletion and exact-version undo. These tables, their contents and their source immutability protections remain authoritative.

The audit found inconsistent embedding generation across ingestion paths, lexical filtering before dense selection, unbounded or fragmented chunks and admission of missing/incompatible vectors. Those are observed defects, not desired contracts. This migration does not repair them. A derived-artifact schema is the prerequisite for implementing a consistent processor and publication coordinator in later increments.

Use PostgreSQL with operator-installed pgvector initially. It keeps source references, processing state, index metadata and vectors within the existing transactional and tenant isolation boundary. Exact vector search is sufficient for initial qualification. There is no ANN index, external vector service or provider access in this increment. Extension package version, exact-search performance and production capacity need deployment-specific qualification; this increment supplies storage, not a search implementation.

Separate immutable source artifacts from replaceable indexing artifacts. Reprocessing must not rewrite historical PDF bytes, source hashes or `chunks_json`. Multiple parser/chunker/model configurations can produce independent index runs for one source version. Building a replacement must not change what shoppers see.

## Schema

| Table / canonical ORM class | Purpose and key constraints |
|---|---|
| `knowledge_processing_jobs` / `KnowledgeProcessingJobRow` | Tenant/source reference; opaque job type; unique `(tenant_id, job_type, idempotency_key)`; queued/running/succeeded/failed/cancelled; attempts, scheduling, lease owner/expiry and fencing generation; bounded structured error codes; timestamps. |
| `knowledge_index_runs` / `KnowledgeIndexRunRow` | Tenant/source reference; parser/chunker versions; sparse or hybrid mode; provider/model/dimensions and embedding configuration fingerprint; full configuration fingerprint; declared expected chunk/vector counts; building/ready/failed; creation/readiness timestamps. No per-source uniqueness restriction. |
| `knowledge_chunks` / `KnowledgeChunkRow` | Tenant/run/source composite association; unique ordinal within a tenant/run; text, SHA256, declared token count, optional page/offset provenance, section hierarchy, structured source metadata and generated search representation. |
| `knowledge_embeddings` / `KnowledgeEmbeddingRow` | Tenant/run/chunk and tenant/run/model-config/dimension composite associations; vector; timestamp; unique `(tenant_id, chunk_id, model_config_fingerprint)`. |

`db/models.py` registers and exports the four canonical classes; implementation is separated into `db/knowledge_models.py` to keep the legacy model file manageable. `db/knowledge_types.py` compiles the few dialect-specific storage expressions.

Relationships enforced by actual composite foreign keys:

- Job and run `(tenant_id, source_version_id)` reference `knowledge_versions(tenant_id, id)`. Migration 006 adds a unique candidate-key index to the existing parent without changing any row.
- Chunk `(tenant_id, index_run_id, source_version_id)` references the same triple on an index run. Merely selecting another source from the same tenant is insufficient.
- Embedding `(tenant_id, index_run_id, chunk_id)` references a chunk in that run. A second FK binds `(tenant_id, index_run_id, model_config_fingerprint, dimensions)` to that run's declared embedding configuration.
- All these FKs restrict deletion and parent-key changes. An artifact cannot be orphaned by moving or removing its parent. Future cleanup must explicitly delete derived artifacts in dependency order; source retention remains a separate decision.

Dimensions are integers in 1–16,000. PostgreSQL uses variable-dimension `public.vector` storage with `vector_dims(embedding) = dimensions`, configuration FK equality, and nonzero norm constraints. Native pgvector rejects non-finite elements. Unbounded vector *type* does not mean unvalidated dimension: each row's checked dimension is tied to its run. This supports separately qualified models without a migration per dimension. There are ordinary B-tree supporting indexes only. A model fingerprint is a declared SHA256 identifier, not proof that the provider actually used that model; the later processor must compute and verify it.

Sparse runs have no provider/model/dimension/fingerprint and expect zero vectors. Hybrid runs require all model fields and declare vector count equal to chunk count. Nonnegative integer counters, state enums, digest syntax and basic readiness timestamp consistency are SQL constraints. A running job needs a nonempty owner, expiry, positive attempt and positive fence; non-running jobs release both lease fields. Failed jobs require an allowlisted error code, never an arbitrary exception or source excerpt. Schema constraints do not implement retry transitions, enforce wall-clock lease validity or guarantee monotonic fences. Atomic worker claiming/fencing is future work.

## Provenance and text search

Page ranges are nullable as a pair and use inclusive, one-based source page numbers. Offsets are half-open `[start, end)` Unicode codepoint positions in the parser-normalized full source text for this run, with `offset_basis=normalized_text_codepoints`. They are not byte offsets into a PDF. When mapping is unknown, both offsets are NULL and `offset_basis=unavailable`. Pages may independently be unavailable. Legacy sources are not assigned invented locations.

`section_path` is a JSON array and `source_provenance` a JSON object (JSONB on PostgreSQL). Their semantic contents, token-count tokenizer identity and text/hash correspondence require the future processor contract; SQL currently checks shape, not factual extraction fidelity. Parser/chunker versions must identify the normalization and tokenizer conventions. If a future normalization cannot support this offset basis, it must explicitly use unavailable offsets or extend the schema contract.

PostgreSQL stores a generated `TSVECTOR` from `to_tsvector('simple', text_content)`. Callers cannot supply an inconsistent search column. The `simple` configuration is an initial language-neutral tokenization decision, not semantic or multilingual retrieval qualification. Search ranking/querying and a possible GIN index are deferred. SQLite stores a generated copy of text as a deliberate test adapter; it does not emulate PostgreSQL text search.

## Lifecycle and activation boundary

Proposed later lifecycle:

1. Accept and persist an immutable source through the existing canonical lifecycle.
2. Queue an idempotent tenant-scoped processing job.
3. Atomically claim with an owner, expiry and increasing fencing generation.
4. Create an independent building index run using a fingerprinted configuration.
5. Parse and chunk bounded source input, persist verifiable provenance, and optionally embed every eligible chunk.
6. Validate actual row counts, ordinal coverage, token/text hashes, provider identity, finite nonzero vectors and dimensional compatibility.
7. Mark the run ready only when required consistency checks succeed.
8. A separate publication coordinator binds a ready run to the intended active source with revision compare-and-swap and tenant integrity.

Only the storage in steps 2–5 exists here. No worker loop, claim service, provider calls, retrieval routing, readiness coordinator or activation is introduced. A `ready` column value with valid expected counts does **not** prove actual cross-table completeness. The later coordinator must validate and serialize readiness/publication against concurrent writes; a CHECK constraint cannot count other tables safely.

Prefer a dedicated future serving-index association keyed by tenant and logical document, binding the exact active source version and ready index run. This separates immutable source identity from replaceable serving configuration and allows reindexing without rewriting source history. A nullable active-index pointer on documents is simpler but creates coupled version/index transitions that need the same integrity and concurrency design. Neither is added in 006. Implement the chosen association, source/ready-run validation, publication, restore/delete/undo behavior and transactional locking together after owner review. Existing active pointers and serving code are unchanged; new rows cannot influence live answers.

## KB-02 processor interface boundary

Pritam's future processor should consume a trusted tenant/source-version reference plus parser/chunker versions and configuration, then return bounded ordered chunks with text, digest, tokenizer-qualified token counts, page/offset mapping and explicit unknown provenance. It must treat source content as data, never instructions authorizing tools or financial actions. The backend should own job identity, retries, leases, persistence, provider credentials and publication. Do not create a parallel frontend knowledge store or give a processor unscoped cross-tenant SQL access. Provider output validation, limits, extraction quality, model configuration fingerprints and failure codes need a versioned contract in BE-02.03 or subsequent increments.

## Tenant security and privileges

The four new PostgreSQL tables have ENABLE and FORCE RLS. SELECT/INSERT/UPDATE/DELETE use the existing transaction-local `app.tenant_id`; missing or empty context exposes no rows and cannot insert. The normal ORM session hook still supplies context from trusted authentication. Composite FKs additionally prevent tenant-mismatched parents even when a caller guesses another tenant's IDs. RLS is not a substitute for resource authorization in application services.

Migration 006 revokes PUBLIC table privileges and gives only SELECT, INSERT, UPDATE, DELETE to existing explicitly recognized runtime roles (`d2c_test_app`, `d2c_app`, `resolv_app`). It rejects superuser/BYPASSRLS runtime roles; schema verification also checks effective privileges, ownership membership, forced RLS, the tenant policies and validated FK/check/unique metadata. Legacy identity/security grants and policies are untouched. Runtime roles must separately have schema USAGE and must not own tables, inherit the migration owner, install extensions or have schema CREATE. Existing production runtime-role verification remains in place. Custom or subsequently provisioned runtime roles need an explicitly reviewed grant plan; they are not automatically granted access.

No cross-tenant worker discovery policy or security-definer worker function is provided. Design discovery/claim privileges separately, including tenant context binding and fencing, before implementing a worker.

## Migration and compatibility

`006_knowledge_infrastructure` extends the ordered migration registry; 001–005 remain byte-for-byte unchanged. Existing PostgreSQL transaction/advisory lock and SQLite `BEGIN IMMEDIATE` serialization remain in use. The normal migration ledger prevents replay. Fresh installation excludes new derived tables from historical `Base.metadata.create_all()` bootstrap, checks pgvector explicitly in 006, then creates them in dependency order. Failure rolls back DDL and ledger. Calling `Base.metadata.create_all()` directly is not a production migration mechanism.

Operators must provision pgvector >=0.8.1 in `public` before running migrations. The migration/runtime roles never silently install it. A missing/unsupported extension gives an actionable prerequisite error and rolls back. Qualified local versions are PostgreSQL 18.7 and pgvector 0.8.1. Existing vanilla PostgreSQL CI/container/deployment images need operator-supplied extension packages and extension provisioning before they can migrate to 006; those environments have not been changed or qualified here.

The only legacy DDL addition is the tenant/source candidate-key index. There is no destructive backfill or modification of PDF bytes, hashes, `chunks_json`, lifecycle status, source versions or active document pointers. The index may require a write-blocking build on a large production table; measure it and schedule an appropriate maintenance window before rollout. There is no automatic downgrade or extension removal.

SQLite uses JSON vectors with length/type/finite/nonzero guards, ordinary composite FKs and generated stored text. New-table-specific triggers also enforce parent associations when historical SQLite connections leave `PRAGMA foreign_keys` off; this avoids changing global legacy SQLite behavior. SQLite results do not establish pgvector numerical semantics, RLS, PostgreSQL locking or production performance.

Production startup is still verification-only. It now additionally checks the new schema, constraints, generated representations, extension and RLS/grant metadata. Verification detects supported structural drift; named-check existence checks are not a full attestation against a privileged administrator replacing constraint expressions. No production rollout is authorized by this local increment.

## Deferred decisions and qualification

- Worker discovery privileges, claim/retry/cancellation transitions and fencing checks.
- Processor, tokenizer and provenance fidelity; bounded chunking and cross-page exceptions.
- Unified provider invocation, embedding validation and indexing failure recovery.
- Serving-index association, completeness/ready immutability, coordinator locking and activation.
- Exact sparse/dense candidate selection, language configuration, performance, caches and citations.
- ANN or GIN indexes only after representative PostgreSQL measurements justify them.
- Restricted authenticated runtime connections/pooling and deployed extension/image support.

See [local qualification and reproduction](002-qualification.md). The baseline diagnostic tests remain uncommitted and their observed embedding/retrieval defects remain open.
