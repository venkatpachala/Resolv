# BE-02.03 M2 schema design and owner review

**Status: accepted in principle; owner authorized M2 implementation only in checkpoints A–D.** Refinement: until M4 execution authority is reviewed, ordinary runtime roles must not create ownership/attempt/run graphs. Implementation will grant new sidecars SELECT only and keep creation in controlled schema-owner qualification; accounting, dispatch, readiness and publication remain disabled. This document records the approved design baseline; actual implementation evidence is separate. Prepared 2026-12-31 against local implementation `2c7b4974b5787fd9da0f6ba62d11eb0f80d6f5e0`. [M1 acceptance](003-m1-acceptance.md) is recorded separately; [M1 contracts](003-m1-contracts.md) and [D0](003-processing-design.md) remain the semantic baseline.

## 1. Repository and migration audit

At preparation: branch `feat/be-02-knowledge-infrastructure`, HEAD `2c7b497`; worktree contained only the owner's untracked `tests/api/test_be02_embedding_baseline.py`. Fetch of all remotes/tags succeeded. `origin/main` remains `b3983b0b0b9891e28350096080cd09a6299202cc`, whose migration registry/files stop at 005. Local accepted schema commit `d2128d6` adds 006. Migration registry and file-inventory searches across all 22 fetched origin refs found no 006/007 revision reference/file; main file inventory also stops at 005. No upstream collision was found; publication/reconciliation of these local ancestors remains a separate task. Recheck all relevant upstream refs/registry immediately before any implementation; a proposed number is not a reservation.

Proposed next revision: **`007_knowledge_processing_ownership`**, if still available. Do not edit migrations 001–006. No database query or mutation is required to prepare this document; the known disposable database state comes from BE-02.02 qualification, not a new M2 execution.

## 2. Selected strategy and invariants

Use **additive ownership sidecars**, rather than backfilling nullable ownership fields on 006 records. Add new tables and supporting candidate-key indexes to existing tables; do not UPDATE/DELETE legacy job, run, chunk or embedding records, alter original source hashes, change publication pointers, or fabricate historical attempts.

Sidecars are canonical shared infrastructure, not a second source/lifecycle store. `knowledge_processing_requests` gives a new logical job its immutable accepted request. `knowledge_processing_attempts` records each claim. `knowledge_index_run_builds` binds exactly one run to each attempt and holds its derived build/completion manifests. `knowledge_processing_job_state` contains mutable lifecycle/budget accounting separate from immutable input. `knowledge_embedding_artifacts` preserves exact float32 binary evidence. `knowledge_processing_budget_reservations` supplies idempotent accounting evidence for future execution. No job repository, scheduling, worker or provider adapter is introduced by M2.

Invariants:

1. New owned graphs have one immutable request and state row per job, one fresh run/build per attempt and tenant/source/config-consistent FKs throughout.
2. At commit, every attempt has exactly one matching run/build, not merely at most one. Deferred cyclic FKs enforce existence and matching identities.
3. An existing unowned 006 job/run cannot acquire a request/build after the fact. It remains tenant-readable, frozen and ineligible for owned processing/readiness.
4. Ordinary roles cannot reassign tenant, source, job, attempt, run, configuration, worker-at-claim identity or manifest preimages.
5. M2 permits no new succeeded job/attempt, complete build or ready run. The future qualified finalizer requires a new reviewed migration/privilege change; no GUC or configurable flag enables readiness.
6. Canonical sources/versions/contents/snapshots and existing publication, restore, delete and undo services stay unchanged. New tables never make knowledge serving-eligible.
7. New data is validated against M1 DTO semantics and exact canonical bytes. SQL structure is defense in depth, not a claim that JSON shape alone proves fingerprints or extraction quality.

Trade-off: six new infrastructure tables and a strict insertion order are more complex than adding two owner columns. They preserve existing records without synthetic ownership, avoid rebuilding populated SQLite 006 tables, separate immutable input from mutable accounting and make binary vector provenance explicit. Binary sidecars roughly double the float32 payload storage for new owned embeddings, before indexes/metadata; capacity and retention need measurement. Owner approval of this sidecar refinement is required before implementation.

## 3. Type and constraint conventions

The following is the exact proposed logical schema, not executable DDL. All columns are NOT NULL unless marked `NULL`. `id64` is VARCHAR(64), 1–64 characters, using the M1 Identity alphabet. `label128` is VARCHAR(128) with the M1 Label alphabet. `sha256` is VARCHAR(64), lowercase `[0-9a-f]{64}`. Counts are BIGINT with integer/nonnegative checks; fields bounded by M1 use its tighter caps. PostgreSQL uses TEXT/BYTEA and SQLite TEXT/BLOB. Every table has a tenant_id with the existing canonical tenant label; FKs to trusted canonical source/job relationships establish scope. Do not introduce a new mandatory FK to a tenant-account table without auditing legacy tenant representations.

All new timestamps are `TIMESTAMP WITHOUT TIME ZONE`, interpreted strictly as UTC to match 006. SQL clock values must be explicitly converted to UTC; DTO/operational envelopes use UTC RFC3339. SQLite stores UTC datetimes through an explicitly qualified adapter. No implicit local-time conversion. `created_at` uses a server timestamp; future elapsed/deadline decisions use database wall time rather than long-transaction start time. These types do not by themselves implement precise lease timing.

`canonical_text` means UTF-8 text with a table-specific byte ceiling, duplicate-free strict JSON, exact `kp-json-v1` canonical DTO/envelope bytes, including explicit nulls/version/default fields. PostgreSQL checks may parse it as JSONB to verify an object shape, but JSONB is not the authority. See section 7 for validation boundaries and reconstruction.

All immutable-key FKs below use **NO ACTION, DEFERRABLE INITIALLY DEFERRED** when participating in a cycle or referencing mutable mirrored state. Other new FKs may be immediate NO ACTION. There are no cascading deletes. Key immutability triggers reject reassignment even though deferred constraints permit atomic creation/deletion of a complete graph. Existing 006 RESTRICT FKs remain unchanged. Candidate-key indexes are unique ordinary indexes, added transactionally; existing global IDs already make the proposed tuples unique, but preflight still verifies that assumption.

## 4. Exact proposed tables

### 4.1 `knowledge_processing_requests` — immutable input per logical job

