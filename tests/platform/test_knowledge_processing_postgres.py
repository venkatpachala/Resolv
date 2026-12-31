"""Explicit guarded M2 PostgreSQL gates. Never use DATABASE_URL or old lab DBs.

Owner must provision empty resolv_be02_m2_fresh and resolv_be02_m2_upgrade.
Run once with BE02_M2_PG=1. Later individual tests may reuse these databases;
fresh/upgrade tests deliberately refuse populated databases rather than drop data.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine,event,inspect,select,text
from sqlalchemy.engine import URL
from sqlalchemy.exc import DBAPIError

import db.migrate as migration
from db.knowledge_processing_models import TABLE_NAMES,CANDIDATES
from db.migrations_v7 import verify_processing_ownership
from tests.knowledge_processing_schema_fixtures import source,context,owned_job,attempt_graph,embedding_graph,R,S,A,B,E,Q,J,I,C,V
from tests.platform.test_knowledge_processing_migration import seed_legacy
from controlplane.knowledge_processing.persistence_codec import compare_readback

pytestmark=pytest.mark.skipif(os.getenv('BE02_M2_PG')!='1',reason='explicit owner-provisioned M2 PostgreSQL gate not requested')


def admin(database):
    assert database in ('resolv_be02_m2_fresh','resolv_be02_m2_upgrade')
    engine=create_engine('postgresql+psycopg2://venkat@/'+database+'?host=/var/run/postgresql&port=55432')
    with engine.connect() as conn:
        assert conn.execute(text('SELECT current_user,current_database()')).one()==('venkat',database)
        assert conn.exec_driver_sql('SHOW port').scalar_one()=='55432'
        assert conn.execute(text('SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user')).one()==(False,False)
        assert conn.execute(text("SELECT extversion FROM pg_extension WHERE extname='vector'")).scalar_one()=='0.8.1'
    return engine


def legacy_snapshot(conn,tenant):
    context(conn,tenant)
    names=('knowledge_documents','knowledge_versions','knowledge_snapshots','knowledge_contents',
           'knowledge_processing_jobs','knowledge_index_runs','knowledge_chunks','knowledge_embeddings')
    rows={name:conn.exec_driver_sql('SELECT row_to_json(t)::text FROM '+name+' t ORDER BY id').all() for name in names}
    rows['vector_binary']=conn.exec_driver_sql("SELECT id,encode(public.vector_send(embedding),'hex') FROM knowledge_embeddings ORDER BY id").all()
    return rows


def test_00_fresh_rollback_and_serialization(monkeypatch):
    engine=admin('resolv_be02_m2_fresh')
    try:
        with engine.connect() as conn:
            assert not inspect(conn).get_table_names(),'requires EMPTY disposable database; no automatic cleanup'
        all_steps=migration.migration_steps
        normal=lambda: all_steps()[:7]
        def fail(conn):
            normal()[-1][1](conn)
            verify_processing_ownership(conn)
            raise RuntimeError('M2 fresh injected rollback')
        with monkeypatch.context() as patch:
            patch.setattr(migration,'migration_steps',lambda:[*normal()[:-1],('007_knowledge_processing_ownership',fail)])
            with pytest.raises(RuntimeError,match='injected'):
                migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
        with engine.connect() as conn:
            assert not inspect(conn).get_table_names()
        def apply(_):
            other=admin('resolv_be02_m2_fresh')
            try:migration.apply_migrations(other,through_revision='007_knowledge_processing_ownership')
            finally:other.dispose()
        with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(apply,range(2)))
        migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
        migration.verify_schema(engine,through_revision='007_knowledge_processing_ownership')
        with engine.connect() as conn:
            assert conn.execute(text('SELECT count(*) FROM schema_migrations')).scalar_one()==7
    finally:engine.dispose()


def test_01_populated_006_upgrade_preserves_every_legacy_value(monkeypatch):
    engine=admin('resolv_be02_m2_upgrade')
    try:
        with engine.connect() as conn:
            existing = inspect(conn).get_table_names()
            if existing:
                # Resume only our exact populated-006 fixture after a failed
                # qualification; never remove or replace an existing database.
                assert conn.execute(text('SELECT version FROM schema_migrations ORDER BY version')).scalars().all() == list(migration.VERSIONS[:6])
                assert not set(TABLE_NAMES) & set(existing)
                for tenant in ('tenant-a', 'tenant-b'):
                    context(conn, tenant)
                    assert conn.execute(select(J.c.id)).scalars().all() == ['legacy-job-' + tenant]
        migration.apply_migrations(engine,through_revision='006_knowledge_infrastructure')
        # Reproduce the actual old schema, not newer ORM metadata indexes.
        with engine.begin() as conn:
            for name,_,_ in CANDIDATES:conn.exec_driver_sql('DROP INDEX IF EXISTS '+name)
            for tenant in ('tenant-a','tenant-b'):
                if not existing:
                    seed_legacy(conn,tenant)
                conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
                conn.exec_driver_sql('SET CONSTRAINTS ALL DEFERRED')
        with engine.connect() as conn:
            before={tenant:legacy_snapshot(conn,tenant) for tenant in ('tenant-a','tenant-b')}
        all_steps=migration.migration_steps
        normal=lambda: all_steps()[:7]
        def fail(conn):
            normal()[-1][1](conn)
            verify_processing_ownership(conn)
            raise RuntimeError('M2 upgrade injected rollback')
        with monkeypatch.context() as patch:
            patch.setattr(migration,'migration_steps',lambda:[*normal()[:-1],('007_knowledge_processing_ownership',fail)])
            with pytest.raises(RuntimeError,match='injected'):
                migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
        with engine.connect() as conn:
            assert not set(TABLE_NAMES)&set(inspect(conn).get_table_names())
            assert conn.execute(text('SELECT count(*) FROM schema_migrations')).scalar_one()==6
            assert {tenant:legacy_snapshot(conn,tenant) for tenant in before}==before
        migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
        migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
        migration.verify_schema(engine,through_revision='007_knowledge_processing_ownership')
        with engine.begin() as conn:
            assert {tenant:legacy_snapshot(conn,tenant) for tenant in before}==before
            for tenant in before:
                context(conn,tenant)
                assert all(conn.execute(text('SELECT count(*) FROM '+name)).scalar_one()==0 for name in TABLE_NAMES)
                for statement in (J.update().values(state='cancelled'),I.update().values(state='failed',ready_at=None),C.delete(),V.delete()):
                    with pytest.raises(DBAPIError),conn.begin_nested():conn.execute(statement)
            assert {tenant:legacy_snapshot(conn,tenant) for tenant in before}==before
    finally:engine.dispose()


def test_02_native_deferred_ownership_and_missing_graph():
    engine=admin('resolv_be02_m2_fresh')
    try:
        with engine.connect() as conn:
            outer=conn.begin()
            graph=embedding_graph(conn,attempt_graph(conn,owned_job(conn)))
            conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
            conn.exec_driver_sql('SET CONSTRAINTS ALL DEFERRED')
            duplicate=dict(conn.execute(select(B).where(B.c.index_run_id==graph['run'])).mappings().one())
            with pytest.raises(DBAPIError) as duplicate_error,conn.begin_nested():
                conn.execute(B.insert().values(**{**duplicate,'index_run_id':uuid4().hex}))
            assert duplicate_error.value.orig.pgcode=='23505'
            outer.rollback()
        # Ownership keys cannot be reassigned; construct a fresh wrong-source
        # graph to prove native deferred FK rejection rather than an UPDATE guard.
        with pytest.raises(DBAPIError) as association_error:
            with engine.begin() as conn:
                graph=owned_job(conn)
                other,_=source(conn)
                attempt_graph(conn,{**graph,'source':other})
        assert association_error.value.orig.pgcode=='23503'
        with pytest.raises(DBAPIError) as missing_error:
            with engine.begin() as conn:attempt_graph(conn,owned_job(conn),include_run=False)
        assert missing_error.value.orig.pgcode=='23503'
    finally:engine.dispose()


@pytest.mark.parametrize('vector',[(-0.,1.,2.,3.),
    (1.401298464324817e-45,3.4028234663852886e38,-1.401298464324817e-45,1.),
    (0.9999999403953552,1.0000001192092896,-0.,-16777216.)])
def test_03_actual_pgvector_readback_preserves_authoritative_binary(vector,record_property):
    engine=admin('resolv_be02_m2_fresh')
    try:
        with engine.connect() as conn:
            outer=conn.begin()
            graph=embedding_graph(conn,attempt_graph(conn,owned_job(conn)),vector)
            typed=conn.execute(select(V.c.embedding).where(V.c.id==graph['embedding'])).scalar_one()
            textual=conn.execute(text('SELECT embedding::text FROM knowledge_embeddings WHERE id=:id'),{'id':graph['embedding']}).scalar_one()
            for name,values in [('pgvector-python-typed',tuple(float(x) for x in typed)),('pgvector-text-json',tuple(json.loads(textual)))]:
                comparison=compare_readback(graph['binary'],values)
                assert comparison.status in ('exact','signed_zero_equivalent')
                record_property(name,comparison.status+':'+comparison.original_hash+':'+comparison.observed_hash)
            assert bytes(conn.execute(select(E.c.float32_le).where(E.c.embedding_id==graph['embedding'])).scalar_one())==graph['binary']
            assert conn.execute(select(E.c.readback_status).where(E.c.embedding_id==graph['embedding'])).scalar_one()=='pending'
            outer.rollback()
    finally:engine.dispose()


def seed_runtime_rows(engine):
    # Explicit synthetic records in the NEW disposable database only.
    from datetime import datetime
    for tenant in ('tenant-a','tenant-b'):
        with engine.begin() as conn:
            graph=embedding_graph(conn,attempt_graph(conn,owned_job(conn,tenant)))
            conn.execute(Q.insert().values(id=uuid4().hex,tenant_id=tenant,job_id=graph['job'],attempt_id=graph['attempt'],
                fence_generation=1,operation_kind='embedding.batch-v1',operation_key='batch-1',operation_fingerprint='a'*64,
                state='reserved',calls_ceiling=1,embedding_tokens_ceiling=22,vector_bytes_ceiling=16,reserved_at=datetime.utcnow()))


def check_runtime(engine,expected_login,*,set_role=False):
    with engine.connect() as conn:
        tx=conn.begin()
        try:
            if set_role:conn.exec_driver_sql('SET LOCAL ROLE d2c_test_app')
            flags=conn.execute(text('SELECT current_user,session_user,rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user')).one()
            assert flags[0]==('d2c_test_app' if set_role else expected_login)
            assert flags[1]==expected_login and flags[2:]==(False,False)
            assert not conn.execute(text("SELECT has_schema_privilege(current_user,'public','CREATE')")).scalar_one()
            for tenant in ('tenant-a','tenant-b',''):
                context(conn,tenant)
                for name in TABLE_NAMES:
                    values=set(conn.execute(text('SELECT tenant_id FROM '+name)).scalars())
                    assert values == (set() if tenant=='' else {tenant})
                if tenant:
                    assert conn.execute(select(R.c.job_id)).all()
            context(conn,'tenant-a')
            row=dict(conn.execute(select(R)).mappings().first())
            with pytest.raises(DBAPIError),conn.begin_nested():
                conn.execute(R.insert().values(**{**row,'job_id':uuid4().hex}))
            for name in TABLE_NAMES:
                for verb in ('INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER'):
                    assert not conn.execute(text('SELECT has_table_privilege(current_user,:name,:verb)'),{'name':name,'verb':verb}).scalar_one()
            with pytest.raises(DBAPIError),conn.begin_nested():
                conn.execute(J.insert().values(id=uuid4().hex,tenant_id='tenant-a',source_version_id=row['source_version_id'],
                    job_type='build_index',idempotency_key=uuid4().hex))
        finally:tx.rollback()


def test_04_independently_authenticated_readonly_runtime():
    owner=admin('resolv_be02_m2_fresh')
    app=create_engine(URL.create('postgresql+psycopg2', username='resolv_be02_m2_runtime',
        password=os.environ['BE02_M2_RUNTIME_PASSWORD'], host='127.0.0.1', port=55432,
        database='resolv_be02_m2_fresh'),connect_args={'connect_timeout':5})
    try:
        seed_runtime_rows(owner)
        check_runtime(app,'resolv_be02_m2_runtime')
        with app.connect() as conn:
            assert not conn.execute(text("SELECT pg_has_role(current_user,'venkat','SET')")).scalar_one()
    finally:app.dispose();owner.dispose()


def test_05_set_role_qualification_is_separate():
    owner=admin('resolv_be02_m2_fresh')
    try:
        seed_runtime_rows(owner)
        check_runtime(owner,'venkat',set_role=True)
    finally:owner.dispose()


def test_06_premature_ready_success_and_guard_drift():
    from datetime import datetime
    engine=admin('resolv_be02_m2_fresh')
    try:
        with engine.connect() as conn:
            outer=conn.begin()
            graph=embedding_graph(conn,attempt_graph(conn,owned_job(conn)))
            for statement in (I.update().where(I.c.id==graph['run']).values(state='ready',ready_at=datetime.utcnow(),expected_chunk_count=1,expected_embedded_chunk_count=1),
                A.update().where(A.c.id==graph['attempt']).values(state='succeeded',finished_at=datetime.utcnow()),
                S.update().where(S.c.job_id==graph['job']).values(calls_consumed=1),
                E.update().where(E.c.embedding_id==graph['embedding']).values(readback_status='exact')):
                with pytest.raises(DBAPIError),conn.begin_nested():conn.execute(statement)
            conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
            conn.exec_driver_sql('SET CONSTRAINTS ALL DEFERRED')
            with conn.begin_nested() as savepoint:
                conn.exec_driver_sql('ALTER TABLE knowledge_processing_attempts DISABLE TRIGGER m2_processing_attempts_insert')
                with pytest.raises(RuntimeError,match='guard'):verify_processing_ownership(conn)
                savepoint.rollback()
            outer.rollback()
    finally:engine.dispose()


def test_07_synthetic_storage_duplication_and_manifest_roundtrip(record_property):
    """Synthetic temporary storage only; no production capacity claim."""
    from controlplane.knowledge_processing import persistence_codec as codec
    from tests.knowledge_processing_fixtures import plan
    engine = admin('resolv_be02_m2_fresh')
    try:
        template = plan('x' * 64)
        many = template.model_copy(update={'chunks': tuple(
            template.chunks[0].model_copy(update={'ordinal': i}) for i in range(1000))})
        plan_text = codec.encode_dto(many, codec.PLAN_BYTES)
        binary = codec.float32_bytes(tuple([1., -0., 0., 2.] * 384))
        manifest = codec.RunManifestV1(space_fingerprint='a' * 64,
            configuration_fingerprint='b' * 64, dimensions=1536,
            items=tuple(codec.RunManifestItemV1(ordinal=i, chunk_id=f'chunk-{i}',
                input_sha256='c' * 64, stored_float32_sha256=codec.stored_float32_hash(binary))
                for i in range(1000)))
        manifest_text = codec.encode_dto(manifest, codec.MANIFEST_BYTES)
        with engine.begin() as conn:
            conn.exec_driver_sql('CREATE TEMP TABLE m2_size_probe (plan text, manifest text, float32_preimage bytea, embedding public.vector) ON COMMIT DROP')
            conn.execute(text('INSERT INTO m2_size_probe VALUES (:p,:m,:b,CAST(:v AS public.vector))'),
                {'p': plan_text, 'm': manifest_text, 'b': binary,
                 'v': json.dumps([1., -0., 0., 2.] * 384)})
            row = conn.execute(text('SELECT plan,manifest,float32_preimage,octet_length(plan),octet_length(manifest),'
                'octet_length(float32_preimage),pg_column_size(plan),pg_column_size(manifest),'
                'pg_column_size(float32_preimage),pg_column_size(embedding) FROM m2_size_probe')).one()
            assert codec.decode_plan(row[0]) == many
            assert codec.decode_dto(row[1], codec.RunManifestV1, codec.MANIFEST_BYTES) == manifest
            assert bytes(row[2]) == binary
            assert row[3:6] == (796388, 212012, 6144)
            record_property('synthetic_storage_bytes', json.dumps(dict(zip(
                ('plan_payload', 'manifest_payload', 'binary_payload', 'plan_column',
                 'manifest_column', 'binary_column', 'vector_column'), row[3:]))))
            assert row[-1] > 6144  # pgvector header adds to the 4*dimension payload.
    finally:
        engine.dispose()
