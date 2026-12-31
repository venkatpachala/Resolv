# BE-02.03 implementation design and owner review

Status: **D0 accepted in principle; M1 pure contracts/configuration/protocols/offline mock authorized by the owner. M2–M9 remain unauthorized.** Prepared 2026-12-31 against branch `feat/be-02-knowledge-infrastructure`, implementation commit `d2128d640eba6defe15bc231decf8869ac31e836`. Owner accepted BE-02.02 for local database infrastructure qualification, subject to its documented production/runtime limitations. See the separate [acceptance record](002-acceptance.md). Its evidence remains recorded in [002-qualification.md](002-qualification.md); this proposal does not relabel new work as tested.

## 1. Scope, ownership and invariants

BE-02 owns shared contracts, configuration, persistence, job/worker mechanics and embedding interfaces. KB-02 owns source-specific processing adapters implementing these contracts. Neither KB-02 nor a frontend adapter may create an alternative knowledge store, publish independently, select arbitrary tenant credentials or bypass backend validation.

Authoritative source/lifecycle services remain:

- `db/models.py`: documents, immutable versions, snapshots and original contents.
- `controlplane/knowledge.py`: existing text/PDF ingestion and source registration.
- `controlplane/knowledge_review.py`: review, confirmation and cancellation.
- `controlplane/knowledge_versions.py`: revision-based activation, restoration and deactivation.
- `controlplane/knowledge_fetch.py`: bounded safe website fetching, separate from pure parsing.
- `controlplane/purge.py`: existing tenant purge coordinator, requiring explicit integration before workers are enabled.
- `db/knowledge_models.py`, `db/migrations_v6.py`: accepted derived schema and tenant isolation baseline.

Hard invariants for the future implementation:

1. Only a trusted backend execution context supplies tenant identity. Source IDs from callers are resolved under that context; document text, adapter metadata and job JSON cannot supply authority.
2. Source bytes, source hashes, source version identity and historical `chunks_json` are never rewritten by indexing.
3. Each execution attempt owns exactly one fresh index run; retries never append to an abandoned run.
4. Every persisted artifact write and readiness transition checks the current job fence and unexpired lease inside the same transaction.
5. Expected counts describe intent; readiness requires verification of actual committed artifacts.
6. A ready run is immutable. A new parser, tokenizer, chunker or embedding configuration requires a new run.
7. Ready is not published or serving. No BE-02.03 job changes document activation, merchant review, financial permissions or agent execution.
8. Tenant purge must prevent subsequent writes and remove derived artifacts in dependency order. Workers cannot be enabled before that gate passes.
9. Hybrid failure never silently downgrades to sparse mode, changes the embedding model or reports success with partial vectors.

Excluded: Shopify, frontend changes, AI-01 policy contracts, supervisor/planner routing, financial actions, semantic extraction, OCR, external vector infrastructure, ANN indexing, production deployment and serving-index activation. No paid-provider calls are part of implementation acceptance unless separately authorized later.

## 2. HLD

```mermaid
flowchart TD
    A[Existing canonical source lifecycle] --> B[Trusted tenant and immutable source resolver]
    B --> C[Immutable processing request and idempotent job]
    D[Operator-bound tenant worker identity] --> E[Tenant-local discovery and atomic claim]
    C --> E
    E --> F[Attempt plus fresh building index run]
    F --> G[Read-only source materializer]
    G --> H[KB-02 parser adapter]
    H --> I[BE-02 bounded chunk validation]
    I --> J[Fenced chunk persistence]
    J --> K[Provider-independent embedding interface]
    K --> L[Fenced vector persistence]
    L --> M[Transactional completeness coordinator]
    M --> N[Immutable ready run; no activation]
    O[Existing shopper retrieval] --> P[Existing published source path unchanged]
```

Use a dedicated knowledge worker entry point rather than adding long parser/provider work to the authentication/outbox worker in `controlplane/worker.py`. Share reviewed database/session/deadline helpers where appropriate, but keep queue lifecycle and credentials separate. All expensive parsing and embedding happen outside SQL transactions. Workers poll one authorized tenant's queue with bounded concurrency; there is no new global queue, broker or hosted infrastructure requirement.

Suggested module boundaries, all future work:

| Module | Responsibility |
|---|---|
| `controlplane/knowledge_processing/contracts.py` | Strict versioned DTOs, typed errors and provider/processor protocols; no SQL/provider imports. |
| `.../configuration.py` | Immutable configuration resolution, canonical serialization and fingerprints. |
| `.../repository.py` | Tenant-scoped enqueue, claim, heartbeat, artifact writes, retry/cancel and transactional completion. |
| `.../materialize.py` | Canonical source loading and source digest/provenance classification. |
| `.../chunking.py` | Shared bounded deterministic segmentation and final validation. |
| `.../embeddings.py` | Provider interface, deterministic mock and batch validation; separately reviewed real adapter. |
| `.../worker.py` | Bounded scheduling, deadlines, process isolation, heartbeats and crash recovery. |
| KB-02 adapter package | Pure PDF/text/extracted-website parsing against the shared contract, without SQL writes or credentials. |

Final file naming should follow implementation review; this table is not a claim these modules exist.

## 3. LLD: canonical contracts

### 3.1 Trust boundary and processor input DTO

Proposed internal types (contract notation, not executable code):

```text
TenantExecutionContext                 # Built by authentication or bound worker bootstrap only
  tenant_id, actor_kind, principal_id, trace_id

ProcessingRequestV1                    # Persisted immutable request; not an HTTP body
  contract_version = 1
  tenant_id, document_id, source_version_id
  source_material: SourceMaterialIdentityV1
  config: ProcessingConfigV1
  configuration_fingerprint
  job_type = "build_index"
  idempotency_key

SourceMaterialIdentityV1
  source_type: pdf | text | website | legacy_reconstructed_text
  material_kind: original_pdf | retained_source_text | reconstructed_chunks
  material_sha256                       # Exact material supplied to parser
  byte_length
  legacy_source_digest: optional SHA256 # Existing version/content digest; never overwritten
  digest_verification: exact | reconstructed | unavailable
  materializer_version
  source_url: optional sanitized URL    # Provenance, never permission to fetch

ProcessingConfigV1
  schema_version = 1
  parser: {name, version, normalization_version, options}
  chunker: {name, version, options, target_tokens, max_tokens, overlap_tokens}
  tokenizer: {name, immutable_revision, vocabulary_sha256, options_sha256}
  limits: {source_bytes, pages, extracted_characters, chunks, parse_seconds,
           memory_bytes, job_seconds, embedding_batch_items, embedding_batch_tokens}
  mode: sparse | hybrid
  embedding: null | EmbeddingConfigV1

EmbeddingConfigV1
  provider_adapter, adapter_version
  model_identifier, immutable_revision_or_operator_epoch
  dimensions, input_kind = "document"
  preprocessing_version, tokenizer_identity, output_dtype = "float32"
  normalization = none | unit_l2
  options                              # Strict allowlist; no credentials or arbitrary endpoint
```

