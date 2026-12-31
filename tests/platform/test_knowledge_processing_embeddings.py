"""Offline provider, association, float32 and resource-contract qualification."""
import math
from dataclasses import FrozenInstanceError

import pytest
from pydantic import ValidationError

from controlplane.knowledge_processing.contracts import EmbeddingBatchRequestV1, EmbeddingItemV1
from controlplane.knowledge_processing.embedding_validation import validate_embedding_request, validate_embedding_result
from controlplane.knowledge_processing.mock import DeterministicMockEmbeddingProvider, MockCodepointTokenizer, MockFault
from controlplane.knowledge_processing.protocols import EmbeddingProvider, ExecutionControl, Tokenizer
from tests.knowledge_processing_fixtures import Control, FixtureTokenizer, batch, embedding_config, limits


def run(request=None, fault=MockFault.NONE):
    request=request or batch()
    raw=DeterministicMockEmbeddingProvider(FixtureTokenizer(),fault).embed(request,Control())
    return validate_embedding_result(request,raw,FixtureTokenizer())


def test_determinism_protocols_float32_and_manifest():
    provider=DeterministicMockEmbeddingProvider(FixtureTokenizer())
    assert isinstance(provider,EmbeddingProvider)
    assert isinstance(Control(),ExecutionControl)
    assert isinstance(MockCodepointTokenizer(),Tokenizer)
    assert MockCodepointTokenizer().count_tokens('é🙂')==2
    first=run()
    assert run()==first
    assert run().manifest_fingerprint()==first.manifest_fingerprint()
    assert first.items[0].vector==(-0.1640625,-0.3515625,-0.7021484375,0.0908203125)
    assert first.manifest_fingerprint()=='86ae139f3bd6fa2fad1fb68c58545c9c593a6767299a5381854adb81801a1872'
    assert first.items[0].vector!=first.items[1].vector
    assert len(first.items[0].stored_float32_sha256)==64
    with pytest.raises(FrozenInstanceError):
        first.configuration_fingerprint='x'
    with pytest.raises(FrozenInstanceError):
        provider.fault=MockFault.ZERO


@pytest.mark.parametrize('fault', [f for f in MockFault if f not in {MockFault.NONE,MockFault.REORDERED}])
def test_fault_injection_rejected(fault):
    with pytest.raises((ValueError,ValidationError)):
        run(fault=fault)


def test_reordered_results_are_matched_by_id_and_canonicalized():
    assert run(fault=MockFault.REORDERED)==run()
    assert run(fault=MockFault.REORDERED).manifest_fingerprint()==run().manifest_fingerprint()


@pytest.mark.parametrize('vector', [(True,1.,2.,3.),('1',1.,2.,3.),(float('inf'),1.,2.,3.),
    (1e40,1.,2.,3.),(1e-60,0.,0.,0.),(0.,0.,0.,0.),(),(1.,2.),None])
def test_malformed_nonfinite_overflow_zero_underflow_and_dimensions(vector):
    request=batch()
    raw=DeterministicMockEmbeddingProvider(FixtureTokenizer()).embed(request,Control()).model_dump(mode='python')
    items=list(raw['items'])
    items[0]={**items[0],'vector':vector}
    raw['items']=tuple(items)
    with pytest.raises((ValueError,ValidationError)):
        validate_embedding_result(request,raw,FixtureTokenizer())


def test_normalization_is_validated_never_silently_repaired():
    request=batch()
    space=request.config.space.model_copy(update={'normalization':'unit_l2'})
    request=request.model_copy(update={'config':request.config.model_copy(update={'space':space})})
    checked=run(request)
    assert math.isclose(math.sqrt(sum(x*x for x in checked.items[0].vector)),1.,abs_tol=1e-5)
    raw=DeterministicMockEmbeddingProvider(FixtureTokenizer()).embed(request,Control()).model_dump(mode='python')
    items=list(raw['items'])
    items[0]={**items[0],'vector':(2.,0.,0.,0.)}
    with pytest.raises(ValueError,match='unit norm'):
        validate_embedding_result(request,{**raw,'items':tuple(items)},FixtureTokenizer())


