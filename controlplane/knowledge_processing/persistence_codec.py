"""Pure bounded persistence codec. No database, provider, worker or authority lookup."""
import json
import math
import struct
import hashlib
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .canonical import Domain, canonical_bytes, fingerprint
from .configuration import Digest, FrozenDTO, Identity, Label
from .contracts import ProcessingRequestV1, ChunkPlanV1

REQUEST_BYTES = 65_536
POLICY_BYTES = 8192
PLAN_BYTES = 64*1024*1024
MANIFEST_BYTES = 4*1024*1024


@dataclass(frozen=True)
class ParseBudget:
    max_bytes: int
    max_depth: int = 32
    max_nodes: int = 1_000_000
    max_string_bytes: int = 512*1024


def _prescan(text: str, budget: ParseBudget):
    depth = nodes = string_bytes = 0
    in_string = escaped = atom = False
    for char in text:
        if in_string:
            string_bytes += len(char.encode('utf-8'))
            if string_bytes > budget.max_string_bytes:
                raise ValueError('JSON string budget exceeded')
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char in '[{':
            depth += 1
            nodes += 1
            atom = False
            if depth > budget.max_depth:
                raise ValueError('JSON depth budget exceeded')
        elif char in ']}':
            depth -= 1
            atom = False
            if depth < 0:
                raise ValueError('malformed JSON nesting')
        elif char == '"':
            nodes += 1
            in_string = True
            escaped = False
            string_bytes = 0
            atom = False
        elif char in ' \r\t\n,:':
            atom = False
        elif not atom:
            nodes += 1
            atom = True
        if nodes > budget.max_nodes:
            raise ValueError('JSON node budget exceeded')
    if depth or in_string:
        raise ValueError('incomplete JSON')


def bounded_json(raw: str | bytes, budget: ParseBudget):
    if type(raw) not in (str, bytes) or len(raw) > budget.max_bytes:
        raise ValueError('JSON byte budget/type invalid')
    if type(raw) is str:
        # Count in small bounded buffers before allocating the full UTF-8 copy.
        # A short non-ASCII str can require more bytes than its character count.
        size = 0
        for start in range(0, len(raw), 4096):
            size += len(raw[start:start+4096].encode('utf-8', errors='strict'))
            if size > budget.max_bytes:
                raise ValueError('JSON encoded byte budget exceeded')
        binary = raw.encode('utf-8', errors='strict')
    else:
        binary = raw
    if len(binary) > budget.max_bytes or binary.startswith(b'\xef\xbb\xbf'):
        raise ValueError('JSON byte budget/BOM invalid')
    text = binary.decode('utf-8', errors='strict')
    _prescan(text, budget)  # Runs before recursive JSON allocation.
    def pairs(entries):
        result = {}
        for key, value in entries:
            if key in result:
                raise ValueError('duplicate JSON key')
            result[key] = value
        return result
    def integer(value):
        if len(value.lstrip('-')) > 16:
            raise ValueError('JSON integer range exceeded')
        result = int(value)
        if abs(result) > 2**53-1:
            raise ValueError('JSON integer range exceeded')
        return result
    def forbidden(_):
        raise ValueError('non-integer/nonfinite JSON number prohibited')
    value = json.loads(text, object_pairs_hook=pairs, parse_int=integer,
                       parse_float=forbidden, parse_constant=forbidden)
    # Validate decoded escapes/surrogates too; canonical payloads prohibit NUL.
    def strings(item):
        if isinstance(item, str):
            if '\x00' in item:
                raise ValueError('NUL prohibited')
            item.encode('utf-8', errors='strict')
        elif isinstance(item, dict):
            for key, child in item.items():
                strings(key)
                strings(child)
        elif isinstance(item, list):
            for child in item:
                strings(child)
    strings(value)
    canonical_bytes(value)
    return value


def encode_dto(dto: FrozenDTO, max_bytes: int) -> str:
    binary = canonical_bytes(dto.canonical_payload())
    bounded_json(binary, ParseBudget(max_bytes))
    return binary.decode('utf-8')


def decode_dto(raw: str | bytes, dto_type, max_bytes: int):
    value = bounded_json(raw, ParseBudget(max_bytes))
    dto = dto_type.model_validate_json(canonical_bytes(value))
    expected = encode_dto(dto, max_bytes).encode('utf-8')
    actual = raw.encode('utf-8') if type(raw) is str else raw
    if expected != actual:
        raise ValueError('persisted JSON is not exact canonical DTO bytes')
    return dto


class ExecutionPolicyV1(FrozenDTO):
    contract_version: Literal[1] = 1
    max_attempts: Annotated[int, Field(ge=1, le=10)]
    job_timeout_ms: Annotated[int, Field(ge=1, le=2**31-1)]
    lease_ms: Annotated[int, Field(ge=1, le=2**31-1)]
    heartbeat_ms: Annotated[int, Field(ge=1, le=2**31-1)]
    retry_base_ms: Annotated[int, Field(ge=0, le=2**31-1)]
    retry_cap_ms: Annotated[int, Field(ge=0, le=2**31-1)]
    jitter: Literal['deterministic-bounded-v1']
    vector_storage_policy: Literal['binary-authoritative-f32-v1']

    @model_validator(mode='after')
    def limits(self):
        if not self.heartbeat_ms < self.lease_ms <= self.job_timeout_ms:
            raise ValueError('invalid heartbeat/lease/job time budget')
        if not self.retry_base_ms <= self.retry_cap_ms <= self.job_timeout_ms:
            raise ValueError('invalid retry budget')
        return self