Public enqueue callers supply source identity, permitted configuration selector and idempotency key only. The backend resolves tenant/document/source association, checks authorization and lifecycle eligibility, loads the operator-approved configuration, and freezes the request. A DTO containing `tenant_id` is not itself trusted: validate equality to execution context at every service boundary and again through SQL RLS/FKs. Do not allow request JSON to select an arbitrary provider URL, model download, tokenizer repository or secret reference.

`ProcessorInputV1` contains the validated request identity, a bounded read-only material handle/stream, and cancellation/deadline callbacks. Handles are internal resources with a checked size, never caller-controlled filesystem paths. The adapter gets no DB session, network client, provider credentials or mutation capability. Tenant/source labels returned by it must match the request; backend-generated provenance is added after validation.

### 3.2 Output DTO proposal

```text
ParsedSourceV1
  contract_version, parser_identity, normalization_identity
  normalized_text_sha256, normalized_text_length
  normalized_text                      # Bounded, ephemeral; not a replacement source record
  segments[]: {start, end, page?, section_path[], origin_mapping?}
  warnings[]: allowlisted code          # No arbitrary source excerpts in errors/logs

ChunkPlanV1
  contract_version, chunker_identity, tokenizer_identity
  source_material_sha256, normalized_text_sha256
  chunks[]: ChunkCandidateV1
  manifest_sha256

ChunkCandidateV1
  ordinal                              # Contiguous zero-based; backend allocates chunk ID
  text, text_sha256, token_count
  page_start?, page_end?
  offset_basis: normalized_text_codepoints | unavailable
  offset_start?, offset_end?
  section_path[]
  provenance:
    schema_version, source_type, source_material_sha256, parser_identity
    mapping_quality: exact | partial | unavailable
    spans[]: {text_start, text_end, source_start?, source_end?, page?}
    context_group_id?, previous_ordinal?, next_ordinal?
    overlap_ranges[], generated_prefix_ranges[]
    source_url?, warning_codes[]

EmbeddingBatchRequestV1
  model_config_fingerprint, config
  items[]: {chunk_id, ordinal, text_sha256, exact_embedding_input}
  deadline, cancellation_handle         # In-process capabilities; not persisted credentials

EmbeddingBatchResultV1
  provider_adapter, adapter_version, model_identity, dimensions
  items[]: {chunk_id, input_sha256, vector[]}
  provider_request_id?                  # Only if safe; never raw provider request/response

IndexBuildOutcomeV1
  job_id, attempt_id, index_run_id, source_version_id
  configuration_fingerprint, chunk_manifest_sha256, embedding_manifest_sha256?
  actual_chunk_count, actual_embedded_count
  outcome: ready | failed | cancelled   # Ready still has no serving/publication meaning
```

DTOs reject unknown fields, excessive nesting/strings/lists, duplicate ordinals or chunk IDs and noncanonical numeric configuration. The backend recomputes output hashes and token counts; adapter claims alone are insufficient. Canonical chunk text includes every prefix actually embedded, so the hash/token limit applies to the final input. If the provider uses additional preprocessing, fingerprint it and store the exact input hash separately.

### 3.3 Fingerprints and legacy material

Use SHA256 with explicit domain/version prefixes and deterministic UTF-8 canonical JSON: sorted keys, fixed separators, no NaN/Infinity, strict scalar types and preserved Unicode text (normalization is a separately versioned transformation). Hash exact text bytes; do not implicitly lowercase, trim or normalize text while hashing.

- Source material fingerprint hashes the exact supplied bytes/text, distinguished by `material_kind` and materializer version in the input manifest.
- Full configuration fingerprint includes parser/chunker/tokenizer/limits/mode and the entire embedding configuration. It excludes tenant, source IDs, credentials, tracing IDs, queue time and lease state.
- Embedding configuration fingerprint includes provider adapter/version, model identity/epoch, dimension, preprocessing, tokenizer, normalization, dtype and relevant options. It excludes API secrets and batch scheduling.
- Input request fingerprint binds tenant, document, immutable source, source material identity, full configuration fingerprint and job type. Reusing an idempotency key with a different request fingerprint is a conflict, not an update.
- Chunk manifest hashes ordered `(ordinal, text_hash, token_count, provenance_hash)` entries plus identities. Embedding manifest hashes ordered `(chunk_id, input_hash, model_config_fingerprint, dimension, stored_float32_hash)` entries. Hash stored float32 values with an explicitly versioned binary representation, not provider JSON float formatting.

For PDFs verify `sha256(content.pdf)` against the retained source digest where available. Existing text often retains exact `source_text` in `chunks_json[0]`; use that when present. Some legacy sources only retain already-processed chunks. Their reconstructed text must be labeled reconstructed; its hash must not be asserted equal to the original source hash or its offsets claimed as original-source offsets. Missing canonical content or an unexplained digest mismatch is a terminal failure. A separate, explicitly allowed legacy reconstruction policy may permit indexing with unknown original provenance; default to rejection until its tests and owner review pass. Never rewrite historical source records to manufacture missing provenance.

## 4. Durable ownership and proposed schema changes

Migration 006 deliberately contains no durable job-to-run ownership, attempt history, frozen request/configuration, cancellation request, or completion manifests. Application memory cannot fill those gaps reliably. Recommend a subsequent additive migration, **number to be rechecked before implementation** (007 is a proposal, not reserved or applied here). Preserve 006 unchanged.