def test_purpose_is_distinct_from_space_and_mock_geometry():
    document=batch()
    query=document.model_copy(update={'config':document.config.model_copy(update={'purpose':'query'})})
    a,b=run(document),run(query)
    assert a.space_fingerprint==b.space_fingerprint
    assert a.configuration_fingerprint!=b.configuration_fingerprint
    assert a.items==b.items  # Exact same input has same geometry in this mock.
    assert a.manifest_fingerprint()!=b.manifest_fingerprint()
    other=document.config.space.model_copy(update={'model_revision':'test-2'})
    assert run(document.model_copy(update={'config':document.config.model_copy(update={'space':other})})).items!=a.items


def test_provider_independent_external_implementation():
    class FixtureProvider:
        def embed(self,request,control):
            control.checkpoint()
            return {'contract_version':1,'space_fingerprint':request.config.space.space_fingerprint(),
                'configuration_fingerprint':request.config.configuration_fingerprint(),
                'items':tuple({'chunk_id':i.chunk_id,'input_sha256':i.input_sha256,'vector':(1.,2.,3.,4.)} for i in reversed(request.items))}
    provider=FixtureProvider()
    assert isinstance(provider,EmbeddingProvider)
    checked=validate_embedding_result(batch(),provider.embed(batch(),Control()),FixtureTokenizer())
    assert tuple(i.chunk_id for i in checked.items)==('chunk-0','chunk-1')


def test_batch_bounds_duplicates_hashes_and_lying_token_counts():
    request=batch()
    for changes in ({'items':()}, {'items':(request.items[0],request.items[0])},
        {'limits':limits().model_copy(update={'batch_items':1})},
        {'limits':limits().model_copy(update={'batch_tokens':10})},
        {'limits':limits().model_copy(update={'batch_bytes':3})},
        {'config':embedding_config().model_copy(update={'max_input_tokens':1})}):
        with pytest.raises(ValidationError):
            request.model_copy(update=changes)
    with pytest.raises(ValidationError):
        request.items[0].model_copy(update={'input_sha256':'0'*64})
    lying=request.model_copy(update={'items':(request.items[0].model_copy(update={'token_count':1}),)})
    with pytest.raises(ValueError,match='token count'):
        validate_embedding_request(lying,FixtureTokenizer())
    class WrongTokenizer(FixtureTokenizer):
        @property
        def identity(self):
            return super().identity.model_copy(update={'revision':'v2'})
    with pytest.raises(ValueError,match='tokenizer identity'):
        validate_embedding_request(request,WrongTokenizer())


def test_controls_can_stop_execution_and_mock_never_selects_real_provider():
    class Cancelled:
        def checkpoint(self):
            raise TimeoutError('test cancellation')
    with pytest.raises(TimeoutError):
        DeterministicMockEmbeddingProvider(FixtureTokenizer()).embed(batch(),Cancelled())
    request=batch()
    other=request.model_copy(update={'config':request.config.model_copy(update={'space':request.config.space.model_copy(update={'provider_adapter':'openai'})})})
    with pytest.raises(ValueError,match='mock provider'):
        run(other)


def test_json_results_and_metadata_unknown_fields_rejected():
    request=batch()
    result=DeterministicMockEmbeddingProvider(FixtureTokenizer()).embed(request,Control())
    reloaded=type(result).model_validate_json(result.model_dump_json())
    assert validate_embedding_result(request,reloaded,FixtureTokenizer())==run()
    with pytest.raises(ValidationError):
        result.model_copy(update={'endpoint':'https://example.test'})


def test_vector_output_byte_budgets():
    r=batch()
    with pytest.raises(ValidationError,match='output byte budget'):
        r.model_copy(update={'limits':r.limits.model_copy(update={'batch_vector_bytes':16})})
    with pytest.raises(ValidationError,match='aggregate/memory'):
        r.limits.model_copy(update={'total_vector_bytes':512})
    with pytest.raises(ValidationError,match='aggregate/memory'):
        r.limits.model_copy(update={'memory_bytes':1024,'batch_vector_bytes':2048})
