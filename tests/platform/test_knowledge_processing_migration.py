"""007 fresh/upgrade/legacy/failure/serialization qualification on SQLite."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from sqlalchemy import create_engine,event,inspect,select,text
from sqlalchemy.exc import DBAPIError

import db.migrate as migration
from db.knowledge_processing_models import TABLE_NAMES
from tests.knowledge_processing_schema_fixtures import source,owned_job,attempt_graph,embedding_graph,R,S,A,B,E,J,I,C,V

REV6='006_knowledge_infrastructure'


def engine_at(path, foreign_keys=True):
    engine=create_engine('sqlite:///'+str(path),connect_args={'timeout':30})
    if foreign_keys:
        @event.listens_for(engine,'connect')
        def fk(conn,_):conn.execute('PRAGMA foreign_keys=ON')
    return engine


def seed_legacy(conn,tenant='tenant-a'):
    sid,did=source(conn,tenant)
    job,run,chunk,embedding='legacy-job-'+tenant,'legacy-run-'+tenant,'legacy-chunk-'+tenant,'legacy-vector-'+tenant
    conn.execute(J.insert().values(id=job,tenant_id=tenant,source_version_id=sid,job_type='build_index',idempotency_key=job))
    conn.execute(I.insert().values(id=run,tenant_id=tenant,source_version_id=sid,parser_version='v1',chunker_version='v1',
        mode='hybrid',embedding_provider='fixture',embedding_model='fixture-4',embedding_dimensions=4,
        embedding_config_fingerprint='a'*64,configuration_fingerprint='b'*64,expected_chunk_count=1,
        expected_embedded_chunk_count=1,state='ready',ready_at=datetime(2025,1,1)))
    conn.execute(C.insert().values(id=chunk,tenant_id=tenant,source_version_id=sid,index_run_id=run,ordinal=0,
        text_content='Legacy exception retained',content_sha256='c'*64,token_count=4))
    conn.execute(V.insert().values(id=embedding,tenant_id=tenant,index_run_id=run,chunk_id=chunk,
        model_config_fingerprint='a'*64,dimensions=4,embedding=[-0.,1.,2.,3.]))
    return sid,did


def snapshot(conn):
    names=('knowledge_documents','knowledge_versions','knowledge_snapshots','knowledge_contents',
           'knowledge_processing_jobs','knowledge_index_runs','knowledge_chunks','knowledge_embeddings')
    return {name:conn.exec_driver_sql('SELECT * FROM '+name+' ORDER BY id').all() for name in names}


def test_fresh_replay_and_graph(tmp_path):
    engine=engine_at(tmp_path/'fresh.db')
    migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
    migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
    migration.verify_schema(engine,through_revision='007_knowledge_processing_ownership')
    with engine.begin() as conn:
        assert conn.execute(text('SELECT count(*) FROM schema_migrations')).scalar_one()==7
        embedding_graph(conn,attempt_graph(conn,owned_job(conn)))
    engine.dispose()


@pytest.mark.parametrize('fk_on',[False,True])
def test_populated_six_preserved_without_backfill(tmp_path,fk_on):
    engine=engine_at(tmp_path/'upgrade.db',fk_on)
    migration.apply_migrations(engine,through_revision=REV6)
    with engine.begin() as conn:
        seed_legacy(conn)
        seed_legacy(conn,'tenant-b')
        before=snapshot(conn)
    migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
    migration.verify_schema(engine,through_revision='007_knowledge_processing_ownership')
    migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
    with engine.begin() as conn:
        assert snapshot(conn)==before
        assert all(conn.execute(text('SELECT count(*) FROM '+name)).scalar_one()==0 for name in TABLE_NAMES)
        for statement in (J.update().values(state='cancelled'),I.update().values(state='failed',ready_at=None),
                          C.update().values(text_content='changed'),V.delete()):
            with pytest.raises(DBAPIError),conn.begin_nested():
                conn.execute(statement)
        assert snapshot(conn)==before
    engine.dispose()


def test_007_failure_rolls_back_all_ddl_and_records(tmp_path,monkeypatch):
    engine=engine_at(tmp_path/'rollback.db')
    migration.apply_migrations(engine,through_revision=REV6)
    with engine.begin() as conn:
        seed_legacy(conn)
        before=snapshot(conn)
    all_steps=migration.migration_steps
    normal=lambda: all_steps()[:7]
    def fail(conn):
        normal()[-1][1](conn)
        raise RuntimeError('injected after 007')
    with monkeypatch.context() as patch:
        patch.setattr(migration,'migration_steps',lambda:[*normal()[:-1],('007_knowledge_processing_ownership',fail)])
        with pytest.raises(RuntimeError,match='injected'):
            migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
    with engine.connect() as conn:
        assert snapshot(conn)==before
        assert not set(TABLE_NAMES)&set(inspect(conn).get_table_names())
        assert conn.execute(text('SELECT count(*) FROM schema_migrations')).scalar_one()==6
    migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
    migration.verify_schema(engine,through_revision='007_knowledge_processing_ownership')
    engine.dispose()


def test_incomplete_deferred_graph_rollback(tmp_path):
    engine=engine_at(tmp_path/'incomplete.db')
    migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
    with pytest.raises(DBAPIError):
        with engine.begin() as conn:
            attempt_graph(conn,owned_job(conn),include_run=False)
    with engine.connect() as conn:
        assert conn.execute(select(A)).all()==[]
        assert conn.execute(select(R)).all()==[]
    engine.dispose()


def test_concurrent_fresh_sqlite_007(tmp_path):
    path=tmp_path/'concurrent.db'
    def run(_):
        engine=engine_at(path)
        try:migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
        finally:engine.dispose()
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(run,range(2)))
    engine=engine_at(path)
    migration.verify_schema(engine,through_revision='007_knowledge_processing_ownership')
    engine.dispose()


def test_schema_verification_detects_guard_drift(tmp_path):
    engine=engine_at(tmp_path/'drift.db')
    migration.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
    with engine.begin() as conn:
        conn.exec_driver_sql('DROP TRIGGER m2_processing_attempts_insert')
    with pytest.raises(RuntimeError,match='guard'):
        migration.verify_schema(engine,through_revision='007_knowledge_processing_ownership')
    engine.dispose()
