"""Pure context-sensitive validation, without parsing, chunking or persistence."""
import hashlib

from .contracts import ChunkPlanV1, ParsedSourceV1, ProcessingRequestV1
from .protocols import Tokenizer


def validate_source_material(request: ProcessingRequestV1, material: bytes) -> None:
    request = ProcessingRequestV1.model_validate(request)
    if type(material) is not bytes:
        raise ValueError('source material must be immutable bytes, never a path')
    if len(material) != request.material.byte_length or len(material) > request.config.limits.source_bytes:
        raise ValueError('source material byte budget/length mismatch')
    if hashlib.sha256(material).hexdigest() != request.material.material_sha256:
        raise ValueError('source material digest mismatch')


def validate_parsed_source(request: ProcessingRequestV1, parsed: ParsedSourceV1) -> None:
    request = ProcessingRequestV1.model_validate(request)
    parsed = ParsedSourceV1.model_validate(parsed)
    if (parsed.source_material_sha256 != request.material.material_sha256
            or parsed.parser != request.config.parser.identity
            or parsed.normalization_version != request.config.parser.normalization_version):
        raise ValueError('parser/source/config identity mismatch')
    if len(parsed.normalized_text) > request.config.limits.normalized_characters:
        raise ValueError('normalized character budget exceeded')
    if any(s.page is not None and s.page > request.config.limits.pages for s in parsed.segments):
        raise ValueError('page budget exceeded')


def validate_chunk_plan(request: ProcessingRequestV1, parsed: ParsedSourceV1,
                        plan: ChunkPlanV1, tokenizer: Tokenizer) -> None:
    validate_parsed_source(request, parsed)
    plan = ChunkPlanV1.model_validate(plan)
    config = request.config
    if (plan.chunker != config.chunker.identity or plan.tokenizer != config.tokenizer
            or tokenizer.identity != config.tokenizer or plan.normalized_text_sha256 != parsed.normalized_text_sha256
            or plan.source_material_sha256 != request.material.material_sha256):
        raise ValueError('chunk plan/config/source identity mismatch')
    if (len(plan.chunks) > config.limits.chunks
            or sum(c.token_count for c in plan.chunks) > config.limits.total_chunk_tokens
            or sum(len(c.text.encode('utf-8')) for c in plan.chunks) > config.limits.total_chunk_bytes):
        raise ValueError('aggregate chunk budget exceeded')
    if config.embedding:
        if sum(c.token_count for c in plan.chunks) > config.limits.total_embedding_tokens:
            raise ValueError('aggregate embedding token budget exceeded')
        if len(plan.chunks) * config.embedding.space.dimensions * 4 > config.limits.total_vector_bytes:
            raise ValueError('aggregate vector byte budget exceeded')
        import math
        minimum_calls = max(math.ceil(len(plan.chunks) / config.limits.batch_items),
            math.ceil(sum(c.token_count for c in plan.chunks) / config.limits.batch_tokens),
            math.ceil(sum(len(c.text.encode('utf-8')) for c in plan.chunks) / config.limits.batch_bytes),
            math.ceil(len(plan.chunks) * config.embedding.space.dimensions * 4 / config.limits.batch_vector_bytes))
        if minimum_calls > config.limits.provider_calls:
            raise ValueError('plan cannot fit provider call budget')
    for chunk in plan.chunks:
        count = tokenizer.count_tokens(chunk.text)
        if type(count) is not int or count != chunk.token_count or count > config.chunker.max_tokens:
            raise ValueError('chunk tokenizer count/limit mismatch')
        if (chunk.provenance.parser != parsed.parser
                or chunk.provenance.normalization_version != parsed.normalization_version):
            raise ValueError('chunk parser/normalization mismatch')
        if chunk.page_end is not None and chunk.page_end > config.limits.pages:
            raise ValueError('chunk page budget exceeded')
        if chunk.offset_start is not None:
            if (chunk.offset_end > len(parsed.normalized_text)
                    or parsed.normalized_text[chunk.offset_start:chunk.offset_end] != chunk.text):
                raise ValueError('summary offsets do not identify exact normalized text')
        for span in chunk.provenance.spans:
            if (span.source_end > len(parsed.normalized_text)
                    or chunk.text[span.text_start:span.text_end] != parsed.normalized_text[span.source_start:span.source_end]
                    or (span.page is not None and span.page > config.limits.pages)):
                raise ValueError('span text/range/page mismatch')
