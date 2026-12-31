"""Frozen, allowlisted configuration. Bounds are safety caps, not production defaults."""
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from .canonical import Domain, fingerprint, require_digest

Digest = Annotated[str, AfterValidator(require_digest)]
Label = Annotated[str, Field(min_length=1, max_length=128, pattern=r'^[A-Za-z0-9][A-Za-z0-9_.:+@-]*$')]
Identity = Annotated[str, Field(min_length=1, max_length=64, pattern=r'^[A-Za-z0-9][A-Za-z0-9_.:-]*$')]
Positive = Annotated[int, Field(ge=1, le=2**31-1)]
Count = Annotated[int, Field(ge=0, le=2**31-1)]


class FrozenDTO(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, strict=True, validate_default=True,
                              revalidate_instances='always', allow_inf_nan=False, hide_input_in_errors=True)

    @field_validator('contract_version', mode='before', check_fields=False)
    @classmethod
    def version_type(cls, value):
        if type(value) is not int:
            raise ValueError('contract_version must be an integer')
        return value

    @model_validator(mode='after')
    def unicode_scalars(self):
        # All DTO strings must be valid UTF-8 scalar sequences; data text is not normalized.
        def visit(value):
            if isinstance(value, str):
                if '\x00' in value:
                    raise ValueError('NUL is unsupported')
                value.encode('utf-8', errors='strict')
            elif isinstance(value, tuple):
                for child in value:
                    visit(child)
        for name in type(self).model_fields:
            visit(getattr(self, name))
        return self

    def model_copy(self, *, update=None, deep=False):
        # Pydantic's normal copy(update=...) bypasses validation. These public
        # configuration copies must remain valid and deeply immutable.
        payload = self.model_dump(mode='python')
        if update:
            payload.update(update)
        return type(self).model_validate(payload)

    def canonical_payload(self):
        return type(self).model_validate(self).model_dump(mode='json')


class ProcessorIdentityV1(FrozenDTO):
    name: Label
    version: Label


class TokenizerIdentityV1(FrozenDTO):
    name: Label
    revision: Label
    vocabulary_sha256: Digest
    options_sha256: Digest


class ParserConfigV1(FrozenDTO):
    identity: ProcessorIdentityV1
    normalization_version: Label
    preserve_layout: bool


class ChunkerConfigV1(FrozenDTO):
    identity: ProcessorIdentityV1
    target_tokens: Annotated[int, Field(ge=1, le=8192)]
    max_tokens: Annotated[int, Field(ge=1, le=8192)]
    overlap_tokens: Annotated[int, Field(ge=0, le=8191)]

    @model_validator(mode='after')
    def bounds(self):
        if not self.overlap_tokens < self.target_tokens <= self.max_tokens:
            raise ValueError('require overlap < target <= maximum tokens')
        return self


class ResourceLimitsV1(FrozenDTO):
    # Every limit is explicit. These ceilings are not measured operational defaults.
    source_bytes: Annotated[int, Field(ge=1, le=8*1024*1024)]
    pages: Annotated[int, Field(ge=1, le=200)]
    normalized_characters: Annotated[int, Field(ge=1, le=1_000_000)]
    chunks: Annotated[int, Field(ge=1, le=5000)]
    total_chunk_tokens: Annotated[int, Field(ge=1, le=2_000_000)]
    total_chunk_bytes: Annotated[int, Field(ge=1, le=16*1024*1024)]
    parse_timeout_ms: Annotated[int, Field(ge=1, le=120_000)]
    attempt_timeout_ms: Annotated[int, Field(ge=1, le=900_000)]
    memory_bytes: Annotated[int, Field(ge=1024, le=1024**3)]
    batch_items: Annotated[int, Field(ge=1, le=256)]
    batch_tokens: Annotated[int, Field(ge=1, le=262_144)]
    batch_bytes: Annotated[int, Field(ge=1, le=1024*1024)]
    total_embedding_tokens: Annotated[int, Field(ge=1, le=2_000_000)]
    provider_calls: Annotated[int, Field(ge=1, le=5000)]
    batch_vector_bytes: Annotated[int, Field(ge=4, le=16*1024*1024)]
    total_vector_bytes: Annotated[int, Field(ge=4, le=512*1024*1024)]

    @model_validator(mode='after')
    def aggregate_bounds(self):
        if self.parse_timeout_ms > self.attempt_timeout_ms:
            raise ValueError('parse timeout exceeds attempt budget')
        if self.batch_tokens > self.total_embedding_tokens or self.batch_bytes > self.total_chunk_bytes:
            raise ValueError('batch limit exceeds aggregate budget')
        if self.batch_vector_bytes > min(self.total_vector_bytes, self.memory_bytes):
            raise ValueError('vector batch budget exceeds aggregate/memory budget')
        return self


class EmbeddingSpaceV1(FrozenDTO):
    contract_version: Literal[1] = 1
    provider_adapter: Label
    adapter_version: Label
    model_identifier: Label
    model_revision: Label  # Immutable provider revision or explicit operator epoch.
    dimensions: Annotated[int, Field(ge=1, le=16000)]
    output_dtype: Literal['float32']
    normalization: Literal['none', 'unit_l2']

    def space_fingerprint(self):
        return fingerprint(Domain.EMBEDDING_SPACE, self.canonical_payload())


class EmbeddingInputConfigV1(FrozenDTO):
    contract_version: Literal[1] = 1
    space: EmbeddingSpaceV1
    purpose: Literal['document', 'query']
    preprocessing_version: Label
    tokenizer: TokenizerIdentityV1
    max_input_tokens: Annotated[int, Field(ge=1, le=65536)]

    def configuration_fingerprint(self):
        return fingerprint(Domain.EMBEDDING_INPUT, self.canonical_payload())


class ProcessingConfigV1(FrozenDTO):
    contract_version: Literal[1] = 1
    parser: ParserConfigV1
    chunker: ChunkerConfigV1
    tokenizer: TokenizerIdentityV1
    limits: ResourceLimitsV1
    mode: Literal['sparse', 'hybrid']
    embedding: EmbeddingInputConfigV1 | None

    @model_validator(mode='after')
    def consistency(self):
        if (self.mode == 'hybrid') != (self.embedding is not None):
            raise ValueError('hybrid requires embedding config; sparse forbids it')
        if self.limits.total_chunk_tokens < self.chunker.max_tokens:
            raise ValueError('aggregate token budget cannot fit one maximum chunk')
        if self.embedding:
            if self.embedding.purpose != 'document' or self.embedding.tokenizer != self.tokenizer:
                raise ValueError('processing requires document input with matching tokenizer')
            if self.embedding.space.dimensions * 4 > self.limits.batch_vector_bytes:
                raise ValueError('one embedding exceeds vector batch budget')
            if self.chunker.max_tokens > min(self.embedding.max_input_tokens, self.limits.batch_tokens):
                raise ValueError('maximum chunk exceeds embedding input/batch budget')
        return self

    def configuration_fingerprint(self):
        return fingerprint(Domain.CONFIGURATION, self.canonical_payload())
