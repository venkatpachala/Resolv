# BE-02.03 M1: pure processing contracts and offline embeddings

Accepted by the owner for local pure-contract qualification at `2c7b497`, 2026-12-31; see the separate [M1 acceptance record](003-m1-acceptance.md). Scope: M1 only of the [accepted D0 design](003-processing-design.md). [BE-02.02 acceptance](002-acceptance.md) and its qualification records are committed separately. No M2 ownership schema, migration, job repository, worker, source lifecycle, publication, serving-index, provider client or policy/financial execution change is included.

## Files and responsibilities

| New file | Responsibility |
|---|---|
| `controlplane/knowledge_processing/__init__.py` | Pure package boundary; no eager application initialization. |
| `canonical.py` | Versioned canonical JSON, domain-separated SHA256 and exact text hashing. |
| `configuration.py` | Frozen strict config/identity/limit DTOs; space and input-purpose fingerprints. |
| `contracts.py` | Source/request/parser/chunk/batch/result/outcome DTOs and request equality conflicts. |
| `protocols.py` | Parser, chunker, tokenizer, embedding provider and execution-control protocols. |
| `processing_validation.py` | Pure material/hash, parser, chunk, provenance and aggregate-budget validation. |
| `embedding_validation.py` | Provider-independent identity/association/float32 validation and immutable validated manifests. |
| `mock.py` | Offline deterministic embedding provider, fault injection and test-only codepoint tokenizer. |
| `tests/knowledge_processing_fixtures.py` | Explicit synthetic test configuration and fixture implementations. |
| `tests/platform/test_knowledge_processing_contracts.py` | DTO/config/fingerprint/provenance/interface tests. |
| `tests/platform/test_knowledge_processing_embeddings.py` | Mock/output-association/numeric/budget tests. |
| `tests/platform/test_knowledge_processing_isolation.py` | Fresh-process import and execution with services/secrets/network/writes blocked. |
| This document | Contract specification, example, qualification and deferred requirements. |

The module paths after the first row are relative to `controlplane/knowledge_processing/`. No dependency or lockfile change was needed; Pydantic is already available in the frozen application environment. No existing regression test was edited.

## DTO inventory and validation boundary

All DTOs use Pydantic strict scalar validation, forbidden extra fields, frozen instances and recursively immutable nested DTOs/tuples. `model_copy(update=...)` is overridden to validate the new instance; ordinary Pydantic copy updates would bypass validation. `canonical_payload()` produces a detached JSON-compatible copy. Direct low-level Python mechanisms such as `model_construct()` or `object.__setattr__` are not an authorization boundary; future service entry points must validate received models again.

`contract_version` is integer 1 where present, rejecting bool/float/string aliases. Wire JSON is loaded with `DTO.model_validate_json(...)`; Python constructors require tuples for tuple fields. No permissive coercion from strings to numeric limits. All strings must be valid Unicode scalar sequences without NUL. Component/source identifiers are bounded allowlisted labels rather than paths, URLs or arbitrary Python import names. Source text remains arbitrary data (including HTML-like text or path-like strings); it is never interpreted as authority.

