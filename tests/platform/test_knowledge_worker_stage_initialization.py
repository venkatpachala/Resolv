"""Fresh-process native-stage setup probes; no native execution or catalog doubles."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


STAGE_TESTS = [
    ('negative', 'test_20_independent_authenticated_forged_context_denial'),
    ('negative', 'test_22_worker_dml_and_maintenance_denied'),
    ('negative', 'test_25_large_object_catalog_calls_denied'),
    ('negative', 'test_30_registry_tombstones_immutability_and_purge_fk'),
    ('tamper', 'test_60_real_catalog_tamper_rejected_in_rolled_back_transaction'),
    ('tamper', 'test_61_native_registry_attribute_tamper_rollback'),
    ('tamper', 'test_62_native_registry_fk_tamper_rollback'),
    ('lifecycle', 'test_40_concurrent_generation_two_and_third_active_denial'),
    ('lifecycle', 'test_41_rejected_stale_isolation_generation_reuse_and_revocation_race'),
    ('lifecycle', 'test_42_generation_four_preserves_revoked_tombstones'),
    ('lifecycle', 'test_50_prepared_statement_rechecks_binding_on_new_snapshot'),
    ('lifecycle', 'test_51_snapshot_soft_revocation_and_operator_termination_barrier'),
]

PROBE = r'''
import sys, os, json, subprocess, socket
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
from sqlalchemy.engine import Engine
from sqlalchemy.schema import MetaData
import psycopg2
def forbidden(*args, **kwargs):
    raise AssertionError('Stage setup must not connect, provision, migrate or execute a test')
Engine.connect = forbidden
MetaData.create_all = forbidden
psycopg2.connect = forbidden
socket.socket.connect = forbidden
subprocess.run = forbidden
from tests.platform import test_knowledge_worker_security_postgres as native
from db.session import Base
assert 'db.models' not in sys.modules
assert len(Base.metadata.tables) == 10
assert 'knowledge_documents' not in Base.metadata.tables
native.migrate.apply_migrations = forbidden
native.migrate.verify_schema = forbidden
stage, name, fault = sys.argv[2:]
os.environ.update(M3B_STAGE=stage, M3B_OPERATOR_ACK='1')
events = []
class EvidenceRejected(Exception): pass
def attestation_boundary():
    events.append('evidence')
    if fault == 'evidence':
        raise EvidenceRejected
native.load_attestation = attestation_boundary
if fault == 'wrong-stage':
    os.environ['M3B_STAGE'] = 'read-only'
if fault == 'ack':
    os.environ['M3B_OPERATOR_ACK'] = '0'
request = SimpleNamespace(node=SimpleNamespace(originalname=name, name=name+'[case]'))
setup = native.explicit_qualification_stage.__wrapped__
if fault != 'none':
    import pytest
    expected = {'evidence':EvidenceRejected, 'wrong-stage':pytest.skip.Exception, 'ack':pytest.fail.Exception}[fault]
    try: setup(request)
    except expected: pass
    else: raise AssertionError('Invalid admission unexpectedly passed')
    assert 'db.models' not in sys.modules
    assert events == (['evidence'] if fault == 'evidence' else [])
    print(json.dumps({'fault':fault, 'canonical':False}))
else:
    for _ in range(2):
        setup(request)
        from db import models
        assert models.Base is Base
        assert len(Base.metadata.tables) == 55
        assert models.SessionRow.__mapper__.relationships['cases'].mapper.class_ is models.CaseRow
        fields = {}
        for table, allowed in native.spec.WORKER_COLUMNS.items():
            columns = set(Base.metadata.tables[table].columns.keys())
            assert set(allowed) <= columns
            fields[table] = sorted(columns - set(allowed))
        assert len(fields) == 14
        assert 'pdf' in fields['knowledge_contents']
        assert 'text_content' in fields['knowledge_chunks']
        assert 'embedding' in fields['knowledge_embeddings']
        from db.knowledge_processing_models import CANDIDATES
        foreign_keys = targets = 0
        for name in native.spec.TABLES:
            for fk in Base.metadata.tables[name].foreign_key_constraints:
                foreign_keys += 1
                for element in fk.elements:
                    column = element.column
                    assert column.table is Base.metadata.tables[column.table.name]
                    targets += 1
        assert (foreign_keys, targets) == (23,79)
        for name, parent, columns in CANDIDATES:
            indexes = [i for i in Base.metadata.tables[parent].indexes if i.name == name]
            assert len(indexes) == 1 and indexes[0].unique
            assert tuple(indexes[0].columns.keys()) == columns
    assert events == ['evidence','evidence']
    print(json.dumps({'tables':len(fields),'foreign_keys':foreign_keys,'targets':targets,'candidate_indexes':len(CANDIDATES)}))
'''


def run_probe(stage, name, fault='none'):
    root = Path(__file__).resolve().parents[2]
    environment = dict(os.environ, DATABASE_URL='sqlite:///:memory:', BE02_M3B_PG='0',
                       BE02_M3B_APPLY='0', BE02_M2_PG='0', BE02_PG_LAB='0',
                       BE02_PG_SCHEMA='0', M3B_OPERATOR_ACK='0')
    result = subprocess.run([sys.executable, '-I', '-c', PROBE, str(root), stage, name, fault],
                            env=environment, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize('stage,name', STAGE_TESTS, ids=[name for _, name in STAGE_TESTS])
def test_independent_native_stage_setup_in_clean_process(stage, name):
    assert run_probe(stage, name) == {'tables':14,'foreign_keys':23,'targets':79,'candidate_indexes':5}


@pytest.mark.parametrize('fault', ['evidence', 'wrong-stage', 'ack'])
def test_stage_admission_still_precedes_registration(fault):
    assert run_probe('negative', STAGE_TESTS[0][1], fault) == {'fault':fault,'canonical':False}


def test_probe_inventory_covers_every_remaining_native_stage_function():
    from tests.knowledge_worker_pg_preflight import STAGE_TESTS as actual
    assert {stage for stage, _ in STAGE_TESTS} == {'negative','tamper','lifecycle'}
    for stage in ('negative','tamper','lifecycle'):
        assert {name for key, name in STAGE_TESTS if key == stage} == actual[stage]
