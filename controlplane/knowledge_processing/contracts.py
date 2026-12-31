"""Strict transport contracts. Identity labels are data, never tenant authority."""
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .canonical import Domain, fingerprint, text_sha256
from .configuration import (
    Count, Digest, EmbeddingInputConfigV1, FrozenDTO, Identity, Label,
    ProcessingConfigV1, ProcessorIdentityV1, ResourceLimitsV1, TokenizerIdentityV1,
)

Text = Annotated[str, Field(min_length=1, max_length=1_000_000)]
Section = Annotated[str, Field(min_length=1, max_length=256)]
WarningCode = Literal['mapping_unavailable', 'mapping_partial', 'cross_page', 'split_context']
ErrorCode = Literal['source_invalid', 'parser_failed', 'chunker_failed', 'embedding_failed',
                    'configuration_invalid', 'lease_expired', 'internal_error']


class SourceReferenceV1(FrozenDTO):
    document_id: Identity
    source_version_id: Identity


class SourceMaterialIdentityV1(FrozenDTO):
    contract_version: Literal[1] = 1
    source_type: Literal['pdf', 'text', 'website', 'legacy_reconstructed_text']
    material_kind: Literal['original_pdf', 'retained_source_text', 'reconstructed_chunks']
    material_sha256: Digest
    byte_length: Annotated[int, Field(ge=1, le=8*1024*1024)]
    legacy_source_digest: Digest | None
    digest_verification: Literal['exact', 'reconstructed', 'unavailable']
    materializer_version: Label

    @model_validator(mode='after')
    def association(self):
        expected = {'pdf': 'original_pdf', 'text': 'retained_source_text',
                    'website': 'retained_source_text', 'legacy_reconstructed_text': 'reconstructed_chunks'}
        if expected[self.source_type] != self.material_kind:
            raise ValueError('source type and material kind mismatch')
        if self.digest_verification == 'exact' and self.legacy_source_digest != self.material_sha256:
            raise ValueError('exact verification requires matching source digests')
        if (self.material_kind == 'reconstructed_chunks') != (self.digest_verification == 'reconstructed'):
            raise ValueError('reconstruction must be explicitly identified')
        return self

    def material_fingerprint(self):
        return fingerprint(Domain.SOURCE, self.canonical_payload())


class ProcessingRequestV1(FrozenDTO):
    contract_version: Literal[1] = 1
    source: SourceReferenceV1
    material: SourceMaterialIdentityV1
    config: ProcessingConfigV1
    job_type: Literal['build_index']
    idempotency_key: Label

    @model_validator(mode='after')
    def input_policy(self):
        if self.material.material_kind == 'reconstructed_chunks':
            raise ValueError('reconstructed legacy material is not approved for processing')
        if self.material.byte_length > self.config.limits.source_bytes:
            raise ValueError('source exceeds configured byte budget')
        return self

    def request_fingerprint(self, *, trusted_tenant_id: str):
        # Format validation is not authentication. Future services must obtain
        # this parameter from trusted context, never from document/adapter JSON.
        from pydantic import TypeAdapter
        tenant = TypeAdapter(Identity, config={'strict': True}).validate_python(trusted_tenant_id)
        payload = self.canonical_payload()
        payload.pop('idempotency_key')  # Key locates a request; it does not change its meaning.
        return fingerprint(Domain.REQUEST, {'tenant_id': tenant, 'request': payload})

    def assert_same_request(self, other: 'ProcessingRequestV1', *, trusted_tenant_id: str):
        if self.request_fingerprint(trusted_tenant_id=trusted_tenant_id) != other.request_fingerprint(trusted_tenant_id=trusted_tenant_id):
            raise ValueError('idempotency request conflict')


class SourceSegmentV1(FrozenDTO):
    start: Count
    end: Count
    page: Annotated[int, Field(ge=1, le=200)] | None
    section_path: Annotated[tuple[Section, ...], Field(max_length=16)]

    @model_validator(mode='after')
    def range(self):
        if self.end <= self.start:
            raise ValueError('segment must have positive half-open range')
        return self


