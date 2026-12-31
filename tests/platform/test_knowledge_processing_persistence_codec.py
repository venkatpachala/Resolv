"""M2-A pure bounded canonical persistence and binary reconstruction."""
import json
import struct
from dataclasses import asdict

import pytest

from controlplane.knowledge_processing import persistence_codec as codec
from controlplane.knowledge_processing.canonical import canonical_bytes
from tests.knowledge_processing_fixtures import request, plan, batch, FixtureTokenizer, Control
from controlplane.knowledge_processing.mock import DeterministicMockEmbeddingProvider
from controlplane.knowledge_processing.embedding_validation import validate_embedding_result


def policy():
    return codec.ExecutionPolicyV1(max_attempts=3,job_timeout_ms=10000,lease_ms=1000,heartbeat_ms=100,
        retry_base_ms=100,retry_cap_ms=1000,jitter='deterministic-bounded-v1',vector_storage_policy='binary-authoritative-f32-v1')


def record():
    return codec.reconstruct_request(codec.encode_dto(request(),codec.REQUEST_BYTES),
        codec.encode_dto(policy(),codec.POLICY_BYTES),trusted_tenant_id='tenant-a')


@pytest.mark.parametrize('raw', ['{"x":1,"x":2}','{"a":{"x":1,"x":2}}',
    '{"a":[{"b":{"x":1,"x":2}}]}','{"a":{"x":1,"\\u0078":2}}',
    '{"a":{"b":{"c":{"d":1,"d":2}}}}'])
def test_duplicate_keys_including_escaped_nested_levels(raw):
    with pytest.raises(ValueError,match='duplicate'):
        codec.bounded_json(raw,codec.ParseBudget(4096))


@pytest.mark.parametrize('raw', [b'\xef\xbb\xbf{}',b'\xff','{"a":1.0}','{"a":-0.0}',
    '{"a":NaN}','{"a":Infinity}','{"a":9007199254740992}','{"a":"\\ud800"}',
    '{"a":"\\u0000"}','{} trailing'])
def test_invalid_decodings_numbers_and_scalars(raw):
    with pytest.raises((ValueError,UnicodeError)):
        codec.bounded_json(raw,codec.ParseBudget(4096))


@pytest.mark.parametrize('raw,budget', [('['*33+'0'+']'*33,codec.ParseBudget(4096)),
    ('['+','.join('0' for _ in range(50))+']',codec.ParseBudget(4096,max_nodes=10)),
    ('"'+'a'*30+'"',codec.ParseBudget(4096,max_string_bytes=10)),(' '*100,codec.ParseBudget(10)),('é'*8,codec.ParseBudget(10))])
def test_bounds_before_recursive_json_allocation(monkeypatch,raw,budget):
    def forbidden(*args,**kwargs):
        pytest.fail('json.loads must not run for over-budget input')
    monkeypatch.setattr(codec.json,'loads',forbidden)
    with pytest.raises(ValueError):
        codec.bounded_json(raw,budget)


def test_request_policy_reconstruction_and_column_mismatch():
    r=record()
    assert r.request.config.configuration_fingerprint()==r.configuration_fingerprint
    columns={k:v for k,v in asdict(r).items() if k not in ('request','policy')}
    columns.update(tenant_id='tenant-a',document_id='doc-1',source_version_id='source-1',job_type='build_index',
        idempotency_key='request-1',mode='hybrid',dto_version=1,canonicalization_version='kp-json-v1')
    codec.verify_request_record(r,columns,trusted_tenant_id='tenant-a')
    for key in ('configuration_fingerprint','source_material_fingerprint','enqueue_fingerprint','tenant_id','document_id'):
        with pytest.raises(ValueError,match='mismatch'):
            codec.verify_request_record(r,{**columns,key:'forged'},trusted_tenant_id='tenant-a')
    other=codec.reconstruct_request(r.request_canonical,codec.encode_dto(policy().model_copy(update={'max_attempts':2}),codec.POLICY_BYTES),trusted_tenant_id='tenant-a')
    assert other.request_fingerprint==r.request_fingerprint
    assert other.enqueue_fingerprint!=r.enqueue_fingerprint
    with pytest.raises(ValueError,match='canonical'):
        codec.reconstruct_request(r.request_canonical+' ',r.execution_policy_canonical,trusted_tenant_id='tenant-a')
    with pytest.raises(ValueError):
        codec.reconstruct_request(r.request_canonical,codec.encode_dto(policy().model_copy(update={'lease_ms':4000}),codec.POLICY_BYTES),trusted_tenant_id='tenant-a')