@dataclass(frozen=True)
class RequestRecord:
    request: ProcessingRequestV1
    policy: ExecutionPolicyV1
    request_canonical: str
    execution_policy_canonical: str
    request_fingerprint: str
    configuration_fingerprint: str
    source_material_fingerprint: str
    execution_policy_fingerprint: str
    enqueue_fingerprint: str
    embedding_space_fingerprint: str | None
    embedding_input_fingerprint: str | None


def reconstruct_request(raw: str, policy_raw: str, *, trusted_tenant_id: str) -> RequestRecord:
    request = decode_dto(raw, ProcessingRequestV1, REQUEST_BYTES)
    policy = decode_dto(policy_raw, ExecutionPolicyV1, POLICY_BYTES)
    if not policy.lease_ms <= request.config.limits.attempt_timeout_ms <= policy.job_timeout_ms:
        raise ValueError('policy/processing timeout mismatch')
    request_fp = request.request_fingerprint(trusted_tenant_id=trusted_tenant_id)
    policy_fp = fingerprint(Domain.EXECUTION_POLICY, policy.canonical_payload())
    enqueue_fp = fingerprint(Domain.ENQUEUE_ENVELOPE, {'request_fingerprint': request_fp,
        'execution_policy_fingerprint': policy_fp, 'vector_storage_policy': policy.vector_storage_policy})
    embedding = request.config.embedding
    return RequestRecord(request, policy, raw, policy_raw, request_fp,
        request.config.configuration_fingerprint(), request.material.material_fingerprint(), policy_fp, enqueue_fp,
        embedding.space.space_fingerprint() if embedding else None,
        embedding.configuration_fingerprint() if embedding else None)


def verify_request_record(record: RequestRecord, columns: dict, *, trusted_tenant_id: str) -> None:
    # Compare trusted row scope, not a tenant field in JSON. Reconstruct every hash.
    expected = reconstruct_request(record.request_canonical, record.execution_policy_canonical,
                                   trusted_tenant_id=trusted_tenant_id)
    request = expected.request
    values = {name: getattr(expected, name) for name in (
        'request_canonical', 'execution_policy_canonical', 'request_fingerprint', 'configuration_fingerprint',
        'source_material_fingerprint', 'execution_policy_fingerprint', 'enqueue_fingerprint',
        'embedding_space_fingerprint', 'embedding_input_fingerprint')}
    values.update(tenant_id=trusted_tenant_id, document_id=request.source.document_id,
        source_version_id=request.source.source_version_id, job_type=request.job_type,
        idempotency_key=request.idempotency_key, mode=request.config.mode, dto_version=1,
        canonicalization_version='kp-json-v1')
    if any(columns.get(name) != value for name, value in values.items()):
        raise ValueError('persisted request column/fingerprint mismatch')


class RunManifestItemV1(FrozenDTO):
    ordinal: Annotated[int, Field(ge=0, le=4999)]
    chunk_id: Identity
    input_sha256: Digest
    stored_float32_sha256: Digest


class RunManifestV1(FrozenDTO):
    contract_version: Literal[1] = 1
    space_fingerprint: Digest
    configuration_fingerprint: Digest
    dimensions: Annotated[int, Field(ge=1, le=16000)]
    items: Annotated[tuple[RunManifestItemV1, ...], Field(min_length=1, max_length=5000)]

    @model_validator(mode='after')
    def ordering(self):
        if tuple(i.ordinal for i in self.items) != tuple(range(len(self.items))):
            raise ValueError('manifest ordinals not contiguous')
        if len({i.chunk_id for i in self.items}) != len(self.items):
            raise ValueError('duplicate manifest chunk')
        return self

    def manifest_fingerprint(self):
        return fingerprint(Domain.EMBEDDING_RUN_MANIFEST, self.canonical_payload())


def decode_plan(raw: str) -> ChunkPlanV1:
    return decode_dto(raw, ChunkPlanV1, PLAN_BYTES)


def float32_bytes(values) -> bytes:
    if type(values) not in (tuple, list) or not 1 <= len(values) <= 16000:
        raise ValueError('invalid float32 vector container/dimension')
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in values):
        raise ValueError('invalid float32 element')
    try:
        binary = struct.pack('<' + 'f'*len(values), *values)
    except (OverflowError, struct.error) as exc:
        raise ValueError('float32 overflow') from exc
    unpack_float32(binary)
    return binary


def unpack_float32(binary: bytes) -> tuple[float, ...]:
    if type(binary) is not bytes or len(binary) % 4 or not 4 <= len(binary) <= 16000*4:
        raise ValueError('invalid float32 bytes')
    values = struct.unpack('<' + 'f'*(len(binary)//4), binary)
    if not all(math.isfinite(x) for x in values) or not any(x != 0 for x in values):
        raise ValueError('nonfinite/all-zero float32 vector')
    return values


def stored_float32_hash(binary: bytes) -> str:
    unpack_float32(binary)
    return hashlib.sha256(b'resolv.knowledge\0stored-float32-le-v1\0' +
                          (len(binary)//4).to_bytes(4, 'little') + binary).hexdigest()


@dataclass(frozen=True)
class ReadbackComparison:
    status: str
    original_hash: str
    observed_hash: str


def compare_readback(original: bytes, observed) -> ReadbackComparison:
    expected = unpack_float32(original)
    actual = float32_bytes(observed)
    if len(actual) != len(original):
        raise ValueError('readback dimension mismatch')
    if actual == original:
        status = 'exact'
    else:
        for i, (a,b) in enumerate(zip(expected, unpack_float32(actual), strict=True)):
            if original[i*4:(i+1)*4] != actual[i*4:(i+1)*4] and not (a == 0 and b == 0):
                raise ValueError('nonzero float32 readback changed')
        status = 'signed_zero_equivalent'
    return ReadbackComparison(status, stored_float32_hash(original), stored_float32_hash(actual))