| Column | Type / constraint |
|---|---|
| job_id | id64 PRIMARY KEY; preallocated before job insertion |
| tenant_id | id64 |
| document_id, source_version_id | id64 |
| job_type | VARCHAR(32), CHECK = `build_index` |
| idempotency_key | label128 |
| dto_version | SMALLINT, CHECK = 1 |
| canonicalization_version | VARCHAR(32), CHECK = `kp-json-v1` |
| request_canonical | canonical_text, <= 65,536 UTF-8 bytes; full accepted `ProcessingRequestV1`, including source/material/config and idempotency key |
| request_fingerprint | sha256; accepted M1 tenant-bound request fingerprint excluding idempotency key |
| configuration_fingerprint | sha256; accepted M1 full config fingerprint |
| source_material_fingerprint | sha256; accepted M1 material fingerprint |
| mode | VARCHAR(16), CHECK IN (`sparse`,`hybrid`) |
| embedding_space_fingerprint, embedding_input_fingerprint | sha256 NULL; both NULL iff sparse, both present iff hybrid |
| execution_policy_canonical | canonical_text, <= 8,192 bytes; proposed versioned operational policy, separate from the accepted M1 DTO |
| execution_policy_fingerprint | sha256, new explicit domain `execution-policy-v1` using kp-json-v1 prefix |
| enqueue_fingerprint | sha256, new domain `enqueue-envelope-v1`, binds request fingerprint, execution-policy fingerprint and vector-storage policy version |
| created_at | UTC timestamp |

Constraints/indexes:

- FK `(tenant_id, job_id, source_version_id, job_type, idempotency_key)` -> existing job's matching candidate key, **deferred**, allowing request-first insertion.
- FK `(tenant_id, source_version_id, document_id)` -> `knowledge_versions(tenant_id,id,document_id)` candidate key. This checks the M1 document/source association, not merely an existing snapshot ID.
- UNIQUE `(tenant_id,job_id)`, UNIQUE `(tenant_id,job_type,idempotency_key)` and UNIQUE `(tenant_id,job_id,source_version_id,configuration_fingerprint)`; tenant/source index.
- All columns immutable after INSERT. No ordinary UPDATE/DELETE grant. A request cannot be attached to an already existing job: BEFORE INSERT guard requires the referenced job ID to be absent. Job creation subsequently checks the matching request before permitting its own INSERT.

The execution policy proposal requires explicit integers: schema_version=1, max_attempts in 1–10, job_timeout_ms in 1–2^31-1, lease_ms and heartbeat_ms positive with heartbeat_ms < lease_ms <= M1 attempt_timeout_ms <= job_timeout_ms; retry_base_ms/retry_cap_ms nonnegative, base <= cap, cap <= job_timeout_ms; bounded jitter strategy enum; vector_storage_policy=`binary-authoritative-f32-v1`. No production defaults. Those are proposed schema-envelope fields, not new accepted M1 configuration fields. Operational policy/fingerprints require their own pure codec tests when M2 is authorized. Do not silently redefine an M1 fingerprint to include them.

Same tenant/type/idempotency key plus the same enqueue fingerprint returns the existing logical request in a later repository. Different processing meaning **or operational policy** is a conflict. An M1 request fingerprint alone intentionally does not detect a changed operational policy; the envelope supplies that missing dimension.

### 4.2 `knowledge_processing_job_state` — terminal metadata and cumulative accounts

| Column | Type / constraint |
|---|---|
| job_id | id64 PRIMARY KEY |
| tenant_id | id64 |
| state | VARCHAR(16), same queued/running/succeeded/failed/cancelled enum as 006 job |
| claim_count, current_fence_generation | BIGINT >= 0, mirrored from 006 attempt_count/fence_generation |
| current_attempt_id | id64 NULL; present iff state=running |
| successful_attempt_id | id64 NULL; present iff state=succeeded |
| cancel_requested_at | UTC timestamp NULL |
| cancel_reason | VARCHAR(32) NULL; IN (`owner_cancelled`,`source_cancelled`,`document_deleted`,`tenant_purging`) |
| terminal_at | UTC timestamp NULL; present iff succeeded/failed/cancelled |
| last_heartbeat_at | UTC timestamp NULL; observation only, not authority overriding 006 lease expiry |
| job_deadline_at | UTC timestamp, > created_at; immutable after INSERT |
| max_attempts | SMALLINT 1–10; immutable exact policy snapshot |
| call_limit, embedding_token_limit, vector_byte_limit | BIGINT >= 0; immutable effective caps: all zero for sparse, exact M1 provider_calls / total_embedding_tokens / total_vector_bytes snapshots for hybrid |
| calls_reserved, calls_consumed | BIGINT >= 0, defaults 0 |
| embedding_tokens_reserved, embedding_tokens_consumed | BIGINT >= 0, defaults 0 |
| vector_bytes_reserved, vector_bytes_consumed | BIGINT >= 0, defaults 0 |
| observed_elapsed_ms | BIGINT >= 0, default 0; nondecreasing work-time observation, not a replacement for deadline |
| created_at, updated_at | UTC timestamps; updated_at >= created_at |

Constraints:

- FK `(tenant_id,job_id)` -> requests `(tenant_id,job_id)` candidate key.
- Deferred FK `(tenant_id,job_id,state,claim_count,current_fence_generation)` -> existing jobs `(tenant_id,id,state,attempt_count,fence_generation)` candidate key. This is a mirror of **current** state only; do not bind historical attempts to mutable job counters.
- Deferred FK `(tenant_id,current_attempt_id,job_id,claim_count,current_fence_generation)` -> attempts `(tenant_id,id,job_id,attempt_number,fence_generation)` candidate key.
- FK `(tenant_id,successful_attempt_id,job_id)` -> attempts matching candidate key. M2 blocks succeeded state, so this stays NULL until a future reviewed finalizer.
- CHECK claim_count <= max_attempts; running requires claim_count/fence > 0; current/successful pointers follow the state conditions above.
- CHECK all three effective caps zero for a sparse request and positive for hybrid (mode/config comparison validated at admission); actual budget counters must remain zero for sparse.
- CHECK reserved + consumed <= the corresponding limit for each resource; observed_elapsed_ms is bounded by a separately named work-time ceiling if later introduced, not incorrectly equated to wall-clock deadline.
- CHECK cancellation timestamp/reason are both NULL or both present, cancelled requires both; terminal_at >= created_at and, if present, >= cancel_requested_at. A cancellation request may be observed after an operation has already succeeded, but must not retrospectively change that terminal outcome; the later cancellation API returns already-completed rather than writing a later request into the terminal row.
- Snapshot caps, deadline, job/tenant identity and created_at immutable. Input policy validation must compare snapshots and job_deadline_at to the request/policy and creation time; matching arbitrary hashes does not establish that comparison by SQL alone.

