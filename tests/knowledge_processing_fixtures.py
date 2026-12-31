"""Synthetic explicit test settings. No production defaults or tokenizer assets."""
from dataclasses import dataclass

from controlplane.knowledge_processing.canonical import text_sha256
from controlplane.knowledge_processing.configuration import (
    ChunkerConfigV1, EmbeddingInputConfigV1, EmbeddingSpaceV1, ParserConfigV1,
    ProcessingConfigV1, ProcessorIdentityV1, ResourceLimitsV1, TokenizerIdentityV1,
)
from controlplane.knowledge_processing.contracts import (
    ChunkCandidateV1, ChunkPlanV1, ChunkProvenanceV1, EmbeddingBatchRequestV1, EmbeddingItemV1,
    ParsedSourceV1, ProcessingRequestV1, ProvenanceSpanV1, SourceMaterialIdentityV1,
    SourceReferenceV1, SourceSegmentV1,
)


@dataclass(frozen=True)
class FixtureTokenizer:
    @property
    def identity(self):
        return TokenizerIdentityV1(name='fixture-codepoints', revision='v1',
                                   vocabulary_sha256='a'*64, options_sha256='b'*64)
    def count_tokens(self, text):
        return len(text)


class Control:
    def checkpoint(self):
        pass


def limits():
    return ResourceLimitsV1(source_bytes=8192, pages=20, normalized_characters=4096,
        chunks=20, total_chunk_tokens=2048, total_chunk_bytes=8192,
        parse_timeout_ms=1000, attempt_timeout_ms=3000, memory_bytes=1024*1024,
        batch_items=4, batch_tokens=128, batch_bytes=4096, total_embedding_tokens=2048, provider_calls=10,
        batch_vector_bytes=1024, total_vector_bytes=8192)


def embedding_config():
    return EmbeddingInputConfigV1(space=EmbeddingSpaceV1(provider_adapter='mock', adapter_version='sha256-f32-v1',
        model_identifier='synthetic-model', model_revision='test-1', dimensions=4,
        output_dtype='float32', normalization='none'), purpose='document', preprocessing_version='identity-v1',
        tokenizer=FixtureTokenizer().identity, max_input_tokens=64)


def config():
    return ProcessingConfigV1(parser=ParserConfigV1(identity=ProcessorIdentityV1(name='fixture-parser', version='v1'),
        normalization_version='identity-v1', preserve_layout=True),
        chunker=ChunkerConfigV1(identity=ProcessorIdentityV1(name='fixture-chunker', version='v1'),
            target_tokens=32, max_tokens=64, overlap_tokens=4), tokenizer=FixtureTokenizer().identity,
        limits=limits(), mode='hybrid', embedding=embedding_config())


def request(text='Returns within 30 days.'):
    digest = text_sha256(text)
    return ProcessingRequestV1(source=SourceReferenceV1(document_id='doc-1', source_version_id='source-1'),
        material=SourceMaterialIdentityV1(source_type='text', material_kind='retained_source_text',
            material_sha256=digest, byte_length=len(text.encode()), legacy_source_digest=digest,
            digest_verification='exact', materializer_version='v1'), config=config(),
        job_type='build_index', idempotency_key='request-1')


def parsed(text='Returns within 30 days.'):
    return ParsedSourceV1(source_material_sha256=text_sha256(text), parser=config().parser.identity,
        normalization_version='identity-v1', normalized_text=text, normalized_text_sha256=text_sha256(text),
        normalized_text_length=len(text), segments=(SourceSegmentV1(start=0, end=len(text), page=None, section_path=()),), warnings=())


def plan(text='Returns within 30 days.'):
    digest=text_sha256(text)
    provenance=ChunkProvenanceV1(source_material_sha256=digest, normalized_text_sha256=digest,
        parser=config().parser.identity, normalization_version='identity-v1', mapping_quality='exact',
        spans=(ProvenanceSpanV1(text_start=0, text_end=len(text), source_start=0, source_end=len(text), page=None),),
        context_group_id=None, warnings=())
    candidate=ChunkCandidateV1(ordinal=0, text=text, text_sha256=digest, token_count=len(text),
        page_start=None, page_end=None, offset_basis='normalized_text_codepoints', offset_start=0, offset_end=len(text),
        section_path=(), provenance=provenance)
    return ChunkPlanV1(source_material_sha256=digest, normalized_text_sha256=digest,
        chunker=config().chunker.identity, tokenizer=FixtureTokenizer().identity, chunks=(candidate,))


def batch(texts=('first', 'second')):
    return EmbeddingBatchRequestV1(config=embedding_config(), limits=limits(), items=tuple(
        EmbeddingItemV1(chunk_id=f'chunk-{i}', ordinal=i, exact_input=text, input_sha256=text_sha256(text), token_count=len(text))
        for i,text in enumerate(texts)))