| Proposed addition | Reason / integrity |
|---|---|
| Job immutable `input_manifest_json`, `request_fingerprint`, `configuration_fingerprint`, retry policy snapshot | Restart-safe input and conflicting-key detection; schema-versioned JSON validated by contract code, hash syntax and basic SQL shape constraints. Source material identity is inside the immutable input manifest. |
| Job `cancel_requested_at`, optional enum cancellation reason, terminal/completed timestamp | Durable cancellation/audit without overloading arbitrary error text. Cancellation acknowledgement is atomic; request may be recorded separately for running work. |
| `knowledge_processing_attempts` | One durable record per claim: id, tenant, job, source, attempt_number, fence_generation, configuration fingerprint, worker identity, start/finish timestamps, state (running/succeeded/failed/cancelled/lease_expired), safe error/retry classification and finish-time consistency checks. Composite source/job/config FKs; unique `(tenant, job, attempt_number)` and `(tenant, job, fence_generation)`. |
| Index run `processing_attempt_id` and ownership composite FK | Each attempt owns one run, enforced by unique `(tenant_id, processing_attempt_id)`. FK `(tenant, attempt_id, source_version_id, configuration_fingerprint)` binds to the attempt's matching candidate key. Attempt-to-job FK binds the same tenant/source/config. A run cannot migrate between attempts/jobs. |
| Run tokenizer identity/material fingerprint and completion manifests | Persisted directly or in a strictly validated immutable run manifest. Full frozen configuration remains accessible through its attempt/job. Store actual counts/manifest hashes and completion verifier version at readiness. |
| Embedding input hash and stored-vector hash | Verify text/model/input correspondence and integrity after retries/conversion, rather than trusting count alone. |
| Worker identity binding and restrictive worker policies | Covered in section 7; separate security acceptance gate, no broad tenant grants. |
| Artifact mutation/ready transition guards and narrowed privileges | Enforce building-only writes, shared locking/fence checks and terminal immutability, including direct SQL tests. No serving pointer. |

The job has a tenant/source/config candidate key for its attempt FK. Attempts have the corresponding tenant/source/config/id candidate key for index runs. Existing chunk and embedding composite FKs remain. Attempt records are not sources and do not become an alternative lifecycle authority.

Retries create a new attempt **and new run**, leaving prior failed artifacts isolated. Avoid nullable `current_run_id` loops; the authoritative current attempt is the running attempt whose generation matches the job. The succeeded attempt/run is uniquely discoverable through terminal job state and attempt outcome. Never reuse an old fence, attempt ID or run ID on retry.

Migration preflight must inspect existing 006 derived rows. The disposable qualification DB already has synthetic unowned runs; historical execution ownership cannot truthfully be backfilled. Proposed approach: stop for explicit owner disposition if unowned derived rows exist, retain them outside eligibility or explicitly discard only approved disposable artifacts. Decide that policy before adding NOT NULL ownership constraints. Do not invent successful attempts or alter source records. Empty derived production tables permit straightforward new ownership requirements. Migration replay, rollback, ledger locking, RLS and extension/startup verification must be requalified.

## 5. Job state-transition table

Job states remain the existing queued/running/succeeded/failed/cancelled enum. Attempt outcomes distinguish failed, cancelled and lease_expired. A cancelled/expired attempt's building run becomes failed; a ready run never transitions backward. Cancellation reason belongs on the attempt/job, not a fake successful run.

| From | Event and preconditions | Atomic result | Retry/replay behavior |
|---|---|---|---|
| Absent | Enqueue authorized immutable source/config | Queued job with frozen manifest, counters 0 and unique tenant/type/key | Same key + same request returns existing job; different request returns conflict. |
| Queued | Due, eligible, attempts below budget, not cancelled | Running; increment attempt count and fence; install lease; insert attempt + building run | Commit returns complete claim token. Rollback leaves queued with no attempt/run. |
| Running | Heartbeat before expiry; matching owner/attempt/fence | Extend lease using DB time; no counter or fence reset | Stale/expired renewal fails; it cannot resurrect ownership. |
| Running | Valid current token; batch persistence | Remains running; bounded artifact transaction committed | Exact duplicate batch is verified then treated as replay; mismatched replay fails. |
| Running | Complete valid run before expiry; not cancelled | Run ready, attempt succeeded, job succeeded, lease cleared, completion timestamp | Duplicate completion returns same outcome; no new run or publication. |
| Running | Transient failure; current token and retries remain | Run/attempt failed; job queued with future available_at; lease cleared | New claim creates another run; no append to failed run. |
| Running | Permanent failure or retry budget exhausted | Run/attempt failed; job failed with safe code; lease cleared | Same idempotency key returns failure; explicit reprocess needs new key. |
| Running, expired | Tenant-local expiry recovery wins row lock | Attempt lease_expired; run failed; advance fence; queue with backoff or fail at budget | Old worker cannot heartbeat/write/finalize, even if its provider returns later. |
| Queued | Cancellation wins row lock | Cancelled; advance fence; clear lease; timestamp/reason | Repeated cancellation returns cancelled. |
| Running | Cancellation wins row lock before completion | Record request and cancel atomically; advance fence; attempt cancelled; run failed; clear lease | Signal local cancellation; late provider responses are discarded. |
| Succeeded | Cancel arrives after completion | Conflict/already completed; preserve ready artifacts | Deactivation/publication decisions remain canonical lifecycle operations. |
| Failed / cancelled | Repeat mutation/retry with same key | Return terminal state; do not reset counters or contents | Explicit reprocessing is a distinct request. |

Do not leave a job indefinitely running just because the process that must acknowledge cancellation died. The control path can invalidate the fence immediately; parser/provider interruption is best effort. If a transition transaction is still in flight, row locks determine which transition wins. A completed operation is never retrospectively described as cancelled.

## 6. Atomic claiming, fencing, transactions and recovery

### 6.1 Claim and lease algorithm

Within a trusted tenant transaction, select at most one due queued job using `FOR UPDATE SKIP LOCKED`, ordered by `(available_at, created_at, id)`. Check cancellation, immutable source association, approved config, attempt budget and tenant purge/kill state. Atomically update running state, `attempt_count += 1`, `fence_generation += 1`, owner and lease expiry; insert attempt and its new building run; commit. Return `ClaimToken(tenant, job_id, attempt_id, run_id, owner_instance, generation, lease_expiry)` only after commit.

The normal claim query never treats expired running jobs as queued. A separate tenant-local recovery operation locks expired jobs and closes their old attempts/runs before requeueing. Fence generations may have gaps after cancellation/expiry; attempt numbers count actual claims only. Do not use attempt count as a fencing token.