Table UNIQUE `(tenant_id,job_id)` supports FKs. Claim/cancel/fail update logic is deferred to M4; M2 defines constraints and tests, not those services. In M2, insertion is limited to a queued state with counters 0/pointers NULL. The future atomic claim must update job/state and insert attempt/build/run in one transaction. Later resource coordinator must reconcile counter totals to reservation rows; row CHECKs alone cannot prove aggregate ledger equality. The current-attempt FK proves identity/generation, not that the referenced attempt is still running; M4 must lock and validate bidirectional current-state consistency and close it atomically. M2 does not claim a complete execution state machine from these FKs alone.

### 4.3 `knowledge_processing_attempts` — one durable row per claim

| Column | Type / constraint |
|---|---|
| id | id64 PRIMARY KEY |
| tenant_id, job_id, source_version_id | id64 |
| configuration_fingerprint | sha256 |
| index_run_id | id64, preallocated; NOT NULL |
| attempt_number | INTEGER 1–10; actual claim ordinal |
| fence_generation | BIGINT > 0; immutable claimed generation, may have gaps between attempts |
| worker_login, worker_instance_id | label128 / id64, immutable identities at claim; no credentials |
| state | VARCHAR(16), CHECK IN (`running`,`succeeded`,`failed`,`cancelled`,`lease_expired`) |
| started_at, lease_expires_at_at_claim | UTC timestamps; claim expiry > started_at |
| finished_at | UTC timestamp NULL; NULL iff running, else >= started_at |
| error_code | VARCHAR(64) NULL, accepted M1 ErrorCode enum |
| failure_class | VARCHAR(32) NULL, IN (`transient`,`permanent`,`lease_expired`,`cancelled`) |
| retry_not_before | UTC timestamp NULL; only failed/lease_expired with transient/lease-expired class, >= finished_at |
| observed_provider_calls, observed_embedding_tokens, observed_vector_bytes, observed_elapsed_ms | BIGINT >= 0 defaults 0; nondecreasing observations, not themselves budget grants |
| created_at | UTC timestamp |

Constraints/indexes:

- FK `(tenant_id,job_id,source_version_id,configuration_fingerprint)` -> requests matching UNIQUE tuple.
- Deferred reverse FK `(tenant_id,index_run_id,id,job_id,source_version_id,configuration_fingerprint)` -> builds `(tenant_id,index_run_id,attempt_id,job_id,source_version_id,configuration_fingerprint)` candidate key. This proves the matching build exists at commit.
- UNIQUE `(tenant_id,job_id,attempt_number)`, `(tenant_id,job_id,fence_generation)`, `(tenant_id,index_run_id)`.
- UNIQUE tuples `(tenant_id,id,job_id,source_version_id,configuration_fingerprint)`, `(tenant_id,id,job_id,attempt_number,fence_generation)`, `(tenant_id,id,job_id)` and `(tenant_id,id,job_id,fence_generation)` support the exact FKs specified here.
- Partial unique index `(tenant_id,job_id) WHERE state='running'`; separate one WHERE state='succeeded'. Both supported by PostgreSQL and qualified SQLite versions.
- Failed requires non-NULL error_code and transient/permanent class; lease_expired requires error_code=lease_expired and class=lease_expired; cancelled requires class=cancelled, no retry; succeeded requires no error/class/retry. Running has no terminal error/class/retry/finished_at. M2 blocks INSERT/UPDATE to succeeded in addition to these eventual shape constraints.
- No reassignment of identity/source/config/attempt_number/fence/worker/index_run/start/claim-expiry. Running -> one terminal outcome only; terminal outcome/timestamps/error metadata are immutable. A later heartbeat updates the job lease, not historical lease_expires_at_at_claim.

Do not FK a historical attempt's generation to the job's current fence: advancing the job after retry/cancellation must not invalidate historical rows. Counter monotonicity, claim ordering and current lease equality require locked M4 transitions; unique constraints are not a lease algorithm. Retry creates another attempt/run, never resumes this one.

### 4.4 `knowledge_index_run_builds` — ownership and durable manifests

| Column | Type / constraint |
|---|---|
| index_run_id | id64 PRIMARY KEY, references the existing run ID |
| tenant_id, attempt_id, job_id, source_version_id | id64 |
| configuration_fingerprint | sha256 |
| mode | VARCHAR(16), sparse/hybrid |
| embedding_space_fingerprint, embedding_input_fingerprint | sha256 NULL; same sparse/hybrid null consistency as requests |
| storage_policy | VARCHAR(48), CHECK = `binary-authoritative-f32-v1` |
| phase | VARCHAR(16), allocated/planned/complete; M2 prohibits complete |
| normalized_text_sha256 | sha256 NULL |
| normalized_artifact_identity_canonical | canonical_text NULL, <= 16,384 bytes; future normalized artifact descriptor/toolchain/mapping identity, no filesystem/endpoint authority |
| chunk_plan_canonical | canonical_text NULL, <= 64 MiB; full accepted M1 ChunkPlanV1 including ordered exact text/provenance |
| chunk_manifest_sha256 | sha256 NULL; accepted M1 CHUNK_PLAN fingerprint, not raw hash of JSON formatting |
| embedding_manifest_canonical | canonical_text NULL, <= 4 MiB; versioned whole-run ordinal-sorted manifest of IDs/input/config/dimensions/stored-vector hashes, not numeric vectors |
| embedding_manifest_sha256 | sha256 NULL; explicit run-manifest domain/version, not misrepresented as an M1 batch manifest |
| actual_chunk_count, actual_embedded_count | INTEGER NULL, range 0–5000; both NULL until complete |
| completed_at | UTC timestamp NULL, NULL until complete |
| completion_verifier_version | label128 NULL, NULL until complete |
| pgvector_comparison_policy | VARCHAR(48), CHECK = `f32-exact-or-signed-zero-v1` |
| created_at | UTC timestamp |

Constraints:

- Deferred FK `(tenant_id,attempt_id,job_id,source_version_id,configuration_fingerprint)` -> attempts matching tuple.
- Deferred FK `(tenant_id,index_run_id,source_version_id,configuration_fingerprint)` -> existing index_runs `(tenant_id,id,source_version_id,configuration_fingerprint)` candidate key.
- FK `(tenant_id,job_id,source_version_id,configuration_fingerprint)` -> requests. Trigger/codec validates mode and embedding fingerprints equal the frozen request, and existing run parser/chunker/model/dimensions equal its M1 config. A config-fingerprint echo alone is not sufficient.
- UNIQUE `(tenant_id,attempt_id)` plus both deferred FKs gives exactly one matching build/run per attempt at commit. UNIQUE `(tenant_id,index_run_id,attempt_id,job_id,source_version_id,configuration_fingerprint)` supports the reverse FK; UNIQUE `(tenant_id,index_run_id)` and `(tenant_id,index_run_id,embedding_space_fingerprint,embedding_input_fingerprint)` support artifacts.
- Allocated: all normalized/plan/chunk-manifest fields NULL. Planned: all present and immutable thereafter. Plan must meet M1 aggregate limits after decoding; SQL octet cap alone is not that proof.
- Complete: planned fields present, both actual counts present, completed_at/verifier present; chunks > 0 and actual embeddings <= chunks; sparse embeddings=0 and no embedding manifest; hybrid counts equal and embedding manifest present. These are eventual metadata checks; M2 blocks entering complete.
- Ownership/config/policies/created_at immutable. Plan fields write-once (NULL -> full valid group, never replace); complete fields cannot be written in M2. Do not store actual=expected without querying actual persisted rows.

64 MiB is a proposed maximum encoded plan envelope, not an approved parser default: raw chunk bytes are bounded by M1 at 16 MiB but JSON escaping, sections and up to 128 provenance spans/chunk add overhead. M2 codec tests must verify upper bounds fit intended qualified fixtures; some otherwise-valid M1 plans can exceed this additional persistence ceiling because M1 does not impose a total provenance/section JSON byte cap. This is an explicit narrower storage admission profile, requiring owner approval, not a claim that all maximal M1 DTOs fit; oversize plans fail rather than truncate or introduce an external blob service. Reducing envelope caps or splitting manifests would need an explicitly reviewed versioned storage contract.

### 4.5 `knowledge_embedding_artifacts` — exact binary evidence for new embeddings

| Column | Type / constraint |
|---|---|
| embedding_id | id64 PRIMARY KEY; preallocated before 006 embedding insert |
| tenant_id, index_run_id, chunk_id | id64 |
| model_config_fingerprint | sha256; equal to 006 embedding model_config_fingerprint and M1 document input fingerprint for this run |
| embedding_space_fingerprint | sha256 |
| dimensions | INTEGER 1–16000 |
| input_sha256 | sha256; exact M1 embedding input, including declared preprocessing |
| float32_le | BYTEA/BLOB; exactly dimensions * 4 bytes |
| stored_float32_sha256 | sha256; accepted M1 stored-float32-le-v1 hash, preserving signed-zero bits |
| pgvector_observed_sha256 | sha256 NULL; hash of decoded/read-back float32 bytes after a qualified reader |
| readback_status | VARCHAR(32), pending/exact/signed_zero_equivalent |
| readback_reader_version | label128 NULL; absent while pending, required after verification |
| readback_verified_at | UTC timestamp NULL; follows readback_status |
| created_at | UTC timestamp |

Constraints:

- Deferred FK `(tenant_id,embedding_id,index_run_id,chunk_id,model_config_fingerprint,dimensions)` -> existing embeddings' matching candidate key.
- FK `(tenant_id,index_run_id,embedding_space_fingerprint,model_config_fingerprint)` -> builds `(tenant_id,index_run_id,embedding_space_fingerprint,embedding_input_fingerprint)`.
- UNIQUE `(tenant_id,index_run_id,chunk_id,model_config_fingerprint)` and `(tenant_id,embedding_id)`; existing 006 vector uniqueness remains unchanged.
- Float32 payload length/hash format checks. Typed codec recomputes the M1 binary hash, validates finite/nonzero float32 data and binds the same validated values to the vector insert; a text SHA256 pattern is not a preimage check.
- Pending requires observed hash/reader/timestamp NULL. Exact requires observed hash = stored hash and reader/timestamp present. Signed-zero-equivalent requires observed hash != stored hash and reader/timestamp present; semantic comparison must establish only zero-sign differences. M2 permits pending only; verified statuses require future reviewed read-back/finalizer code.
- Identity/input/binary/hash immutable after INSERT. Verification fields write-once only through later authorized verification, not an ordinary client flag.
- Guard rejects artifact attachment to an already existing embedding. Insert artifact first, then new embedding in one transaction. Old 006 embeddings receive no computed sidecar or rewritten hash.

### 4.6 `knowledge_processing_budget_reservations` — future cumulative evidence

| Column | Type / constraint |
|---|---|
| id | id64 PRIMARY KEY |
| tenant_id, job_id, attempt_id | id64 |
| fence_generation | BIGINT > 0, immutable historical attempt generation |
| operation_kind | VARCHAR(32), CHECK = `embedding.batch-v1`; allowed only for a hybrid request by insertion guard |
| operation_key | label128; per-attempt idempotent batch/reservation identity |
| operation_fingerprint | sha256; versioned batch/config/input fingerprint; no raw text or provider secrets |
| state | VARCHAR(16), reserved/settled/unknown/released |
| calls_ceiling | INTEGER, CHECK = 1 for an embedding request |
| embedding_tokens_ceiling, vector_bytes_ceiling | BIGINT > 0; immutable request reservation ceilings |
| calls_charged, embedding_tokens_charged, vector_bytes_charged | BIGINT NULL while reserved, >=0 otherwise, <= respective ceilings |
| reserved_at | UTC timestamp |
| dispatched_at | UTC timestamp NULL |
| reconciled_at | UTC timestamp NULL, NULL iff reserved; >= reserved_at otherwise |
| safe_outcome_code | VARCHAR(32) NULL; IN (`success`,`not_dispatched`,`timeout_unknown`,`provider_error_unknown`) |

Constraints/indexes:

- FK `(tenant_id,attempt_id,job_id,fence_generation)` -> attempts matching UNIQUE tuple; FK `(tenant_id,job_id)` -> job_state. No FK to mutable current job fence.
- UNIQUE `(tenant_id,attempt_id,operation_key)`; tenant/job/state index.
- Reserved has charged fields NULL/no reconciliation. Released requires no dispatch, charged=0, outcome=not_dispatched. Unknown requires dispatch, charged exactly the ceilings and an unknown outcome code. Settled requires dispatch, calls_charged=1 and outcome=success; token/byte charges within ceilings.
- Identity/payload/ceilings/reserved_at immutable; dispatched_at once-only; transition from reserved to one terminal state only. Terminal rows immutable. M2 permits no dispatch or reconciliation: it supplies no provider/budget execution path. Ordinary INSERT with reserved state can support schema fixtures; future reservations require a coordinator before real use.