def test_unicode_and_raw_persistence_roundtrip():
    r=request('Exceptions: café, e\u0301, 🙂')
    raw=codec.encode_dto(r,codec.REQUEST_BYTES)
    assert codec.decode_dto(raw,type(r),codec.REQUEST_BYTES)==r
    payload=json.loads(raw)
    payload['tenant_id']='forged'
    with pytest.raises(ValueError):
        codec.decode_dto(canonical_bytes(payload),type(r),codec.REQUEST_BYTES)
    chunk_plan=plan()
    assert codec.decode_plan(codec.encode_dto(chunk_plan,codec.PLAN_BYTES)).manifest_fingerprint()==chunk_plan.manifest_fingerprint()


def test_float32_binary_hash_matches_accepted_m1_and_signed_zero_policy():
    r=batch()
    checked=validate_embedding_result(r,DeterministicMockEmbeddingProvider(FixtureTokenizer()).embed(r,Control()),FixtureTokenizer())
    item=checked.items[0]
    binary=codec.float32_bytes(item.vector)
    assert codec.stored_float32_hash(binary)==item.stored_float32_sha256
    assert codec.compare_readback(binary,item.vector).status=='exact'
    original=codec.float32_bytes((-0.,1.,2.,3.))
    comparison=codec.compare_readback(original,(0.,1.,2.,3.))
    assert comparison.status=='signed_zero_equivalent'
    assert comparison.original_hash!=comparison.observed_hash
    assert original[:4]==b'\0\0\0\x80'
    with pytest.raises(ValueError,match='nonzero'):
        codec.compare_readback(original,(0.,1.,2.,4.))


@pytest.mark.parametrize('values', [(0.,0.),(1e-60,0.),(True,1.),(float('nan'),1.),(1e40,1.),()])
def test_invalid_binary_values(values):
    with pytest.raises(ValueError):
        codec.float32_bytes(values)


def test_synthetic_manifest_storage_qualification():
    # Repeated text simulates overlap; bounded aggregate DTO limits still apply.
    template=plan('x'*64)
    many=template.model_copy(update={'chunks':tuple(template.chunks[0].model_copy(update={'ordinal':i}) for i in range(1000))})
    encoded=codec.encode_dto(many,codec.PLAN_BYTES)
    assert codec.decode_plan(encoded)==many
    assert 64_000 < len(encoded.encode()) < codec.PLAN_BYTES
    with pytest.raises(ValueError):
        codec.decode_dto(encoded,type(many),1000)
    vectors=tuple([1.,-0.,0.,2.]*384)
    binary=codec.float32_bytes(vectors)
    assert len(binary)==1536*4  # Extra authoritative payload is 4 bytes/dimension.
    manifest=codec.RunManifestV1(space_fingerprint='a'*64,configuration_fingerprint='b'*64,dimensions=1536,
        items=tuple(codec.RunManifestItemV1(ordinal=i,chunk_id=f'chunk-{i}',input_sha256='c'*64,
            stored_float32_sha256=codec.stored_float32_hash(binary)) for i in range(1000)))
    text=codec.encode_dto(manifest,codec.MANIFEST_BYTES)
    assert codec.decode_dto(text,type(manifest),codec.MANIFEST_BYTES)==manifest
    assert len(text.encode())<codec.MANIFEST_BYTES


@pytest.mark.parametrize('depth',range(32))
def test_escaped_duplicate_keys_at_every_permitted_nested_object_depth(depth):
    raw='{"level":'*depth+'{"x":0,"\\u0078":1}'+'}'*depth
    with pytest.raises(ValueError,match='duplicate'):
        codec.bounded_json(raw,codec.ParseBudget(4096))