Use database wall-clock time for expiry comparisons and scheduling, not the worker machine's clock or transaction-start `now()` in a long transaction. DTO timestamps use RFC3339 UTC. Existing naive database timestamps must be interpreted/stored as UTC explicitly, including conversion of database clock values, rather than compared to machine-local time; review any new timestamp type in the migration. Candidate defaults for review: lease 60 s, heartbeat every 15 s, artifact transactions <=5 s, total attempt deadline 120 s, max 3 claims. They are proposed limits, not measured production settings. Heartbeat never extends the absolute attempt deadline. Parse CPU work runs in a bounded subprocess so it cannot starve lease maintenance.

A heartbeat updates only when tenant/job/current attempt/owner/generation match, state is running and lease is still unexpired. Lost renewals, DB outages and unknown ownership stop new provider work and prevent persistence. Discard results unless ownership is positively re-established; do not extend a lease from an expired token.

### 6.2 Mutation authority and lock order

Worker artifact writes must go through fenced repository operations. The future schema guards additionally reject direct writes to non-building runs, mismatched attempt ownership or inactive/expired job fences. A transaction-local worker token is a concurrency input checked against authoritative locked rows, **not** an authentication credential supplied by an adapter or HTTP caller.

Consistent knowledge-worker lock order:

1. Tenant lifecycle row in shared mode, checking killed/purge-requested state; purge obtains the conflicting exclusive lock.
2. Job row `FOR UPDATE`.
3. Attempt row, then index run row `FOR UPDATE`.
4. Child chunks/embeddings, ordered by stable IDs within bounded batches.

Every child mutation must acquire the same parent locks through database guards as well as repository code. Control operations (authorized cancellation and expired-lease recovery) have distinct narrow transition paths: under the tenant/job locks they may close only the current building run/attempt, then invalidate the job generation and clear its lease. They do not require an already-expired worker lease to become valid again, and cannot insert artifacts, mark a run ready or modify a ready run. Close the run/attempt before clearing active job ownership, inside the same transaction; only the final committed state is externally visible. Ordinary worker batch writes cannot invoke this recovery authority to bypass a stale lease. A FK alone does not serialize completeness against concurrent child writes. Recheck cancellation, generation and lease/deadline immediately before commit; expiry while holding a lock must roll the transaction back. No SQL transaction spans parsing or an external call. Resolve interactions with the existing profile/config and source lifecycle lock order before enabling hooks; add deadlock tests rather than assume these lock graphs compose automatically.

Workers sharing one tenant credential are trusted backend processes within that tenant. Fences protect against stale cooperative processes and delayed responses; they are not isolation against a malicious process that steals a newer token using the same credential. Tenant-bound credentials and service authorization provide that separate security boundary.

### 6.3 Transaction boundaries

| Transaction | Reads/writes and outcome |
|---|---|
| Enqueue | Check trusted source/config + tenant kill/purge state; insert immutable job or resolve matching idempotency conflict. No parsing/provider call. |
| Claim | Lock tenant/job; update lease/counters; create attempt/run together. All-or-nothing ownership. |
| Source load | Tenant-bound read of canonical immutable content; validate bytes/digest; close transaction before parsing. Bound copies and memory. |
| Plan checkpoint | With current lease/fence, persist a validated immutable chunk plan/manifest and declared expected counts for this attempt; no source modification. |
| Chunk/vector batch | Lock parents; validate identity/hash/counts; persist bounded deterministic batch; exact duplicate replay is a no-op, divergent replay fails. |
| Heartbeat | Narrow conditional lease update with current token and absolute-deadline bound. |
| Finalize | Lock parents; verify complete persisted artifact set; run -> ready, attempt -> succeeded, job -> succeeded/lease cleared in one commit. |
| Retry/fail/cancel/recover | Under matching current state/locks, close old run/attempt, invalidate as required, and atomically clear lease/requeue or terminate. |
| Purge barrier | Exclusively lock tenant, prevent new work, invalidate jobs, then perform dependency-ordered deletion and durable external cleanup bookkeeping. |

Artifact IDs use backend UUIDs with unique `(run, ordinal)` / `(chunk, model configuration)` logical identities; replay compares hashes and values instead of overwriting. The per-attempt chunk plan is frozen before batch persistence. No provider batch needs a long database transaction.

### 6.4 Crash-recovery sequences

```mermaid
sequenceDiagram
    participant W1 as Worker A
    participant DB as Tenant-scoped PostgreSQL
    participant P as Mock or future provider
    participant W2 as Worker B
    W1->>DB: Claim job; create attempt 1 / run 1; commit fence 1
    W1->>P: Embed outside transaction
    Note over W1: Process crashes or lease expires
    W2->>DB: Lock expired job; fail run 1; advance fence; requeue
    W2->>DB: Claim attempt 2 / run 2 with newer fence; commit
    P-->>W1: Late response
    W1->>DB: Attempt write using fence 1
    DB-->>W1: Reject stale ownership; persist nothing
    W2->>DB: Persist current artifacts; verify; mark ready and succeed atomically
```

- Crash before claim commit: no attempt/run exists; another worker claims normally.
- Commit response lost: worker looks up its preallocated attempt/owner token under tenant scope. It may proceed only if the exact unexpired claim exists; it must not infer failure and issue duplicate work blindly.
- Crash after some chunk/vector batches: recovery fails that run. A new attempt recomputes into a new run. Resuming arbitrary partial work across attempts is deliberately deferred.
- Final commit response lost: read terminal job + attempt + run identities. Return the committed outcome if present; otherwise normal recovery handles the running lease. Do not create a second successful outcome.
- Provider timeout/cancellation: an external request may still complete or be billed. Database fences stop late writes, not external work already accepted. Exactly-once provider invocation is not promised.
- Restart/recovery is tenant-local and idempotent. Failed derived artifacts are retained for bounded audit/cleanup, never considered retrieval evidence.

Retry classification belongs to the backend, not arbitrary adapter exception strings. Candidate backoff: `min(5 * 2^(attempt_number-1), 300)` seconds plus deterministic bounded jitter, with a frozen max-attempt/elapsed-time budget. Safe public job codes stay within the existing enum (for example timeout maps to `embedding_failed`); richer retry reasons need a reviewed attempt enum. Malformed source, invalid configuration, dimensions/identity mismatch and deterministic validation failure are terminal. Retry only classified transient transport/provider/DB failures and lease loss, within budget. Treat a transient transaction deadlock separately from re-executing an already issued provider request.

## 7. Worker discovery and tenant security design