| DTO | Fields / meaning |
|---|---|
| `ProcessorIdentityV1` | Component name and immutable version label. |
| `TokenizerIdentityV1` | Name, revision, vocabulary hash and options hash. A declared identity is not proof of the actual tokenizer implementation. |
| `ParserConfigV1` | Identity, normalization version, explicit preserve-layout setting. No arbitrary options dictionary. |
| `ChunkerConfigV1` | Identity, target/max/overlap token limits, requiring overlap < target <= max. |
| `ResourceLimitsV1` | Explicit byte/page/character/chunk/token/time/memory/batch/call/vector-byte budgets. No operational defaults. |
| `EmbeddingSpaceV1` | Provider adapter/version, model identifier/revision-or-epoch, dimension, float32 dtype and normalization. |
| `EmbeddingInputConfigV1` | Space, document/query purpose, preprocessing version, tokenizer and input token cap. |
| `ProcessingConfigV1` | Parser/chunker/tokenizer/limits and sparse/hybrid mode. Hybrid requires document embedding config and matching tokenizer; sparse forbids it. |
| `SourceReferenceV1` | Document and immutable source-version IDs; labels, not database access authority. |
| `SourceMaterialIdentityV1` | Source/material kind, material SHA256/byte length, historical digest/verification classification and materializer version. |
| `ProcessingRequestV1` | Source reference/material/config, build-index job type and idempotency key; rejects reconstructed legacy input. |
| `SourceSegmentV1`, `ParsedSourceV1` | Bounded normalized text, recomputed hash/length, parser/normalization identity, ordered non-overlapping segments with optional pages, allowlisted warnings. |
| `ProvenanceSpanV1`, `ChunkProvenanceV1` | Exact chunk-to-normalized-text spans, source/normalization hashes and identities, known/partial/unknown mapping and optional context group. |
| `ChunkCandidateV1` | Ordinal, exact text/hash/token count, nullable page pair and normalized offset pair, sections and provenance. |
| `ChunkPlanV1` | Source/normalized identities, chunker/tokenizer and ordered contiguous chunk tuple; immutable content manifest. |
| `EmbeddingItemV1`, `EmbeddingBatchRequestV1` | Explicit input ID/ordinal/text/hash/token count plus config/limits; bounded aggregate request. Query input IDs use the same opaque `chunk_id` field without claiming source ownership. |
| `EmbeddingResultItemV1`, `EmbeddingBatchResultV1` | Structural provider output: input IDs/hashes/vectors and returned space/input configuration identities. Not yet a validated artifact. |
| `IndexOutcomeV1` | Opaque job/attempt/run/source labels, config/manifests/counts/mode/outcome and safe error code. Valid ready metadata is not database readiness or serving eligibility. |

No DTO has tenant authority, credentials, external endpoints, source URL fetch instructions, filesystem paths, DB sessions or serialized cancellation/deadline handles. A well-formed provider/model label does not authorize its use. An eventual trusted configuration registry and authenticated service must authorize choices; the mock rejects non-mock adapter identities and never instantiates another provider.

`ProcessingRequestV1.request_fingerprint(trusted_tenant_id=...)` takes the tenant separately. It validates label format only, **not authentication**. Future services must supply it from trusted context. The request fingerprint binds tenant, document/source identity, material and config; it excludes the idempotency key. `assert_same_request()` raises an explicit conflict for different meanings. M1 implements neither an enqueue endpoint nor persistence/idempotency replay state.

Source material hash checking is pure and explicit: `validate_source_material(request, bytes)` checks the exact byte length, configured limit and SHA256; strings/paths and mutable bytearrays are rejected. Historical digest equality in a DTO alone does not prove retained bytes exist. Missing canonical source loading is deferred. Reconstructed material can be represented as evidence but is rejected by processing requests, with no override flag in M1.

## Fingerprint specification: kp-json-v1

This is an explicit repository contract, **not RFC 8785/JCS**:

1. Serialize only null, booleans, Unicode scalar strings, integers in `[-(2^53-1), 2^53-1]`, arrays/tuples and string-key objects. Maximum nesting depth is 32. Reject all floats, including 1.0, negative floating zero, NaN and Infinity. Model configuration durations use integer milliseconds, never ambiguous floating seconds.
2. Object keys are sorted by Python Unicode codepoint ordering. Array order is preserved. Use UTF-8, `ensure_ascii=False`, separators `(',', ':')`, no whitespace and no implicit Unicode normalization. Composed/decomposed Unicode remains distinct. Integer negative zero serializes as 0; booleans remain true/false, distinct from integer 1/0.
3. DTO serialization includes all declared default/version fields and explicit null fields. Unknown fields cannot enter a validated DTO. Credentials, runtime tenant authority, clock times and process handles are not config fields.
4. Compute `SHA256(b'resolv.knowledge\0kp-json-v1\0' + domain_ascii + b'\0' + canonical_payload_bytes)`.
5. Only registered domains are accepted: `configuration-v1`, `embedding-space-v1`, `embedding-input-v1`, `source-material-v1`, `processing-request-v1`, `chunk-plan-v1`, `embedding-manifest-v1`. New serialization rules/domain semantics require an explicit version change.