This ledger is necessary because counters alone cannot explain retries, lost responses or conservative charges. M1 provider_calls / total_embedding_tokens / total_vector_bytes are proposed logical-job caps across attempts, not refreshed allowances on retry. Per-attempt observed counters are attribution, not extra capacity. Later coordinator locks job/state before reserving, commits reservation before dispatch, and atomically releases reserved balance/charges consumed balance on outcome. A timeout or lost response remains conservatively charged; no automatic refund or new allowance on retry. Exact aggregate equality between counters and ledger is not enforceable by a scalar CHECK and is not claimed by M2. M4 must qualify reconciliation/rollback/concurrency and persistence of reservations if a process dies before dispatch outcome is known.

## 5. Existing-table candidate keys and ownership insertion order

Add these UNIQUE indexes only; preserve all existing columns/data/constraints/indexes:

| Existing table | New candidate-key tuple |
|---|---|
| knowledge_versions | `(tenant_id,id,document_id)` |
| knowledge_processing_jobs | `(tenant_id,id,source_version_id,job_type,idempotency_key)` |
| knowledge_processing_jobs | `(tenant_id,id,state,attempt_count,fence_generation)` |
| knowledge_index_runs | `(tenant_id,id,source_version_id,configuration_fingerprint)` |
| knowledge_embeddings | `(tenant_id,id,index_run_id,chunk_id,model_config_fingerprint,dimensions)` |

Each new table with a composite FK target also exposes the exact UNIQUE tuple listed in section 4. PostgreSQL identifier names must remain <=63 bytes; implementation review assigns concise stable names. Composite FK tenant/source/config values are NOT NULL except explicitly optional sparse fingerprints; artifact fingerprints are NOT NULL so sparse runs cannot acquire embeddings through NULL-bypassed MATCH SIMPLE checks.

Atomic creation order:

1. Insert immutable request for a preallocated new job ID, then initial queued job_state (referenced job FKs deferred).
2. Insert 006 job. BEFORE INSERT requires those matching rows and initial state/counters. Commit validates both deferred job references. No request-only or job-only commit is valid; state sidecars cannot subsequently be deleted to leave an untracked job.
3. A later claim updates job/state, preallocates attempt/run IDs, inserts attempt, then build, then 006 run. Attempt/build/run references are deferred; BEFORE run INSERT requires its matching build. Commit proves the whole graph. In M2 this is a controlled schema test, not a job repository.
4. For later vector persistence, insert binary artifact before its 006 embedding. BEFORE embedding INSERT requires matching artifact and owned building run. The deferred artifact FK checks eventual embedding existence at commit.

Before INSERT request/build/artifact, reject a preexisting job/run/embedding ID respectively; this prevents retrospective adoption. PK/UQ constraints and ordered inserts close concurrent duplicate-ID races. Do not use an INSERT-then-attach API with an intermediate commit. Existing unowned rows fail ordinary UPDATE/DELETE guards and receive no sidecars. New chunks require an owned building run, and new embeddings require both ownership and binary evidence. Terminal/legacy immutability guards acquire parent locks consistently rather than trusting an application filter.

## 6. ER diagram

```mermaid
erDiagram
    KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_VERSIONS : canonical_history
    KNOWLEDGE_VERSIONS ||--o{ PROCESSING_REQUESTS : immutable_source
    KNOWLEDGE_PROCESSING_JOBS ||--o| PROCESSING_REQUESTS : new_jobs_only
    PROCESSING_REQUESTS ||--|| JOB_STATE : lifecycle_and_budget
    PROCESSING_REQUESTS ||--o{ PROCESSING_ATTEMPTS : claims
    JOB_STATE o|--o| PROCESSING_ATTEMPTS : current_or_successful
    PROCESSING_ATTEMPTS ||--|| INDEX_RUN_BUILDS : exactly_one
    KNOWLEDGE_INDEX_RUNS ||--o| INDEX_RUN_BUILDS : new_runs_only
    KNOWLEDGE_INDEX_RUNS ||--o{ KNOWLEDGE_CHUNKS : derived_text
    KNOWLEDGE_CHUNKS ||--o{ KNOWLEDGE_EMBEDDINGS : vectors
    KNOWLEDGE_EMBEDDINGS ||--o| EMBEDDING_ARTIFACTS : new_vectors_only
    INDEX_RUN_BUILDS ||--o{ EMBEDDING_ARTIFACTS : compatible_config
    PROCESSING_ATTEMPTS ||--o{ BUDGET_RESERVATIONS : historical_generation
    JOB_STATE ||--o{ BUDGET_RESERVATIONS : cumulative_account
```

Names are shortened for the diagram; exact table names are in section 4. Optional source/job/run relationships reflect preserved unowned 006 rows. New owned attempts require the full one-to-one build/run graph at commit, enforced by the bidirectional FKs, not just diagram cardinality.

## 7. Canonical persistence, duplicate keys and fingerprint reconstruction

**Selected authority: canonical TEXT plus stored typed fingerprints; no authoritative JSONB-only input.** JSONB discards duplicate-key evidence and reformats JSON. Never reconstruct a fingerprint by hashing `jsonb::text`. Optional JSONB projections may be added later only as nonauthoritative search conveniences; none are needed for M2.

Proposed pure persistence codec, separately tested before schema use:

1. Bound raw UTF-8 byte length and nesting before expensive allocation; reject BOM/invalid UTF-8, lone surrogates, NUL, trailing data, nonfinite constants and numeric floats. Use a duplicate-aware parser/object-pairs hook at **every nested object**, comparing decoded keys, so escaped duplicates are also rejected. A depth/byte limit and safe parser error mapping are required; post-parse depth validation alone cannot prevent pre-parse recursion/resource exhaustion.
2. For accepted M1 values, reject duplicate keys before `model_validate_json()`. That API alone is not asserted to reject duplicates. Parse/validate schema/version/strict fields; include declared defaults/nulls through the accepted DTO serializer.
3. Generate `canonical_bytes(dto.canonical_payload())`, persist exactly its decoded UTF-8 text. At a raw persistence/import boundary require supplied canonical text equals these bytes; at an authorized creation boundary canonicalize a validated DTO once. Distinguish these two operations rather than silently repairing an altered stored record.
4. Reconstruct full config from `request.config`, source material from `request.material`, source reference and idempotency key from the exact request; compare all denormalized SQL columns. Recompute M1 request fingerprint using the **row's trusted authenticated tenant context**, never a tenant field injected into JSON. Recompute config/material and sparse/hybrid space/input fingerprints. Reject any mismatch on read/write/admission; no self-healing UPDATE of the record.
5. Validate the separately versioned execution policy and enqueue envelope under their own domains. M1 request/config fingerprints retain their accepted meaning. A changed retry/lease policy changes enqueue identity and is not an idempotent replay.
6. For chunk plans, round-trip the accepted M1 DTO with source/parser/tokenizer provenance and recompute its M1 manifest. Embedding whole-run manifests need an explicit reviewed schema/domain (`embedding-run-manifest-v1`) containing stable ordinals, IDs, input/config identities, dimensions and binary hashes; do not pretend it is an M1 per-batch manifest or raw JSON digest.