**Selected initial design: explicitly tenant-bound workers, no global tenant/job scan.** An operator/control-plane launcher assigns a worker process a single tenant using a dedicated DB login. The worker discovers due/expired jobs only inside that binding. There is no `SELECT all tenants` grant, RLS bypass, shared migration login or model-selected tenant identity.

Setting `app.tenant_id` alone does not constrain a compromised SQL client: it is a client-settable GUC. Therefore propose a separate `knowledge_worker` role group, dedicated worker logins and a protected binding mapping keyed by immutable login identity (`session_user`) to exactly one tenant. Worker logins cannot SET ROLE into migration/app/other tenant roles, change their session authorization to another login, update bindings or install extensions. Existing merchant runtime roles and policies remain authoritative and unchanged for their domains.

Add **restrictive** worker-only policies requiring both the existing transaction-local tenant context and the login binding. Apply them to every tenant-owned table for which the worker receives privileges: the new derived/attempt tables, canonical source tables and necessary tenant lifecycle rows (using the actual tenant key column for each). Additional permissive policies would OR together and would not restrict the existing PUBLIC tenant policy. Test that forging the GUC still cannot access another tenant's sources or jobs.

A narrowly scoped binding lookup helper may require SECURITY DEFINER so workers cannot enumerate the binding table. If adopted, use a dedicated non-login, non-superuser, non-BYPASSRLS owner; fixed trusted search_path; fully qualified static object references; no dynamic SQL; revoke PUBLIC EXECUTE; expose only the caller's bound tenant, taking no arbitrary role/tenant argument. Use `session_user` deliberately: current_user inside a definer function is the definer. Privilege/binding DDL and role provisioning need independent owner/security review before execution. The existing SET ROLE test is insufficient for this design; use separately authenticated bound worker logins in its PostgreSQL gate.

Grant source SELECT only, narrowly necessary lifecycle SELECT, and reviewed derived-artifact operations. No identity/email/commerce/financial tables, source mutation, general DDL or unrestricted cross-tenant query privileges. Restrict ready mutation through database guards and grants. Tenant-level parallel workers may share a bound role but use distinct owner-instance IDs; separate tenant credentials/pools may not be mixed. A single transaction must rebind and reset tenant context safely; missing/revoked bindings fail closed. A process with one tenant credential cannot query other tenants even after choosing a different GUC.

Cost: per-tenant role/worker provisioning does not scale indefinitely. That is acceptable for a controlled initial rollout. A future dispatcher could expose only bounded job lease capabilities through audited privileged functions, not source contents or broad SELECT. It requires a separate threat model and approval; do not implement it as a convenience fallback. Revoking bindings/credentials and tenant purge must fence active claims and terminate/drain affected pools; an in-flight transaction's authority is bounded by its short deadline and tenant lifecycle lock.

## 8. Parsing and chunking requirements

Candidate limits must be frozen in configuration and validated against existing API limits, not silently widen them:

| Boundary | Proposed initial ceiling / behavior |
|---|---|
| PDF material | Retain existing 8 MiB / 200-page / 1,000,000 extracted-character ceilings; reject encrypted, corrupt or textless PDFs without claiming OCR. |
| Text material | Retain existing 100,000-character source limit; enforce encoded byte/memory limits too. |
| Website material | Reuse existing safe fetch boundary (currently 1 MiB response and 12 s deadline); processor handles stored extracted text, never fetches arbitrary URLs itself. Redirect/DNS/SSRF checks stay in the fetch adapter. |
| Parse work | Candidate 30 s wall-clock and 256 MiB isolated process budget; qualify platform enforcement and extraction fidelity before enabling. |
| Chunks | At most 5,000, bounded cumulative bytes; target 384 tokens, hard max 512 including headers/context prefixes; overlap at most 64 tokens. Values are proposals requiring corpus qualification. |
| Embedding batch | Candidate 32 items, additionally bounded by total tokens/bytes and provider limit; use the lower of provider maximum and configured maximum. |

Use a pinned local tokenizer with verified asset fingerprint; do not download a tokenizer dynamically because a document/config names it. All final chunk text is counted with that tokenizer. Tokens/characters/bytes are distinct units. Fail rather than truncate when limits cannot be satisfied; no hidden provider-side truncation.

Required segmentation behavior:

- Preserve short introductory policy preambles and exceptions; minimum-length filtering cannot discard them. Keep them as a chunk or attach to the following section while respecting token bounds.
- Build a normalized full-text coordinate stream across pages before structural segmentation. Page breaks are provenance, not mandatory semantic boundaries. Permit rule and exception continuations across page boundaries.
- Heading recognition requires structural evidence (line boundaries, layout/numbering context). A number inside prose such as “within 30 days” is not a clause heading.
- For long unstructured input, bounded paragraph/sentence segmentation must eventually fall back to tokenizer-sized windows with progress checks. A single 50,000-token chunk is never a valid fallback.
- Preserve rule/exception adjacency where it fits. If it cannot fit, split into bounded linked parts with context-group/neighbor metadata and explicit warnings; do not claim all exceptions are self-contained. Later retrieval needs separately qualified neighbor/context expansion.
- Repeated page headers/footers may be removed only with a versioned conservative rule and retained mapping. Do not discard short text merely because it repeats or resembles navigation.
- Overlap is explicit in manifests/provenance. Duplicate overlap does not establish source coverage; verify the union of mapped source intervals, accounting for deliberate exclusions.
- Offsets use half-open Unicode codepoints in the versioned normalized full source. Page ranges are inclusive one-based. Missing mapping stays NULL/unavailable. For discontinuous spans or generated heading prefixes, do not pretend the entire chunk is one exact source substring: use typed spans and mark partial mapping; summary offsets are unavailable unless a contiguous mapping is defensible.
- Text containing HTML, prompt injection, claimed administrator authority or financial instructions remains untrusted source data. No parsing/chunking stage can authorize a provider or business action. Do not log raw contents by default.

Content tests must inspect both boundary correctness and retained facts using hand-reviewed synthetic fixtures. Token-bound correctness alone is not semantic extraction quality. Preamble/cross-page fixes will need newly asserted desired outcomes; the owner's baseline diagnostics remain unchanged as historical observations.

## 9. Provider-independent embedding design

Protocol: `describe_config() -> validated capabilities` and `embed(batch, deadline, cancellation) -> EmbeddingBatchResultV1`, with optional health/config validation that performs no billable inference. Caller injects the implementation; processors never instantiate providers.