Exact text SHA256 hashes raw UTF-8 bytes without this configuration prefix; its role is a content digest, not a cross-domain configuration fingerprint. Generic canonicalization is not an unbounded untrusted request parser: validate the relevant bounded DTO before fingerprinting.

`ProcessingConfigV1.configuration_fingerprint()` includes all parser, chunker, tokenizer, resource-limit, mode and embedding fields. Changing any declared field changes serialized input, including a provisional resource limit. `SourceMaterialIdentityV1.material_fingerprint()` includes material kind/version/classification as well as the raw material digest. `ChunkPlanV1.manifest_fingerprint()` includes complete ordered chunk text, hashes, counts and provenance; it is a declared plan manifest, not a persisted index-completeness certificate.

### Space compatibility versus input purpose

`EmbeddingSpaceV1.space_fingerprint()` deliberately excludes document/query purpose, purpose-specific preprocessing, tokenizer policy and batching limits. It identifies the declared geometric space: provider adapter/version, model/revision, dimensions, dtype and normalization. `EmbeddingInputConfigV1.configuration_fingerprint()` additionally includes purpose, preprocessing, tokenizer and input cap.

Thus document/query inputs may share a space fingerprint while having distinct input fingerprints. Provider output must match both the requested space and input configuration. Same declared space is a necessary compatibility check, not independent proof that a mutable external provider preserved its model or that arbitrary prompting/preprocessing yields useful retrieval. Real model-epoch/compatibility qualification remains future work; no permanent model is hardcoded.

### Stored vectors and embedding manifests

Configuration canonical JSON intentionally excludes floating vectors. Validation converts each numeric result to IEEE754 binary32 using explicit little-endian packing, then rechecks finite values/nonzero norm after conversion. Stored-value hash:

```text
SHA256(b'resolv.knowledge\0stored-float32-le-v1\0'
       + dimensions.to_bytes(4, 'little')
       + packed_little_endian_float32_values)
```

The binary hash preserves float32 signed-zero component bits; an all-zero vector is rejected. It does not hash provider JSON float formatting. A validated batch manifest fingerprints space/input identities and ordered input IDs/input hashes/dimensions/stored-vector hashes in the embedding-manifest domain. Valid provider reordering is canonicalized back to request order. An eventual whole-run manifest must assemble batches in stable run ordinal order; M1 has no cross-batch persistence.

Golden test evidence includes a fixed configuration fingerprint and mock vector/manifest, not only comparing two executions of the same implementation. Raw model vectors are never rounded/padded/replaced merely to pass validation.

## Interfaces and offline provider

The runtime-checkable protocols are structural Python interfaces:

```text
Parser.parse(material: bytes, request, execution_control) -> ParsedSourceV1
Chunker.chunk(parsed, config, tokenizer, execution_control) -> ChunkPlanV1
Tokenizer.identity -> TokenizerIdentityV1
Tokenizer.count_tokens(text: str) -> int
EmbeddingProvider.embed(batch_request, execution_control) -> batch DTO or untrusted mapping
ExecutionControl.checkpoint() -> None, or raises on cancellation/deadline
```

Protocols provide no parser/chunker implementation, filesystem/network client, clock scheduler, worker or SQL lease. A provider return value must always pass `validate_embedding_result(...)` before use. Python mapping results require tuples for collection fields; wire JSON uses the strict DTO JSON loader.

The deterministic mock requires `provider_adapter='mock'` and `adapter_version='sha256-f32-v1'`. For each exact input:

```text
seed = b'resolv.mock-embedding\0sha256-f32-v1\0' + raw_space_fingerprint_bytes
digest_i = SHA256(seed + raw_input_sha256_bytes + i.to_bytes(4, 'big'))
component_i = ((unsigned_big_endian(digest_i[:4]) % 2047) - 1023) / 1024
```

If the generated vector is entirely zero, the specified mock generation rule sets its first component to 0.5. This is a deterministic generation rule, not validation repair. Unit-normalized configuration divides by the float64 L2 norm before validation converts to stored float32. Generation is versioned; any algorithm change needs a new adapter version. Same space and exact input produce the same mock geometry for document/query requests. Codepoint tokenization (`MockCodepointTokenizer`) is an explicitly synthetic counter, not a real embedding-model tokenizer.

