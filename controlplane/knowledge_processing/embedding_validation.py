"""Provider-independent association and stored-float32 validation; no I/O."""
import hashlib
import math
import struct
from collections.abc import Mapping
from dataclasses import dataclass

from .canonical import Domain, fingerprint
from .contracts import EmbeddingBatchRequestV1, EmbeddingBatchResultV1
from .protocols import Tokenizer


@dataclass(frozen=True)
class ValidatedEmbeddingItem:
    chunk_id: str
    input_sha256: str
    vector: tuple[float, ...]
    stored_float32_sha256: str


@dataclass(frozen=True)
class ValidatedEmbeddingBatch:
    space_fingerprint: str
    configuration_fingerprint: str
    items: tuple[ValidatedEmbeddingItem, ...]

    def manifest_fingerprint(self) -> str:
        return fingerprint(Domain.EMBEDDING_MANIFEST, {
            'space_fingerprint': self.space_fingerprint,
            'configuration_fingerprint': self.configuration_fingerprint,
            'items': [{'chunk_id': item.chunk_id, 'input_sha256': item.input_sha256,
                       'stored_float32_sha256': item.stored_float32_sha256,
                       'dimensions': len(item.vector)} for item in self.items],
        })


def validate_embedding_request(request: EmbeddingBatchRequestV1, tokenizer: Tokenizer) -> EmbeddingBatchRequestV1:
    request = EmbeddingBatchRequestV1.model_validate(request)
    if tokenizer.identity != request.config.tokenizer:
        raise ValueError('embedding tokenizer identity mismatch')
    for item in request.items:
        count = tokenizer.count_tokens(item.exact_input)
        if type(count) is not int or count != item.token_count:
            raise ValueError('embedding input token count mismatch')
    return request


def validate_embedding_result(request: EmbeddingBatchRequestV1,
                              result: EmbeddingBatchResultV1 | Mapping[str, object],
                              tokenizer: Tokenizer) -> ValidatedEmbeddingBatch:
    request = validate_embedding_request(request, tokenizer)
    # Adapters return Python structures with tuple collections or a validated DTO.
    # Wire JSON must use model_validate_json() to retain strict JSON array handling.
    result = EmbeddingBatchResultV1.model_validate(result)
    space_id = request.config.space.space_fingerprint()
    config_id = request.config.configuration_fingerprint()
    if result.space_fingerprint != space_id or result.configuration_fingerprint != config_id:
        raise ValueError('embedding space/input configuration mismatch')
    expected = {item.chunk_id: item for item in request.items}
    actual = {}
    for item in result.items:
        if item.chunk_id in actual:
            raise ValueError('duplicate embedding result')
        actual[item.chunk_id] = item
    if actual.keys() != expected.keys():
        raise ValueError('missing or extra embedding result')
    checked = []
    for original in request.items:  # Canonical request order, never zip provider output.
        item = actual[original.chunk_id]
        if item.input_sha256 != original.input_sha256:
            raise ValueError('embedding input digest mismatch')
        if len(item.vector) != request.config.space.dimensions:
            raise ValueError('embedding dimension mismatch')
        try:
            binary = struct.pack('<' + 'f' * len(item.vector), *item.vector)
            stored = struct.unpack('<' + 'f' * len(item.vector), binary)
        except (OverflowError, struct.error) as exc:
            raise ValueError('embedding cannot be represented as float32') from exc
        if not all(math.isfinite(x) for x in stored):
            raise ValueError('non-finite stored embedding')
        norm = math.sqrt(math.fsum(x*x for x in stored))
        if norm == 0:
            raise ValueError('zero stored embedding')
        if request.config.space.normalization == 'unit_l2' and not math.isclose(norm, 1., rel_tol=0, abs_tol=1e-5):
            raise ValueError('embedding is not configured unit norm')
        digest = hashlib.sha256(b'resolv.knowledge\0stored-float32-le-v1\0' + len(stored).to_bytes(4, 'little') + binary).hexdigest()
        checked.append(ValidatedEmbeddingItem(item.chunk_id, item.input_sha256, stored, digest))
    return ValidatedEmbeddingBatch(space_id, config_id, tuple(checked))