PostgreSQL CHECKs enforce JSON object shape, byte caps, version columns and digest syntax; SQLite uses JSON shape/length equivalents. They do **not** implement Pydantic/canonical key ordering or prove cryptographic preimages. A privileged/manual SQL writer can insert malformed canonical claims unless an audited SQL codec is added. M2 does not add PL/Python, pgcrypto or an unreviewed canonicalizer extension. Mitigation is trusted validated persistence plus fail-closed revalidation before any future claim/readiness, append-only request storage, restricted grants and the M2 prohibition on success/readiness. Owner must accept this explicit boundary; if full DB-only canonical conformance is required, redesign before implementation rather than overclaim SQL shape checks.

Schema tests include direct SQL structurally valid-but-noncanonical input: demonstrate its codec rejection and that it cannot become ready; do not falsely report a named CHECK as rejecting every such payload.

## 8. Float32 binary storage, pgvector and signed zero

Accepted M1 hashes pack exact finite binary32 little-endian values and preserve component signed-zero bits. It is unsafe to assume a Python driver, pgvector textual output, SQL cast or adapter preserves those bits merely because numeric equality holds. No new PostgreSQL vector behavior is claimed qualified by this document.

Selected design: for **new owned embeddings only**, `knowledge_embedding_artifacts.float32_le` is the immutable authoritative binary preimage for the M1 stored-vector hash. The vector column remains the canonical PostgreSQL searchable representation. Both are generated from the same validated float32 buffer in one future fenced transaction. Do not copy/hash/backfill any existing 006 embedding.

Future read-back qualification uses a pinned reader/adapter path and repacks returned values to float32:

- Require exact dimensional length, finite values and nonzero norm after storage.
- For nonzero components require exact binary32 identity; numeric near-equality is not sufficient.
- If original/read-back components are both zero, allow a sign-bit difference **only** under fixed `f32-exact-or-signed-zero-v1`. Preserve the authoritative original bytes/hash and store the separately observed hash/status. Never overwrite an original hash with a normalized-zero hash while calling it the M1 original.
- Any nonzero rounding/subnormal/overflow/ordering difference fails verification. No readiness until all artifacts pass the qualified reader. If the chosen reader cannot round-trip these values reliably, fix/replace it or reject affected artifacts; do not loosen the tolerance silently.
- Compare source input hash/model/space/configuration and vector bytes, not provider JSON decimal formatting. Signed-zero equivalence does not establish that an embedding came from the claimed real model.

Tests must cover +0/-0 mixed with nonzero components, minimum/maximum finite float32, subnormals, exponent boundaries and adversarial decimal text round-trips. Record original bytes/hash, returned bytes/hash, reader identity and equivalence outcome. SQLite BLOB+JSON is a storage adapter, not pgvector qualification. M2 creates pending binary evidence shape only; actual PostgreSQL read-back verification/finalizer is a later explicitly authorized milestone.

## 9. Readiness, immutability and timestamp boundaries

M2 installs unconditional guards (no runtime setting bypass):

- New 006 runs INSERT only as building, ready_at NULL, expected counts initially zero, and a matching newly allocated build/attempt; UPDATE to ready is rejected for every ordinary/migration DML role. Existing unowned runs, including historical ready rows, are not changed; all ordinary mutations of them or their children are rejected.
- New attempts cannot enter succeeded; owned jobs/job_state cannot enter succeeded; builds cannot enter complete; artifacts cannot claim exact/signed_zero_equivalent verification. This prevents manufacturing successful metadata before the finalizer exists.
- Owned building artifacts remain structurally constrained; child writes must reference their ownership graph. Closed failed attempts/runs are not resumed. A later worker transition must recheck lease/fence under locks.
- Ready rows and their descendants are always immutable to ordinary clients, regardless of whether 006 originally permitted mutations. No delete exception is installed for a generic GUC. Future reviewed purge/retention capabilities may delete a complete scoped graph but cannot edit historical identity or bypass tenant RLS.

A future migration may replace readiness-prohibition guards only after the qualified finalizer exists. It must lock tenant -> job/state -> attempt -> build/run -> children, validate exact persisted expected/actual counts, ordinal coverage, canonical manifest/input/config identities, binary/read-back hashes, finite vectors, sparse/hybrid coverage and current lease/fence/cancellation. It then commits run ready/build complete/attempt succeeded/job succeeded and matching terminal timestamps atomically. Expected counts remain on 006 run; actual counts are on build and never auto-populated from expectations. SQL row metadata constraints do not prove cross-table completeness.

State timestamp checks described in section 4 are structural. The exact inclusive/exclusive lease expiry (`DB_time < lease_expires_at` for authority), wall-clock UTC conversion, heartbeat absolute deadline bound, recovery after lost commit and cancellation/finalization linearization remain M4/M6 transaction semantics. Counters cannot retroactively refresh a terminated attempt. A cancelled job cannot acquire succeeded metadata because its M2 guards prohibit all success; later finalizer must preserve that terminal rule rather than simply removing a guard.

## 10. Migration and existing-data compatibility

### PostgreSQL