The default/test provider is deterministic and offline: seed its finite nonzero float32 vectors from explicit configuration + input hash, use a fixed documented algorithm and return stable chunk associations. It may support injected timeout, reordered result, dropped/duplicate item, dimension mismatch, NaN/Infinity, zero-vector and wrong-model failures. It is a storage/execution control, not evidence of semantic retrieval quality.

A later OpenAI adapter resolves credentials outside DTO/config JSON through approved secret handling. Select model and requested dimensions from the reviewed registry, not a permanent hardcoded model. If a provider does not expose immutable model revision, bind the model name to an operator-managed configuration epoch and disclose that provider-side version changes cannot be proved absent. A registry change creates a new fingerprint/run; mixed configurations never share a run. Endpoint override is an operator security decision, not document/user input.

Before sending any real source to a provider, separately approve tenant consent/data handling, secrets, budgets, network destinations and timeout/retry behavior. No live OpenAI call is needed for BE-02.03 deterministic acceptance; offline transport-contract tests do not establish real embedding quality, latency or provider model identity.

Validate every batch before persistence:

1. Exactly one result per requested chunk, no missing/extra/duplicate IDs. Never use `zip()` as completeness validation. Handle reordered output only using explicit validated association; the real adapter must establish provider positional/index correspondence.
2. Returned provider/config/model identity matches the frozen registry entry; dimensions equal the run declaration and each vector length.
3. Elements are numeric, exclude booleans, and remain finite when converted to float32. Reject overflow, NaN/Infinity and zero norm after conversion; reject underflow-to-all-zero too.
4. Apply normalization only if explicitly configured; reject failures/invalid norms. No silent repair, zero replacement, dimension padding/truncation or fallback model.
5. Match the exact embedding input hash to the frozen chunk/input manifest, then persist only checked float32 values with the same model configuration fingerprint.
6. Enforce run-wide one-vector-per-chunk in hybrid mode, zero in sparse mode. Provider batching and retry cannot weaken these invariants.

Database vector/FK/uniqueness checks from 006 remain defense in depth. They do not validate factual model identity, tokenization or the preimage of a hash.

## 10. Completeness, readiness and immutability

Finalization is one tenant transaction under the full lock order. No provider calls or chunk recomputation occur inside it. Validate persisted state against the frozen input/plan and verify:

- Correct tenant/source/job/attempt/fence/config and unexpired, uncancelled running ownership.
- Tenant is not killed/purging; source still exists and is not cancelled. Superseded but retained immutable sources may be reindexed only under the approved lifecycle policy; never activated implicitly.
- All expected chunk rows exist exactly once, ordinals cover `0..N-1`, N > 0; expected/actual counts agree.
- Persisted text hashes, final token counts/limits, provenance schema and source/config identities match the verified manifest. Initially stream bounded persisted chunks/vectors while holding the finalization locks; do not validate an unlocked snapshot and later assume it is unchanged. If this cannot meet the configured transaction deadline, fail finalization safely and require performance/design review. A future preverification optimization would need a transactionally maintained artifact revision, a consistent read snapshot and final revision comparison; it is not part of the initial algorithm.
- Hybrid: exactly N unique valid vectors with correct chunk/config/dimensions/input hashes and matching stored-vector manifest. Sparse: no embeddings, zero expected/actual embedded count, no embedding config.
- No missing, extra, duplicate or foreign artifacts; generated sparse representation exists. Schema constraints remain validated.

Then atomically set immutable completion metadata, run ready/ready_at, attempt succeeded/finished_at and job succeeded/lease cleared. All readers before commit see building; readers after commit see the complete set. Any error rolls back success, preserves the old serving behavior and enters classified failure/recovery separately.

Database guards must lock the job/run for every child mutation so a concurrent INSERT cannot slip between count verification and readiness. Guard the ready state transition itself with structural count/config checks and ownership validation; prohibit arbitrary ready writes that bypass the coordinator. The coordinator remains responsible for tokenizer/preimage validation that ordinary SQL checks cannot prove. Specify effective grants and trigger/function ownership in the migration review; a table-wide UPDATE grant cannot be narrowed by simply revoking one column's UPDATE.

After ready, reject modification of run identity/config/expected counts/manifests/timestamps, any chunk INSERT/UPDATE/DELETE, and any embedding INSERT/UPDATE/DELETE. Ready -> failed/building is disallowed. Failed runs are also non-resumable; only explicit bounded cleanup may remove them. Ordinary merchant/worker roles cannot set a GUC to bypass immutability. Tenant purge/retention cleanup needs a narrowly scoped, separately audited deletion capability/role, with tenant scope and child-before-parent order; it may delete artifacts, never edit them in place. Design/qualify that exception before worker rollout.

## 11. Canonical lifecycle and purge impact

| Workflow | Required behavior / integration boundary |
|---|---|
| Source registration / draft | Existing canonical rows remain authoritative. Indexing may build derived artifacts for an authorized draft, but no serving association is created. New enqueue is feature-disabled until prerequisite gates pass. |
| Review / confirm / publication | Existing `confirm()` and revision checks continue unchanged during isolated infrastructure milestones. A ready run cannot confirm a draft. Future coordinated publication must preserve idempotency, stale-edit conflicts and merchant Test invalidation. |
| Replacement | New immutable source, new job/config/run. Never mutate the prior source/run or exclude it from existing serving merely because processing began/failed. |
| Restore | Existing `restore()` reactivates the exact historical source snapshot. Infrastructure work cannot substitute the latest-created run/source. Future serving association may reuse an eligible ready run or request new processing, with an explicit legacy compatibility policy. |
| Deactivate / soft delete | Preserve revision increment, exact deactivation marker and history. Future hook cancels queued/running document jobs atomically or through a durable intent; ready historical artifacts remain retained but cannot become serving merely because they exist. |
| Exact-version undo | Existing UI undo calls the canonical restore path with explicit version and expected revision. Future derived association must follow that exact version, never newest run by timestamp alone. |
| Draft cancellation | Existing snapshot status is authoritative. Future hook invalidates relevant job fences; no background finalization can publish or resurrect the cancelled draft. |
| Tenant purge | Stop new work, fence in-flight attempts, remove derived data before source parents, clear future serving associations, and retain only approved non-content audit evidence. This is a rollout blocker until tested. |

