"""Pure interfaces. Cancellation/deadline capabilities are not serialized DTO fields."""
from collections.abc import Mapping
from typing import Protocol, runtime_checkable

from .configuration import ProcessingConfigV1, TokenizerIdentityV1
from .contracts import (
    ChunkPlanV1, EmbeddingBatchRequestV1, EmbeddingBatchResultV1, ParsedSourceV1, ProcessingRequestV1,
)


@runtime_checkable
class ExecutionControl(Protocol):
    def checkpoint(self) -> None:
        """Raise on cancellation/deadline; no SQL lease implementation in M1."""
        ...


@runtime_checkable
class Tokenizer(Protocol):
    @property
    def identity(self) -> TokenizerIdentityV1: ...
    def count_tokens(self, text: str) -> int: ...


@runtime_checkable
class Parser(Protocol):
    def parse(self, material: bytes, request: ProcessingRequestV1, control: ExecutionControl) -> ParsedSourceV1: ...


@runtime_checkable
class Chunker(Protocol):
    def chunk(self, parsed: ParsedSourceV1, config: ProcessingConfigV1,
              tokenizer: Tokenizer, control: ExecutionControl) -> ChunkPlanV1: ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    def embed(self, request: EmbeddingBatchRequestV1, control: ExecutionControl) -> EmbeddingBatchResultV1 | Mapping[str, object]:
        """Provider output remains untrusted until validate_embedding_result()."""
        ...