1. Acquire the existing migration advisory transaction lock; verify ledger ends at 006, extension and 006 schema/security valid. Refuse unknown/conflicting revisions. Operator-installed pgvector remains prerequisite; no role installs extensions.
2. Inventory existing jobs/runs/chunks/embeddings by tenant and owner-sidecar absence (all are unowned before 007). Check existing FK/unique validity. Produce bounded counts/IDs to the authorized operator, not source payloads/public logs. Do not change states, hashes, bytes, timestamps or pointers. A non-BYPASSRLS migration owner must not disable FORCE RLS to obtain global counts: inventory only explicitly operator-authorized tenant scopes, restore transaction-local context afterward, and label any incomplete inventory. Global constraint/index validation uses PostgreSQL catalogs/native enforcement; the no-backfill compatibility strategy does not depend on enumerating every legacy ID. A separate privileged operator may provide a complete report under existing authority, without granting new worker/runtime bypass rights. Take preservation snapshots for tests, not into production application tables.
3. Add supporting UNIQUE indexes, create new tables/FKs and guard functions in dependency-aware order; circular constraints may require adding FKs after both new tables exist. Use transactionally created indexes, not concurrent index DDL inside the migration. Empty sidecars do not violate legacy records because existing tables gain no mandatory owner FK column.
4. Install RLS/grants and read-only-unowned/new-insert guards. Preserve the 006 ledger entry/file bytes, all source data and existing tenant policies. Schema verification must be updated in the ordered framework, not by editing historical migration code.
5. Commit new ledger entry only after all DDL succeeds. Any injected failure rolls back indexes/tables/triggers/grants/ledger together. Production startup remains verification-only.

Legacy rows remain available through existing tenant-scoped SQL reads for inspection, but **are excluded from future owned job discovery/finalization by required request/build joins**. No fake attempt, copied vector hash, quarantine-state UPDATE or automatic cleanup occurs. New sidecar INSERT guards reject adopting preexisting legacy IDs. M2 also prohibits ordinary DELETE of request/state/attempt/build/artifact/reservation sidecars, including owner DML; otherwise deleting an ownership sidecar could downgrade a new owned parent into the legacy classification. There is no runtime bypass flag. A future narrowly reviewed purge migration must introduce scoped deletion authority and validate complete-graph removal. An operator may later authorize separately reviewed archival/purge, but M2 does not require or perform it. Candidate-key creation can block writes on large tables; measure and schedule before any production adoption.

### SQLite

Avoid rebuilding populated 006 tables. Add only supporting indexes, new tables and triggers; legacy data stays in place. New-table cycles use native DEFERRABLE INITIALLY DEFERRED FKs. **Owned-graph writes require PRAGMA foreign_keys=ON** on a dedicated qualified connection; do not silently change the legacy application's global FK behavior.

Before-write guards on the new/owned paths must reject when FK enforcement is off (qualified `pragma_foreign_keys` introspection), because SQLite cannot emulate commit-time deferred constraints with ordinary immediate triggers. Test this explicitly; if the supported SQLite version cannot enforce that guard, fail adapter admission instead of advertising FK-off ownership safety. Existing 006 guards remain for legacy associations. Native new-table FKs plus ordered guards avoid a need for unsupported ALTER TABLE ADD composite FK on existing tables.

Create request before job, and artifact/build before their old-table parent insert, as specified. SQLITE FK-on cycles validate at commit; graph fragments fail/rollback. Legacy lifecycle services and original source tables are not switched to a new engine or foreign-key policy. M2 fixtures performing owned graph writes opt in explicitly. Existing 006 schema tests should be pinned to their historical revision for 006-only contracts where necessary, retaining their original assertions, while new current-schema tests assert mandatory ownership. Do not delete/weaken old assertions to obtain green results.

A compatibility test must prove byte/field equality of all legacy rows before/after upgrade, ledger replay, and unchanged source/publication pointers with FK-off and FK-on legacy connections. SQLite supplies neither PostgreSQL RLS nor native vector guarantees.

## 11. RLS, grants and verification

All six new tables are tenant-owned. Enable and FORCE PostgreSQL RLS using the existing transaction-local nonempty `app.tenant_id` predicate for SELECT/INSERT/UPDATE/DELETE. Missing tenant sees no rows and cannot insert. Composite FKs additionally prevent parent mismatches; do not rely on RLS to validate the graph.

No M3 worker role, global discovery, binding function, cross-tenant query or BYPASSRLS privilege is created here. Existing trusted app/migration authentication boundaries remain; setting a GUC is not authentication. M3 still requires separately authenticated tenant-bound workers and separate security review.

Proposed M2 grants: revoke PUBLIC; recognized existing runtime roles receive SELECT and INSERT on new tables only, with no UPDATE/DELETE/TRUNCATE/REFERENCES/TRIGGER. Immutable requests/binary preimages have no ordinary mutation grants. Update/dispatch/reconciliation/finalization privilege expansion is deferred to reviewed later milestones. Existing 006 grants stay intact, constrained by new ownership/terminal guards; legacy source/security grants are untouched. Migration owner performs structural transition tests, while restricted-role tests verify the intentionally narrower M2 permissions. Do not report M2 as functional worker CRUD.

Functions enforcing local ownership must not become cross-tenant SECURITY DEFINER discovery endpoints. Prefer invoker triggers under the caller's tenant RLS; any necessary definer guard must have a fixed trusted search_path, narrowly scoped non-login owner and no PUBLIC EXECUTE, with explicit threat review. Legitimate inserts compare only caller-visible matching scope; guessed foreign IDs fail closed. Guard inventory and function ownership are part of verification.

Extend schema verification to exact sidecar tables/columns/nullability, candidate/unique/partial indexes, deferred FK identities/timing, RLS FORCE flags/policies, effective grants, key/legacy/ready prohibition guards, SQLite FK-on enforcement and codec/storage-policy version support. Named-check presence is not full privileged-DDL attestation; record that existing limitation honestly.

## 12. Acceptance test plan — not executed here

