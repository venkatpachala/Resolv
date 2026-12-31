"""Pure M1 contract/configuration/fingerprint qualification."""
import json

import pytest
from pydantic import ValidationError

from controlplane.knowledge_processing.canonical import Domain, canonical_bytes, fingerprint, text_sha256
from controlplane.knowledge_processing.configuration import ProcessingConfigV1, ResourceLimitsV1
from controlplane.knowledge_processing.contracts import (
    ChunkCandidateV1, ChunkPlanV1, IndexOutcomeV1, ParsedSourceV1, ProcessingRequestV1,
    SourceMaterialIdentityV1,
)
from controlplane.knowledge_processing.processing_validation import validate_chunk_plan, validate_parsed_source, validate_source_material
from controlplane.knowledge_processing.protocols import Chunker, Parser, Tokenizer
from tests.knowledge_processing_fixtures import FixtureTokenizer, batch, config, embedding_config, limits, parsed, plan, request


@pytest.mark.parametrize('factory', [config, request, parsed, plan, batch, embedding_config, limits])
def test_unknown_fields_frozen_copies_and_json_roundtrip(factory):
    value=factory()
    payload=value.model_dump(mode='python')
    with pytest.raises(ValidationError):
        type(value).model_validate({**payload, 'api_key': 'secret'})
    with pytest.raises(ValidationError):
        value.contract_version=2 if hasattr(value, 'contract_version') else 2
    with pytest.raises(ValidationError):
        value.model_copy(update={'unknown': 'value'})
    assert type(value).model_validate_json(value.model_dump_json()) == value


@pytest.mark.parametrize('name,value', [('source_bytes',0), ('chunks',5001), ('pages',201),
    ('memory_bytes',0), ('provider_calls',0), ('batch_items',257), ('batch_tokens',1.5),
    ('batch_items',True), ('source_bytes','1024'), ('attempt_timeout_ms',0)])
def test_strict_resource_bounds(name,value):
    with pytest.raises(ValidationError):
        limits().model_copy(update={name:value})


@pytest.mark.parametrize('field', ['tenant_id','endpoint','base_url','database_url','path','api_key','options'])
def test_config_disallows_authority_secret_endpoint_path_and_unreviewed_options(field):
    with pytest.raises(ValidationError):
        config().model_copy(update={field:'untrusted'})
    with pytest.raises(ValidationError):
        embedding_config().space.model_copy(update={field:'untrusted'})
    with pytest.raises(ValidationError):
        request().model_copy(update={field:'untrusted'})


@pytest.mark.parametrize('name', ['/tmp/model','C:\\weights','https://example.test','../tokenizer','name\n'])
def test_component_labels_are_not_paths_or_endpoints(name):
    with pytest.raises(ValidationError):
        embedding_config().space.model_copy(update={'model_identifier':name})


@pytest.mark.parametrize('version', [True,1.,'1',2])
def test_version_is_strict_integer_one(version):
    with pytest.raises(ValidationError):
        config().model_copy(update={'contract_version':version})


def test_configuration_consistency_and_deep_immutability():
    c=config()
    with pytest.raises(ValidationError):
        c.parser.identity.name='new'
    for changes in ({'mode':'sparse'}, {'embedding':None},
        {'embedding':c.embedding.model_copy(update={'purpose':'query'})},
        {'chunker':c.chunker.model_copy(update={'max_tokens':65})},
        {'limits':c.limits.model_copy(update={'total_chunk_tokens':32})}):
        with pytest.raises(ValidationError):
            c.model_copy(update=changes)
    for changes in ({'target_tokens':4}, {'overlap_tokens':32}, {'max_tokens':16}):
        with pytest.raises(ValidationError):
            c.chunker.model_copy(update=changes)
    with pytest.raises(ValidationError):
        c.limits.model_copy(update={'parse_timeout_ms':4000})
    with pytest.raises(ValidationError):
        c.limits.model_copy(update={'batch_tokens':4096})
    with pytest.raises(ValidationError):
        c.limits.model_copy(update={'batch_bytes':16384})
    sparse=c.model_copy(update={'mode':'sparse','embedding':None})
    assert sparse.embedding is None


def test_canonical_golden_unicode_numeric_and_domain_separation():
    assert canonical_bytes({'z':True,'é':['é','e\u0301',-0,None], 'a':2}) == '{"a":2,"z":true,"é":["é","é",0,null]}'.encode()
    assert canonical_bytes({'b':1,'a':2}) == canonical_bytes({'a':2,'b':1})
    assert canonical_bytes('é') != canonical_bytes('e\u0301')
    assert canonical_bytes(True) != canonical_bytes(1)
    import hashlib
    assert fingerprint(Domain.CONFIGURATION, {'a':1}) == hashlib.sha256(b'resolv.knowledge\0kp-json-v1\0configuration-v1\0{"a":1}').hexdigest()
    assert fingerprint(Domain.CONFIGURATION,{}) != fingerprint(Domain.REQUEST,{})
    assert canonical_bytes(2**53-1) == b'9007199254740991'