class ParsedSourceV1(FrozenDTO):
    contract_version: Literal[1] = 1
    source_material_sha256: Digest
    parser: ProcessorIdentityV1
    normalization_version: Label
    normalized_text: Text
    normalized_text_sha256: Digest
    normalized_text_length: Count
    segments: Annotated[tuple[SourceSegmentV1, ...], Field(max_length=5000)]
    warnings: Annotated[tuple[WarningCode, ...], Field(max_length=16)]

    @model_validator(mode='after')
    def integrity(self):
        if len(self.normalized_text) != self.normalized_text_length or text_sha256(self.normalized_text) != self.normalized_text_sha256:
            raise ValueError('normalized text digest/length mismatch')
        previous = 0
        for segment in self.segments:
            if segment.start < previous or segment.end > self.normalized_text_length:
                raise ValueError('overlapping or out-of-range segments')
            previous = segment.end
        return self


class ProvenanceSpanV1(FrozenDTO):
    text_start: Count
    text_end: Count
    source_start: Count
    source_end: Count
    page: Annotated[int, Field(ge=1, le=200)] | None

    @model_validator(mode='after')
    def range(self):
        if self.text_end <= self.text_start or self.source_end <= self.source_start:
            raise ValueError('provenance spans must be positive half-open ranges')
        if self.text_end-self.text_start != self.source_end-self.source_start:
            raise ValueError('exact span lengths must match')
        return self


class ChunkProvenanceV1(FrozenDTO):
    contract_version: Literal[1] = 1
    source_material_sha256: Digest
    normalized_text_sha256: Digest
    parser: ProcessorIdentityV1
    normalization_version: Label
    mapping_quality: Literal['exact', 'partial', 'unavailable']
    spans: Annotated[tuple[ProvenanceSpanV1, ...], Field(max_length=128)]
    context_group_id: Identity | None
    warnings: Annotated[tuple[WarningCode, ...], Field(max_length=16)]

    @model_validator(mode='after')
    def mapping(self):
        if (self.mapping_quality == 'unavailable') != (len(self.spans) == 0):
            raise ValueError('unknown mapping has no invented spans; known mapping needs spans')
        return self


class ChunkCandidateV1(FrozenDTO):
    contract_version: Literal[1] = 1
    ordinal: Annotated[int, Field(ge=0, le=4999)]
    text: Annotated[str, Field(min_length=1, max_length=65536)]
    text_sha256: Digest
    token_count: Annotated[int, Field(ge=1, le=8192)]
    page_start: Annotated[int, Field(ge=1, le=200)] | None
    page_end: Annotated[int, Field(ge=1, le=200)] | None
    offset_basis: Literal['normalized_text_codepoints', 'unavailable']
    offset_start: Count | None
    offset_end: Count | None
    section_path: Annotated[tuple[Section, ...], Field(max_length=16)]
    provenance: ChunkProvenanceV1

    @model_validator(mode='after')
    def integrity(self):
        if not self.text.strip() or text_sha256(self.text) != self.text_sha256:
            raise ValueError('chunk text/hash mismatch or blank content')
        if (self.page_start is None) != (self.page_end is None) or (self.page_start is not None and self.page_end < self.page_start):
            raise ValueError('invalid page pair')
        if self.offset_basis == 'unavailable':
            if self.offset_start is not None or self.offset_end is not None:
                raise ValueError('unknown offsets must be null')
        elif self.offset_start is None or self.offset_end is None or self.offset_end <= self.offset_start:
            raise ValueError('invalid normalized offsets')
        previous = 0
        for span in self.provenance.spans:
            if span.text_start < previous or span.text_end > len(self.text):
                raise ValueError('overlapping or out-of-range chunk spans')
            previous = span.text_end
        if self.provenance.mapping_quality == 'exact':
            if sum(s.text_end-s.text_start for s in self.provenance.spans) != len(self.text):
                raise ValueError('exact mapping must cover all chunk text')
        return self


class ChunkPlanV1(FrozenDTO):
    contract_version: Literal[1] = 1
    source_material_sha256: Digest
    normalized_text_sha256: Digest
    chunker: ProcessorIdentityV1
    tokenizer: TokenizerIdentityV1
    chunks: Annotated[tuple[ChunkCandidateV1, ...], Field(min_length=1, max_length=5000)]

    @model_validator(mode='after')
    def ordering(self):
        if tuple(c.ordinal for c in self.chunks) != tuple(range(len(self.chunks))):
            raise ValueError('chunk ordinals must be contiguous and ordered')
        if (sum(len(c.text.encode('utf-8')) for c in self.chunks) > 16*1024*1024
                or sum(c.token_count for c in self.chunks) > 2_000_000):
            raise ValueError('plan exceeds absolute aggregate limits')
        for chunk in self.chunks:
            if (chunk.provenance.source_material_sha256 != self.source_material_sha256
                    or chunk.provenance.normalized_text_sha256 != self.normalized_text_sha256):
                raise ValueError('chunk provenance identity differs from plan')
        return self

    def manifest_fingerprint(self):
        return fingerprint(Domain.CHUNK_PLAN, self.canonical_payload())


