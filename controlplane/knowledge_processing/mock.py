"""Offline execution controls. Neither codepoint counts nor vectors model semantics."""
import hashlib
import math
from dataclasses import dataclass
from enum import Enum

from .canonical import text_sha256
from .configuration import TokenizerIdentityV1
from .contracts import EmbeddingBatchRequestV1, EmbeddingBatchResultV1, EmbeddingResultItemV1
from .embedding_validation import validate_embedding_request
from .protocols import ExecutionControl, Tokenizer


@dataclass(frozen=True)
class MockCodepointTokenizer:
    @property
    def identity(self) -> TokenizerIdentityV1:
        return TokenizerIdentityV1(name='mock-codepoint', revision='v1',
            vocabulary_sha256=text_sha256('mock-codepoint-v1:unicode-scalar-count'),
            options_sha256=text_sha256('mock-codepoint-v1:no-normalization'))

    def count_tokens(self, text: str) -> int:
        text.encode('utf-8', errors='strict')
        return len(text)


class MockFault(str, Enum):
    NONE = 'none'
    MISSING = 'missing'
    EXTRA = 'extra'
    DUPLICATE = 'duplicate'
    REORDERED = 'reordered'
    MALFORMED = 'malformed'
    NON_FINITE = 'non_finite'
    ZERO = 'zero'
    DIMENSION = 'dimension'
    WRONG_INPUT = 'wrong_input'
    WRONG_CONFIG = 'wrong_config'


@dataclass(frozen=True)
class DeterministicMockEmbeddingProvider:
    tokenizer: Tokenizer
    fault: MockFault = MockFault.NONE

    def embed(self, request: EmbeddingBatchRequestV1, control: ExecutionControl):
        if not isinstance(self.fault, MockFault):
            raise ValueError('unknown mock fault')
        control.checkpoint()
        request = validate_embedding_request(request, self.tokenizer)
        space = request.config.space
        if space.provider_adapter != 'mock' or space.adapter_version != 'sha256-f32-v1':
            raise ValueError('mock provider requires its explicitly versioned adapter identity')
        seed = b'resolv.mock-embedding\0sha256-f32-v1\0' + bytes.fromhex(space.space_fingerprint())
        items = []
        for item in request.items:
            control.checkpoint()
            values = []
            for index in range(space.dimensions):
                digest = hashlib.sha256(seed + bytes.fromhex(item.input_sha256) + index.to_bytes(4, 'big')).digest()
                values.append((int.from_bytes(digest[:4], 'big') % 2047 - 1023) / 1024)
            if not any(values):
                values[0] = 0.5  # Specified mock generation rule, never validator repair.
            if space.normalization == 'unit_l2':
                norm = math.sqrt(math.fsum(x*x for x in values))
                values = [x / norm for x in values]
            items.append(EmbeddingResultItemV1(chunk_id=item.chunk_id, input_sha256=item.input_sha256, vector=tuple(values)))
        result = EmbeddingBatchResultV1(space_fingerprint=space.space_fingerprint(),
            configuration_fingerprint=request.config.configuration_fingerprint(), items=tuple(items))
        control.checkpoint()
        if self.fault is MockFault.NONE:
            return result
        raw = result.model_dump(mode='python')
        changed = [dict(item) for item in raw['items']]
        if self.fault is MockFault.MISSING:
            changed.pop()
        elif self.fault is MockFault.EXTRA:
            # At most 256 requested IDs; a bounded free synthetic ID is always available.
            used = {item['chunk_id'] for item in changed}
            extra = next('extra-' + str(i) for i in range(257) if 'extra-' + str(i) not in used)
            changed.append({**changed[0], 'chunk_id': extra})
        elif self.fault is MockFault.DUPLICATE:
            changed.append(dict(changed[0]))
        elif self.fault is MockFault.REORDERED:
            changed.reverse()
        elif self.fault is MockFault.MALFORMED:
            changed[0]['vector'] = ('not-a-number',)
        elif self.fault is MockFault.NON_FINITE:
            changed[0]['vector'] = (float('nan'),) * space.dimensions
        elif self.fault is MockFault.ZERO:
            changed[0]['vector'] = (0.,) * space.dimensions
        elif self.fault is MockFault.DIMENSION:
            changed[0]['vector'] = changed[0]['vector'] + (1.,)
        elif self.fault is MockFault.WRONG_INPUT:
            changed[0]['input_sha256'] = '0' * 64
        elif self.fault is MockFault.WRONG_CONFIG:
            raw['configuration_fingerprint'] = '0' * 64
        raw['items'] = tuple(changed)
        return raw