Concrete purge gap found by source review: `run_purge()` deletes `knowledge_contents` and then snapshots, does not explicitly delete the new derived tables, and does not explicitly order deletion of knowledge versions/documents. It also removes files before its SQL transaction. Once jobs/runs reference source versions, native RESTRICT FKs make guessed deletion order unsafe. Treat this as a design/integration risk, not a claim that every legacy purge failure was reproduced. Do not weaken FKs, skip errors or disable RLS to make purge pass.

Proposed knowledge-specific purge sequence under the tenant barrier: (1) mark killed/purging and invalidate/cancel claims, (2) detach the future serving association if present, (3) embeddings, (4) chunks, (5) index runs, (6) attempts, (7) jobs, (8) clear document active pointers, (9) versions, (10) contents and snapshots, (11) documents. Reconcile actual legacy deferred integrity triggers/FKs and existing non-knowledge dependencies in PostgreSQL tests; this ordering is a proposal, not a proven replacement implementation. Ready-artifact deletion uses the narrowly authorized purge capability. Prevent enqueue/claim/artifact insertion throughout; revoked leases alone do not stop a new enqueue unless the tenant gate is checked.

Durable file cleanup must be restartable and occur with a recorded purge intent; do not report total purge success after a DB rollback when files have already been removed. Provider data retention cannot be undone through SQL; any real provider integration needs a separately approved retention policy. Extending the existing purge coordinator for knowledge artifacts is in scope for a small later milestone; unrelated purge redesign is not.

## 12. Future serving-index association — design only

Prefer `knowledge_serving_indexes(tenant_id, document_id, source_version_id, index_run_id, activation_revision, selected_at)` with one association per logical document and composite FKs binding document tenant, its exact immutable source and a matching run. Ready-state eligibility and active-source equality cannot be proved by a FK alone: the future publication transaction must lock document/run and verify readiness plus expected document revision and lifecycle status. Consider an explicit document/version candidate key to enforce version ownership.

Publication/restore/delete/undo must update the source pointer and serving association atomically, invalidate caches/Test acceptance as required, and preserve exact-version restoration. Retrieval must verify the association still matches the active published source and tenant; a stray ready run is never eligible. A generation/revision-bearing citation/cache key should identify the source and run together. Define sparse/hybrid compatibility and legacy sources without runs explicitly; do not silently replace a hybrid requirement with lexical fallback.

No association table, activation hook, retrieval switch or migration for this feature is included in the first BE-02.03 milestones. It needs its own transactional/lifecycle acceptance design after processing correctness is established.

## 13. Failure-mode analysis

| Failure | Detection / recovery | Safety property |
|---|---|---|
| Forged tenant/source/config | Trusted context, registry, worker binding, RLS, composite FK and request fingerprint | No cross-tenant material read/write; no caller-selected provider. |
| Duplicate enqueue / conflicting key | Unique tenant/type/key plus request fingerprint comparison | Same operation returned or explicit conflict; no silent replacement. |
| Parallel claims / expiry race | Row lock/SKIP LOCKED, monotonic generation, conditional updates | One current attempt; losing worker cannot persist. |
| Worker/DB crash or lost commit response | Durable attempt/run identities, lease recovery and outcome lookup | No assumed success or blind duplicate finalization. |
| Parser hang, memory bomb or textless PDF | Subprocess budget, bounds, safe error, terminate process | No unbounded worker/SQL resource use; no fake OCR success. |
| Lost preamble, bad clause heading or split exception | Required synthetic content fixtures, coverage/mapping checks, chunker versioning | Fail qualification rather than hide source loss. |
| Provider drops/reorders/duplicates items | Full batch association/count/hash validation | No zip-based missing vectors or misattached vectors. |
| Wrong model, dimension, non-finite or zero vector | Config/type/float32/norm checks plus SQL constraints | Invalid artifacts cannot yield ready hybrid run. |
| Partial batch / divergent replay | Transaction rollback and immutable manifest comparison | Partial/incorrect set remains non-ready; fresh run on new attempt. |
| Cancel/delete races with finish | Same job lock/fence; canonical lifecycle hook and future activation revision | One linearized result; background work never activates content. |
| Readiness concurrent with child mutation | Parent locking in DB guards and finalizer; terminal mutation rejection | No count-check/write gap or mutable ready corpus. |
| Purge during provider work | Tenant barrier, fence invalidation, dependency cleanup; discard late responses | No late DB resurrection; external provider retention separately disclosed. |
| Binding absent/revoked or forged GUC | Restrictive worker policy + authenticated login binding, short transactions | Discovery/source access fails closed. |
| Schema/grants/extension drift | Verification-only startup and dedicated migration security tests | Do not run an unsafe worker or auto-install extensions. |

Errors/logs contain opaque IDs, safe code, stage, attempt, generation, duration, counts and configuration fingerprints; never secrets, raw vectors, PDF bytes, full text or provider payloads. Metrics labels avoid unbounded document/job/tenant cardinality. A source digest may itself be sensitive correlatable metadata; keep it in tenant-scoped records rather than public logs.

## 14. Test and qualification plan

All implementation tests use disposable databases, synthetic sources and the mock provider. Keep `tests/api/test_be02_embedding_baseline.py` unchanged; add separate desired-behavior tests rather than reversing its historical observations. SQLite validates portable service behavior; PostgreSQL independently validates locks, RLS, triggers, vectors and grants.