class EmbeddingItemV1(FrozenDTO):
    chunk_id: Identity  # Query batches use an opaque input ID in this field; no source authority.
    ordinal: Count
    exact_input: Annotated[str, Field(min_length=1, max_length=65536)]
    input_sha256: Digest
    token_count: Annotated[int, Field(ge=1, le=65536)]

    @model_validator(mode='after')
    def integrity(self):
        if not self.exact_input.strip() or text_sha256(self.exact_input) != self.input_sha256:
            raise ValueError('embedding input/hash mismatch or blank input')
        return self


class EmbeddingBatchRequestV1(FrozenDTO):
    contract_version: Literal[1] = 1
    config: EmbeddingInputConfigV1
    limits: ResourceLimitsV1
    items: Annotated[tuple[EmbeddingItemV1, ...], Field(min_length=1, max_length=256)]

    @model_validator(mode='after')
    def batch_limits(self):
        if len({i.chunk_id for i in self.items}) != len(self.items) or len({i.ordinal for i in self.items}) != len(self.items):
            raise ValueError('duplicate input identity or ordinal')
        if len(self.items) * self.config.space.dimensions * 4 > self.limits.batch_vector_bytes:
            raise ValueError('embedding output byte budget exceeded')
        if len(self.items) > self.limits.batch_items:
            raise ValueError('batch item budget exceeded')
        if sum(i.token_count for i in self.items) > self.limits.batch_tokens:
            raise ValueError('batch token budget exceeded')
        if sum(len(i.exact_input.encode('utf-8')) for i in self.items) > self.limits.batch_bytes:
            raise ValueError('batch byte budget exceeded')
        if any(i.token_count > self.config.max_input_tokens for i in self.items):
            raise ValueError('per-input token budget exceeded')
        return self


class EmbeddingResultItemV1(FrozenDTO):
    chunk_id: Identity
    input_sha256: Digest
    vector: Annotated[tuple[float, ...], Field(min_length=1, max_length=16000)]


class EmbeddingBatchResultV1(FrozenDTO):
    """Structurally typed provider output; association/numerics still require validation."""
    contract_version: Literal[1] = 1
    space_fingerprint: Digest
    configuration_fingerprint: Digest
    items: Annotated[tuple[EmbeddingResultItemV1, ...], Field(max_length=256)]


class IndexOutcomeV1(FrozenDTO):
    contract_version: Literal[1] = 1
    job_id: Identity
    attempt_id: Identity
    index_run_id: Identity
    source_version_id: Identity
    configuration_fingerprint: Digest
    chunk_manifest_sha256: Digest | None
    embedding_manifest_sha256: Digest | None
    mode: Literal['sparse', 'hybrid']
    actual_chunk_count: Annotated[int, Field(ge=0, le=5000)]
    actual_embedded_count: Annotated[int, Field(ge=0, le=5000)]
    outcome: Literal['ready', 'failed', 'cancelled']
    error_code: ErrorCode | None

    @model_validator(mode='after')
    def outcome_consistency(self):
        if self.actual_embedded_count > self.actual_chunk_count:
            raise ValueError('embedded count exceeds chunks')
        if self.mode == 'sparse' and (self.actual_embedded_count or self.embedding_manifest_sha256 is not None):
            raise ValueError('sparse outcome cannot contain embeddings')
        if self.outcome == 'ready':
            if self.actual_chunk_count == 0 or self.chunk_manifest_sha256 is None or self.error_code is not None:
                raise ValueError('invalid ready metadata')
            if self.mode == 'hybrid' and (self.actual_embedded_count != self.actual_chunk_count or self.embedding_manifest_sha256 is None):
                raise ValueError('hybrid ready metadata requires complete vector manifest')
        elif self.outcome == 'failed' and self.error_code is None:
            raise ValueError('failed outcome requires safe error code')
        return self