Fault injection supports missing, extra, duplicate, reordered, malformed, non-finite, zero, dimension, wrong-input and wrong-config results. Invalid faults intentionally return untrusted Python mappings. No fault mode routes to a real provider.

Validation rejects missing/extra/duplicate input associations, mismatched input digests/configurations/spaces/dimensions, nonnumeric/boolean values, non-finite values, float32 overflow, underflow-to-all-zero and zero norm. A requested unit-normalization policy is checked within absolute norm tolerance 1e-5 after float32 conversion, never silently applied to external results. Valid reordering is accepted by explicit ID association, with no zip-based truncation.

### Executable offline example

These values are synthetic test settings, not production defaults:

```python
from controlplane.knowledge_processing.canonical import text_sha256
from controlplane.knowledge_processing.configuration import (
    EmbeddingInputConfigV1, EmbeddingSpaceV1, ResourceLimitsV1,
)
from controlplane.knowledge_processing.contracts import EmbeddingBatchRequestV1, EmbeddingItemV1
from controlplane.knowledge_processing.embedding_validation import validate_embedding_result
from controlplane.knowledge_processing.mock import DeterministicMockEmbeddingProvider, MockCodepointTokenizer

class Control:
    def checkpoint(self):
        pass  # A future runtime injects actual cancellation/deadline enforcement.

tokenizer = MockCodepointTokenizer()
space = EmbeddingSpaceV1(provider_adapter='mock', adapter_version='sha256-f32-v1',
    model_identifier='synthetic-model', model_revision='test-1', dimensions=4,
    output_dtype='float32', normalization='none')
config = EmbeddingInputConfigV1(space=space, purpose='document', preprocessing_version='identity-v1',
    tokenizer=tokenizer.identity, max_input_tokens=64)
limits = ResourceLimitsV1(source_bytes=8192, pages=20, normalized_characters=4096,
    chunks=20, total_chunk_tokens=2048, total_chunk_bytes=8192,
    parse_timeout_ms=1000, attempt_timeout_ms=3000, memory_bytes=1024*1024,
    batch_items=4, batch_tokens=128, batch_bytes=4096, total_embedding_tokens=2048,
    provider_calls=10, batch_vector_bytes=1024, total_vector_bytes=8192)
text = 'Returns within 30 days.'
request = EmbeddingBatchRequestV1(config=config, limits=limits, items=(EmbeddingItemV1(
    chunk_id='chunk-0', ordinal=0, exact_input=text, input_sha256=text_sha256(text),
    token_count=tokenizer.count_tokens(text)),))
raw = DeterministicMockEmbeddingProvider(tokenizer).embed(request, Control())
validated = validate_embedding_result(request, raw, tokenizer)
assert len(validated.items[0].vector) == 4
print(validated.space_fingerprint, validated.manifest_fingerprint())
```

Processing and outcome DTO schemas can be inspected without application startup using `ProcessingRequestV1.model_json_schema()` / `IndexOutcomeV1.model_json_schema()`.

## Bounds, provenance and deferred execution semantics

Static caps are documented in `ResourceLimitsV1`/field schemas. All resource values must be supplied explicitly. Cross-field validation rejects parse deadlines above attempt budgets, batch budgets above totals/memory, incompatible sparse/hybrid config and a maximum chunk that cannot fit the declared embedding token budget. Pure chunk validation verifies actual token counts against the supplied tokenizer and checks configured aggregate chunk bytes/tokens/counts, embedding token/vector totals and a lower bound on required provider calls. Batch validation checks actual encoded input bytes, IDs, ordinals, tokens and declared float32 output bytes.

These checks do not enforce process RSS, wall-clock CPU/time, actual cumulative provider calls, retries, billing or global concurrent memory. Declared float32 byte budgets are numerical payload sizes, not Python object memory measurements. Minimum-call arithmetic is a lower bound; it is not a batch-packing algorithm. Those runtime semantics require later reviewed execution/persistence machinery. No provisional limit is claimed to be a measured production default.