| Gate | Required evidence |
|---|---|
| Migration audit | Fetch refs; verify 007 free; immutable hashes of 001–006; latest ledger/metadata baseline; no silent rebase/merge. |
| Fresh PostgreSQL / SQLite | Apply all ordered revisions on explicitly disposable DBs; verify extension prerequisite, ownership schema/guards/grants and production verification-only startup. No provider calls. |
| Populated 006 upgrade | Seed A/B jobs, building/failed/ready runs, chunks and embeddings, source history/active pointers; preserve every preexisting value including timestamps, vector bytes and statuses. Sidecars empty after upgrade; request/build/artifact byte counts and old vector/status values unchanged. |
| Unowned compatibility | Tenant can still read its old rows; no cross-tenant reads. All retroactive request/build/artifact attachments and old-row/child mutations rejected. Old ready rows preserved but not eligible for owned completion. No cleanup/backfill. |
| Ownership graph | Valid request/state/job and attempt/build/run atomic insertion; missing partner fails at COMMIT; two runs per attempt, two attempts for same run, wrong tenant/source/config/job/request, owner reassignment and duplicate attempt/fence rejected. |
| State/timestamp constraints | Invalid running/terminal finish time/error/retry combinations, counter mirrors, cancelled metadata, retry budget/overflow and competing running/succeeded attempts; historical attempts remain valid when current job generation advances. |
| Canonical persistence | Nested/escaped duplicate keys, malformed UTF-8/BOM/surrogates, floats/negative floating zero/nonfinite values, integer bounds, depth/byte caps, canonical field order/null/default reconstruction, wrong row/tenant/source/config/policy fingerprints; no JSONB-text hashing. |
| Binary vectors | M1 exact hash vectors, signed-zero preservation in authoritative BLOB/BYTEA, correct lengths, finite/subnormal/overflow cases; actual pgvector read-back matrix records adapter/version and zero-equivalence policy. M2 verified statuses/ready remain prohibited even if numeric read-back succeeds. |
| Manifests/counts | Durable round-trip of plans/manifests within the proposed storage profile; valid M1 DTOs whose metadata/escaping exceed that profile are explicitly rejected before artifact/provider work, not truncated; unknown schema/storage policy rejected; write-once plan; actual fields absent until future complete; direct SQL premature success/complete/ready/readback verification rejected. |
| Budgets | Snapshot consistency, nonnegative/reserved+consumed bounds, immutable ceilings/op idempotency, reservation timestamp/status shapes and no dispatch without future authority. Future cross-row conservation is not claimed tested by CHECKs. |
| Restricted PostgreSQL | Same-tenant SELECT/INSERT; denial of cross-tenant/missing-context writes, UPDATE/DELETE/DDL/extra grants; preserve all existing source/identity/security privileges. Use separate runtime credentials or explicitly disclose SET ROLE scope. |
| SQLite adapter | FK-on commit cycles, fragment rollback, FK-off owned writes denied, unchanged global legacy behavior, JSON/BLOB exact round-trip and no table rebuild/data changes. |
| Rollback/replay/concurrency | Inject failure after indexes/tables/guards; entire migration/ledger rollback; replay no changes; two connections serialize migration; concurrent duplicate graph insertion resolved without orphan/adoption races. |
| Regressions | Existing 87 M1 tests and original knowledge lifecycle suites remain green; owner's baseline diagnostic file unchanged; full relevant suite before acceptance. No runtime/route/provider integration qualification claimed. |

Raw test evidence belongs outside tracked runtime databases/source data. Production role/pooling, real provider semantics and capacity remain separate. Blocking gates cannot be waived by calling SQLite tests PostgreSQL qualification.

## 13. Proposed implementation file inventory

Only after owner approval, candidate M2 changes:

| File | Proposed responsibility |
|---|---|
| `db/knowledge_processing_models.py` (new) | Six proposed tables/candidate keys and schema constraints. |
| `db/models.py` / `db/knowledge_models.py` | Register sidecar models and candidate indexes; no source/lifecycle field rewrite. |
| `db/migrations_v7.py` (new, name conditional) | Additive ordered migration, RLS/grants/ownership/readiness guards and SQLite adapter; no cleanup/backfill. |
| `db/migrate.py` | Registry/bootstrap exclusions and verification integration; historical migration files unchanged. |
| `controlplane/knowledge_processing/canonical.py` | Append explicitly reviewed policy/enqueue/run-manifest domain registrations; preserve all existing M1 domain semantics/golden hashes. |
| `controlplane/knowledge_processing/persistence_codec.py` (new) | Pure duplicate-aware bounded canonical DTO/policy/manifest/binary codecs; no repository, DB sessions, workers or providers. |
| `tests/platform/test_knowledge_processing_schema.py` (new) | Portable schema, cycle, upgrade and immutability tests. |
| `tests/platform/test_knowledge_processing_schema_postgres.py` (new) | Guarded disposable PostgreSQL migration/RLS/constraint/vector tests. |
| `tests/platform/test_knowledge_processing_persistence_codec.py` (new) | Canonical reconstruction, duplicate keys, binary hashes and envelope tests. |
| Scoped historical fixture setup only, if needed | Preserve 006-only assertions against revision 006; qualify current-schema ownership separately. |
| BE-02 M2 qualification documentation | Actual commands/roles/counts/limits and immutable legacy evidence. |

Do not change M1 fingerprint semantics or generic input loading silently. A duplicate-aware persistence boundary is additive; real caller integration occurs only when separately authorized. No frontend, Shopify, agent/financial execution, source/publication services or hosting changes are in this inventory.

## 14. Review decisions, risks and stop boundary

Selected/resolved for review:

- Preserve every existing 006 record via sidecars; freeze unowned records and prohibit retrospective adoption. No synthetic attempt backfill or cleanup required.
- Bidirectional deferred FKs enforce exactly one build/run per new attempt; native SQLite FK-on is mandatory for owned writes.
- Persist exact canonical TEXT, validate duplicates before lossy decoding, and reconstruct fingerprints through accepted M1 contracts plus separately versioned operational/run-manifest envelopes.
- Preserve original M1 binary float32 hashes in immutable sidecars; allow only explicitly recorded signed-zero equivalence on pgvector read-back, never silent hash replacement.
- Prohibit all new readiness/success/readback-verified markers until qualified later code and migration exist.

Owner review still required before implementation:

- Accept six-table sidecar complexity and strict request/build/artifact-first insertion order, rather than nullable owner columns/backfill.
- Accept SELECT/INSERT-only M2 runtime grants and read-only legacy rows; future mutation/purge privileges need new review.
- Approve execution-policy/enqueue/run-manifest DTO/domain versions and logical-job budget semantics; max-attempt/time values remain test configuration, not defaults.
- Accept application-codec canonical conformance with SQL structural checks, or require a different DB-only enforcement design. Duplicate keys cannot be recovered after JSONB normalization.
- Validate proposed manifest size ceilings and exact reader/pgvector signed-zero policy in disposable PostgreSQL tests; no current qualification claimed.
- Reconcile guarded old-schema fixtures with 007 behavior without weakening assertions; account for candidate-index build locks and migration time on large deployments.
- Future purge must remove this deferred ownership graph safely and handle ready/unowned retention. No automatic delete exception is included in M2; existing lifecycle contracts remain unchanged.

This document and the separate M1 acceptance record are the only deliverables of this pass. No migration code, schema execution, provider call, source service change or M3–M9 work was performed. Stop for owner review.