@pytest.mark.parametrize('value', [1.,-0.,float('nan'),float('inf'),{1:'key'},2**53,{'x':object()},'\ud800'])
def test_noncanonical_values_rejected(value):
    with pytest.raises((ValueError,UnicodeError)):
        canonical_bytes(value)


def test_canonical_depth_cycles_and_unknown_domain():
    cyclic=[]
    cyclic.append(cyclic)
    with pytest.raises(ValueError):
        canonical_bytes(cyclic)
    with pytest.raises(ValueError):
        fingerprint('arbitrary-domain',{})


def test_fingerprints_change_with_relevant_fields():
    c=config()
    fp=c.configuration_fingerprint()
    changes=[{'parser':c.parser.model_copy(update={'normalization_version':'v2'})},
        {'chunker':c.chunker.model_copy(update={'target_tokens':31})},
        {'limits':c.limits.model_copy(update={'memory_bytes':2*1024*1024})},
        {'embedding':c.embedding.model_copy(update={'preprocessing_version':'v2'})}]
    assert all(c.model_copy(update=x).configuration_fingerprint()!=fp for x in changes)
    assert ProcessingConfigV1.model_validate_json(c.model_dump_json()).configuration_fingerprint()==fp
    space=c.embedding.space
    for key,value in [('model_identifier','other'),('model_revision','test-2'),('dimensions',5),
                      ('normalization','unit_l2'),('adapter_version','v2')]:
        assert space.model_copy(update={key:value}).space_fingerprint()!=space.space_fingerprint()
    query=c.embedding.model_copy(update={'purpose':'query','preprocessing_version':'query-v1'})
    assert query.space.space_fingerprint()==space.space_fingerprint()
    assert query.configuration_fingerprint()!=c.embedding.configuration_fingerprint()


def test_request_fingerprint_tenant_context_and_idempotency_conflict():
    r=request()
    assert r.request_fingerprint(trusted_tenant_id='tenant-a') != r.request_fingerprint(trusted_tenant_id='tenant-b')
    copy=r.model_copy(update={'idempotency_key':'other-key'})
    r.assert_same_request(copy,trusted_tenant_id='tenant-a')
    with pytest.raises(ValueError,match='conflict'):
        r.assert_same_request(r.model_copy(update={'config':config().model_copy(update={'limits':limits().model_copy(update={'pages':10})})}),trusted_tenant_id='tenant-a')
    with pytest.raises(ValidationError):
        r.request_fingerprint(trusted_tenant_id='/forged/path')


def test_source_identity_reconstruction_and_limits():
    r=request()
    with pytest.raises(ValidationError):
        r.material.model_copy(update={'legacy_source_digest':'0'*64})
    legacy=r.material.model_copy(update={'source_type':'legacy_reconstructed_text','material_kind':'reconstructed_chunks',
                                         'digest_verification':'reconstructed'})
    with pytest.raises(ValidationError,match='reconstructed'):
        r.model_copy(update={'material':legacy})
    with pytest.raises(ValidationError):
        r.model_copy(update={'material':r.material.model_copy(update={'byte_length':8193})})


def test_parser_chunk_context_and_aggregate_validation():
    r,p,c=request(),parsed(),plan()
    validate_parsed_source(r,p)
    validate_chunk_plan(r,p,c,FixtureTokenizer())
    with pytest.raises(ValidationError):
        p.model_copy(update={'normalized_text_length':1})
    with pytest.raises(ValidationError):
        p.model_copy(update={'normalized_text_sha256':'0'*64})
    with pytest.raises(ValueError):
        validate_parsed_source(r,p.model_copy(update={'normalization_version':'wrong'}))
    with pytest.raises(ValueError):
        validate_chunk_plan(r,p,c.model_copy(update={'chunker':c.chunker.model_copy(update={'version':'v2'})}),FixtureTokenizer())
    over=r.model_copy(update={'config':r.config.model_copy(update={'limits':r.config.limits.model_copy(update={'normalized_characters':1})})})
    with pytest.raises(ValueError):
        validate_parsed_source(over,p)
    chunks=tuple(c.chunks[0].model_copy(update={'ordinal':i}) for i in range(3))
    more=c.model_copy(update={'chunks':chunks})
    bounded=r.model_copy(update={'config':r.config.model_copy(update={'limits':r.config.limits.model_copy(update={'total_chunk_tokens':64})})})
    with pytest.raises(ValueError,match='aggregate'):
        validate_chunk_plan(bounded,p,more,FixtureTokenizer())