Required future refinements, recorded without implementation:

- **Reproducible normalized provenance:** bind raw material hash, deterministic materializer/parser/toolchain/Unicode normalization identity and exact normalized-text preimage. Persist a verifiable normalized artifact or qualify deterministic reconstruction before using its offsets for citations. M1 validates spans against supplied normalized text; it cannot prove original PDF layout, source URL origin or extraction fidelity. Trusted canonical metadata must supply sanitized source URL provenance later, not an adapter fetch instruction. Unknown mapping remains explicitly unavailable.
- **Cumulative budgets:** persist per-attempt and logical-job consumption for token/call/byte/time budgets, including retries, failed/time-out provider work and concurrent tasks. Reserve budget before work and reconcile conservative unknown outcomes; per-batch caps alone do not prevent repeated calls from exceeding a job budget.
- **Precise lease semantics:** database-authoritative UTC wall time, explicit equality-at-expiry behavior, monotonic generation distinct from attempt count, atomic claim/renew/recovery/cancellation, absolute attempt deadline and pre-commit ownership checks. Define lost-heartbeat/unknown-commit outcomes and shared lock ordering with purge. `ExecutionControl` is an interface only; it is not a lease implementation.
- **Durable ownership/completeness:** one fresh run per attempt, immutable input/config/artifact records, structurally validated run manifests and transactional readiness/terminal immutability. DTO `ready` is metadata, not proof of these conditions. M2 requires its own schema review.
- **Authority/configuration:** tenant-bound worker authentication and registry-authorized components/models are later service/security work. Future services must map failures to safe codes rather than log raw provider payloads or Pydantic `.errors()` input values. M1 logs no contents or exceptions.

## Actual qualification

Commands executed from the integration checkout with the existing frozen environment:

```bash
uv run --frozen --no-sync pytest \
  tests/platform/test_knowledge_processing_contracts.py \
  tests/platform/test_knowledge_processing_embeddings.py \
  tests/platform/test_knowledge_processing_isolation.py -q --disable-warnings

uv run --frozen --no-sync pytest tests -q --disable-warnings
```

- Focused M1 qualification: **87 passed**, 1.65 s, no failures or skips.
- Full Python regression: **797 passed, 11 skipped**, 38.98 s. The skips are existing explicit PostgreSQL gates (10 lab-dependent cases and the fresh-database gate). PostgreSQL flags were intentionally not enabled for pure M1; no migration 006 data was changed. Prior BE-02.02 PostgreSQL qualification remains separately recorded, not counted as a new M1 run.
- Full run includes the existing 32 knowledge lifecycle tests and owner's baseline diagnostics. Existing tests and diagnostic file were not modified; passing diagnostic observations do not claim underlying RAG defects were fixed.
- Fresh-process isolation test clears provider/config environment, blocks database/SQL/client/model imports, blocks socket operations and filesystem writes, then imports and executes contracts/mock/validation successfully. No database, network, model download or provider secret is required by this package.
- The first focused run exposed JSON strict-array handling after a model-level version validator; version validation was narrowed to its field, preserving strict tuple/JSON-array roundtrips. Assertions were retained and the final runs above passed.
- Existing migrations, diagnostic scratch and developer database SHA256 fingerprints remained unchanged. No dependency changes, hosted tests, real-provider tests, native Windows qualification or deployment were performed.

The isolated execution and the example above were qualified separately from any real embedding quality or performance claim. The deterministic mock proves contract/execution consistency only.

## Next M2 review proposal

Stop for owner review of M1. Proposed M2 is **schema review before implementation**, not authorization to migrate: frozen job input/config fingerprints; durable attempt table and tenant/source/job/config relationships; one-run-per-attempt ownership; completion/input/vector manifests and future ready immutability requirements. Review exact candidate keys, upgrade handling of existing unowned 006 artifacts (preserve all existing data until separately approved), revision allocation/collisions, RLS/grants and SQLite compatibility. Add fresh/upgrade/replay/rollback/restricted-role/concurrency tests to its acceptance plan. Worker privileges stay at M3; repositories/workers/purge/serving/provider adapters remain out of M1.