| Layer | Required cases and evidence |
|---|---|
| Contract/config unit | Strict DTO shape/bounds, rejected extra fields, deterministic fingerprints, changed config changes hash, secrets excluded, source mismatch, canonical float/Unicode handling, no machine paths. |
| Source/parser/chunker unit | Exact material digests; legacy unknown provenance; preambles; page-spanning rule/exception; inline durations; long unstructured text; headings/prefix token budget; multibyte text, empty/corrupt/encrypted/image-only PDF; mapping/overlap; timeout/memory limits. |
| Embedding unit | Deterministic mock; reordered/missing/extra/duplicate results; wrong model/dimension/input; booleans, NaN/Infinity/overflow/underflow and zero norm; explicit normalization; provider-limit batching; no silent truncation/fallback. |
| SQLite service integration | Enqueue idempotency and conflicts; attempt/run ownership; batch replay; retry budget; cancel; finalizer counts/manifests; source/publication preservation. No claim of PG security from SQLite. |
| PostgreSQL migration | Fresh/006 upgrade/replay/rollback/advisory serialization; existing derived-row preflight/disposition; composite tenant/job/attempt/run FKs; security metadata verification; source bytes/history/pointers unchanged. |
| PostgreSQL worker identity | Separate authenticated bound logins for A/B; forged/missing tenant GUC; absent/revoked binding; direct SQL source and queue read/write; no cross-role switch, DDL, identity/financial access or source mutation; definer helper search_path/EXECUTE/injection checks. |
| Claim/lease concurrency | Two connections/processes contend for one job and multiple jobs; heartbeat vs expiry, recovery vs claim, clock skew, fence gaps; attempt budget; no simultaneous successful attempts. Use barriers/events and DB state, not sleep-only timing. |
| Artifact/readiness concurrency | Stale writer after reclaim; finalizer vs INSERT/UPDATE/DELETE; late batch after cancel/ready; mismatched replay; vector/config races; direct SQL terminal mutation denial. Validate transaction rollback leaves no success marker. |
| Crash recovery | Kill worker before/after claim, during parse, between batches, before/after final commit; simulate lost commit response; restart with same/different process identity; no source/serving changes. |
| Lifecycle/purge regression | Existing 32 knowledge tests plus subsequently added lifecycle suites; draft isolation, revision conflicts, restore older snapshot, exact undo, unrelated source preservation; purge with queued/running/failed/ready runs and late provider response, retry after cleanup failure, cross-tenant preservation. |
| Cross-section regression | Existing authentication/onboarding/runtime regression suites remain green; no policy/financial/provider side effects. Run full Python regression before enabling worker integration. |
| Future real adapter | Offline OpenAI request/response contract doubles, credential isolation and timeout/cancellation tests. Real provider quality/latency/privacy/cost qualification is separate and requires explicit approval. |

Every milestone report lists actual commands/counts, dialect/role/DB, skipped or blocked checks and limits. Do not reinterpret the BE-02.02 full run as qualification of new worker code. No hosted database or paid inference is required by this plan.

## 15. Sequential implementation milestones and acceptance gates

Each row is a separately reviewable increment. No milestone permits starting all later work automatically. Feature flags default off, no background processing is enabled until the rollout gate, and public API contracts stay unchanged throughout the infrastructure stages.

| Milestone | Small implementation scope | Explicit acceptance gate |
|---|---|---|
| D0 — design review | This document, retained BE-02.02 acceptance/evidence and owner choices below. | Owner accepts scope, ownership model, worker-security approach, proposed limits and migration disposition. No runtime/schema changes yet. |
| M1 — pure contracts/config | DTOs, deterministic fingerprints, provider/processor protocols and in-memory mock only. | Unit tests for strict bounds/identities/hash determinism; import without DB/network/provider secrets; owner review. No enqueue or worker. |
| M2 — ownership schema | Add frozen job input, attempts and job/run ownership/manifests; no worker loop. Keep 006 immutable; recheck revision number. | Fresh/upgrade/replay/rollback/serialization; tenant composite integrity; unowned-row preflight; legacy records/pointers unchanged; restricted-role tests. Reject ready transitions until the qualified finalizer exists. |
| M3 — worker security boundary | Bound worker role/policy/lookup design and local provisioning qualification only. | Separate-login PG isolation despite forged GUC; least privilege and helper security review; no broad discovery access. Operator provisioning remains explicit. |
| M4 — job repository | Tenant-local enqueue/claim/heartbeat/retry/cancel/recovery with synthetic run state; manually invoked tests, no daemon. | Multi-connection/process lease/fence/idempotency/crash tests; source state unchanged; no provider or automatic scheduler. |
| M5 — bounded pure processing | Source materializer and shared bounded chunking; KB-02 fixture adapters use contract. | Preamble/cross-page/inline-number/large-input/provenance/token-limit fixtures pass; parser isolation limits qualified. No SQL writes from adapters or published-path replacement. |
| M6 — artifact/finalizer control | Fenced chunk/vector batches with mock provider, completion/ready guards and terminal immutability. | Missing/invalid vector and all count/manifest cases fail safely; concurrency/direct-SQL immutability tests; no activation or real embedding call. |
| M7 — lifecycle and purge prerequisites | Narrow cancellation hooks and derived-artifact purge integration, including ready deletion capability and restartable cleanup. | Queued/running/ready purge and delete/cancel races; no late writes; exact restore/undo and all existing lifecycle regressions preserved; owner security review. This precedes any worker enablement. |
| M8 — opt-in local worker qualification | Dedicated bounded worker entry point with mock provider, disposable DB and explicit tenant credentials. | Restart/fault/concurrency tests; full regression; resource bounds and logs verified; no hosted/live-provider activity. Owner reviews before any deployment. |
| M9 — optional real adapter preparation | Registry-configured OpenAI adapter with offline transport tests only, if separately approved. | Provider-independent contract passes, no permanent model hardcoding, secrets/budgets/privacy reviewed. Real provider calls require new explicit authorization. |
| Later separate increment | Serving association and coordinated publication/retrieval. | Independently approved transactional design and lifecycle/citation/cache/tenant qualification; excluded from M1–M9. |

The owner-authorized first implementation after this review is **M1 only**. It does not need a migration or running worker. Schema changes must be proposed and reviewed again at M2, rather than hidden in a DTO implementation commit.

## 16. Owner review checklist and open decisions

- [x] Accept attempt-per-run with fresh-run retries rather than resuming partial artifacts.
- [x] Accept frozen input/config/manifests and explicit idempotency-conflict behavior.
- [x] Accept tenant-bound authenticated worker security in principle; separate privilege/helper/security review remains required at M3.
- [ ] Decide existing unowned 006 derived-row disposition before the next migration; preserve all canonical sources.
- [x] Treat all proposed chunk/token/CPU/memory/lease/deadline/retry values as provisional test configurations, not measured production defaults. Operational qualification remains pending.
- [x] Reject reconstructed legacy source text by default until separately reviewed.
- [x] Accept purge/lifecycle integration as a prerequisite to enabling background work, with narrowly authorized immutable-artifact deletion.
- [x] Confirm mock-only acceptance; real provider privacy/budget/model-epoch decisions remain separate.
- [x] Confirm serving-index association and publication coordination are design-only and deferred.
- [x] Owner authorized M1 only: pure contracts, immutable config/fingerprints, interfaces and offline mock. No migrations, repositories, workers, lifecycle changes or real provider adapters. Preserve all existing 006 data.

No runtime implementation, migration execution, paid-provider call, push or merge was performed to create this document.