@pytest.mark.parametrize('change', [{'ordinal':1},{'page_start':1},{'offset_end':None},
    {'text_sha256':'0'*64},{'token_count':True},{'text':'\ud800'}])
def test_chunk_shape_hash_provenance_rejection(change):
    with pytest.raises((ValidationError,UnicodeError)):
        plan().chunks[0].model_copy(update=change) if 'ordinal' not in change else plan().model_copy(update={'chunks':(plan().chunks[0].model_copy(update=change),)})


def test_contextual_provenance_and_false_token_claims_rejected():
    p=plan()
    chunk=p.chunks[0]
    with pytest.raises(ValueError):
        validate_chunk_plan(request(),parsed(),p.model_copy(update={'chunks':(chunk.model_copy(update={'token_count':1}),)}),FixtureTokenizer())
    bad=chunk.provenance.spans[0].model_copy(update={'source_start':1,'source_end':len(chunk.text)+1})
    wrong=chunk.model_copy(update={'offset_basis':'unavailable','offset_start':None,'offset_end':None,
                                  'provenance':chunk.provenance.model_copy(update={'spans':(bad,)})})
    with pytest.raises(ValueError):
        validate_chunk_plan(request(),parsed(),p.model_copy(update={'chunks':(wrong,)}),FixtureTokenizer())
    unknown=chunk.provenance.model_copy(update={'mapping_quality':'unavailable','spans':()})
    unavailable=chunk.model_copy(update={'offset_basis':'unavailable','offset_start':None,'offset_end':None,'provenance':unknown})
    validate_chunk_plan(request(),parsed(),p.model_copy(update={'chunks':(unavailable,)}),FixtureTokenizer())


def test_index_outcomes_are_metadata_not_database_readiness():
    values=dict(job_id='job',attempt_id='attempt',index_run_id='run',source_version_id='source',configuration_fingerprint='a'*64,
        chunk_manifest_sha256='b'*64,embedding_manifest_sha256='c'*64,mode='hybrid',actual_chunk_count=2,
        actual_embedded_count=2,outcome='ready',error_code=None)
    ready=IndexOutcomeV1(**values)
    assert ready.outcome=='ready'
    for change in ({'actual_embedded_count':1},{'actual_chunk_count':0},{'mode':'sparse'},
                   {'outcome':'failed'},{'error_code':'raw exception'},{'chunk_manifest_sha256':None}):
        with pytest.raises(ValidationError):
            ready.model_copy(update=change)


def test_parser_chunker_tokenizer_protocols_are_provider_independent():
    class FixtureParser:
        def parse(self, material, request, control):
            control.checkpoint()
            return parsed(material.decode())
    class FixtureChunker:
        def chunk(self, result, config, tokenizer, control):
            control.checkpoint()
            return plan(result.normalized_text)
    assert isinstance(FixtureParser(),Parser)
    assert isinstance(FixtureChunker(),Chunker)
    assert isinstance(FixtureTokenizer(),Tokenizer)


def test_source_bytes_and_detached_payloads():
    r=request()
    validate_source_material(r,b'Returns within 30 days.')
    for material in (b'different', b'Returns within 40 days.', '/tmp/input', bytearray(b'input')):
        with pytest.raises(ValueError):
            validate_source_material(r,material)
    payload=r.config.canonical_payload()
    payload['limits']['pages']=1
    assert r.config.limits.pages==20
    assert r.config.configuration_fingerprint()=='2319384e482f5a51d20956905c802149f190dc88b5c1d2835fb50fe0bf78fe11'


def test_manifest_fingerprints_and_plan_call_budgets():
    p=plan()
    assert p.manifest_fingerprint()==ChunkPlanV1.model_validate_json(p.model_dump_json()).manifest_fingerprint()
    chunk=p.chunks[0]
    changed=chunk.model_copy(update={'section_path':('Exceptions',)})
    assert p.model_copy(update={'chunks':(changed,)}).manifest_fingerprint()!=p.manifest_fingerprint()
    many=p.model_copy(update={'chunks':tuple(chunk.model_copy(update={'ordinal':i}) for i in range(5))})
    r=request()
    bounded=r.config.model_copy(update={'limits':r.config.limits.model_copy(update={'provider_calls':1})})
    with pytest.raises(ValueError,match='call budget'):
        validate_chunk_plan(r.model_copy(update={'config':bounded}),parsed(),many,FixtureTokenizer())
    bounded=r.config.model_copy(update={'limits':r.config.limits.model_copy(update={'total_embedding_tokens':128,'batch_tokens':128})})
    over=p.model_copy(update={'chunks':tuple(chunk.model_copy(update={'ordinal':i}) for i in range(6))})
    with pytest.raises(ValueError,match='aggregate embedding'):
        validate_chunk_plan(r.model_copy(update={'config':bounded}),parsed(),over,FixtureTokenizer())
