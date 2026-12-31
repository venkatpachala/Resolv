"""Explicit local PostgreSQL gates; never select a URL from DATABASE_URL.

BE02_PG_LAB=1 runs transactional 005->006 tests in resolv_be02_lab.
BE02_PG_SCHEMA=1 additionally runs fresh installation and restricted-role tests
in owner-provisioned, initially empty resolv_be02_schema_test. See BE-02 ADR.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from uuid import uuid4

# Historical 006 contracts are pinned to 006; current ownership is tested separately.
import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import DBAPIError

import db.migrate as migration
from db.migrations_v6 import migrate_knowledge_infrastructure, verify_knowledge_infrastructure, require_pgvector
from db.knowledge_models import TABLES
from tests.platform.test_knowledge_infrastructure import (
    source, run, chunk, embedding, tenant, legacy_state, Job, Run, Chunk, Embedding, Content, Document, Version,
)


def local_engine(database):
    assert database in {'resolv_be02_lab', 'resolv_be02_schema_test'}
    engine = create_engine('postgresql+psycopg2://venkat@/' + database + '?host=/var/run/postgresql&port=55432')
    with engine.connect() as conn:
        assert conn.execute(text('SELECT current_user,current_database(),inet_server_port()')).one() == ('venkat', database, None)
        # Unix sockets report NULL inet_server_port; verify the actual cluster setting.
        assert conn.exec_driver_sql('SHOW port').scalar_one() == '55432'
        assert conn.execute(text('SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user')).one() == (False, False)
    return engine


@pytest.fixture(scope='module')
def lab():
    if os.getenv('BE02_PG_LAB') != '1':
        pytest.skip('explicit local PostgreSQL laboratory gate not requested')
    engine = local_engine('resolv_be02_lab')
    with engine.connect() as conn:
        outer = conn.begin()
        try:
            conn.execute(text('SELECT pg_advisory_xact_lock(20261224)'))
            assert list(conn.execute(text('SELECT version FROM schema_migrations ORDER BY version')).scalars()) == list(migration.VERSIONS[:5])
            assert not set(TABLES) & set(inspect(conn).get_table_names())
            sid = source(conn)
            before = legacy_state(conn, sid)
            # Emulate committed 005 data without persisting this synthetic row.
            # PostgreSQL cannot index a table with deferred trigger events.
            conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
            migrate_knowledge_infrastructure(conn)
            conn.exec_driver_sql('SET CONSTRAINTS ALL DEFERRED')
            assert legacy_state(conn, sid) == before
            verify_knowledge_infrastructure(conn)
            yield conn
        finally:
            outer.rollback()  # Includes all DDL, grants and synthetic legacy fixtures.
    with engine.connect() as conn:
        assert not set(TABLES) & set(inspect(conn).get_table_names())
        assert len(conn.execute(text('SELECT version FROM schema_migrations')).all()) == 5
    engine.dispose()


@pytest.fixture
def pg(lab):
    with lab.begin_nested() as savepoint:
        tenant(lab, 'tenant-a')
        yield lab
        savepoint.rollback()


def test_pg_generated_search_vectors_and_multiple_runs(pg):
    sid = source(pg)
    first, second = run(pg, sid), run(pg, sid)
    assert first != second
    cid = chunk(pg, sid, first)
    eid = embedding(pg, first, cid)
    stored = pg.execute(text('SELECT vector_dims(embedding),embedding::text FROM knowledge_embeddings WHERE id=:id'), {'id': eid}).one()
    assert stored == (3, '[0.1,0.2,0.3]')
    assert pg.execute(text("SELECT search_vector @@ plainto_tsquery('simple','refund') FROM knowledge_chunks WHERE id=:id"), {'id': cid}).scalar_one()
    assert pg.execute(select(Document.active_version_id).where(Document.id == sid)).scalar_one() == sid
    assert not any('hnsw' in row[0] or 'ivfflat' in row[0] for row in pg.execute(text("SELECT indexdef FROM pg_indexes WHERE tablename='knowledge_embeddings'")))


@pytest.mark.parametrize('vector,dimensions', [('[1,2]', 3), ('[0,0,0]', 3), ('[NaN,1,2]', 3), ('[Infinity,1,2]', 3), ('[1,2,3]', 2)])
def test_pg_native_vector_constraints(pg, vector, dimensions):
    sid = source(pg)
    rid = run(pg, sid)
    cid = chunk(pg, sid, rid)
    with pytest.raises(DBAPIError), pg.begin_nested():
        pg.execute(text('INSERT INTO knowledge_embeddings(id,tenant_id,index_run_id,chunk_id,model_config_fingerprint,dimensions,embedding) '
                        'VALUES (:id,\'tenant-a\',:run,:chunk,:fingerprint,:dimensions,CAST(:vector AS public.vector))'),
                   dict(id=uuid4().hex, run=rid, chunk=cid, fingerprint='a' * 64, dimensions=dimensions, vector=vector))


def test_pg_composite_integrity_and_uniqueness(pg):
    a, a2 = source(pg), source(pg)
    b = source(pg, 'tenant-b')
    rb = run(pg, b, 'tenant-b')
    cb = chunk(pg, b, rb, 'tenant-b')
    tenant(pg, 'tenant-a')
    ra = run(pg, a)
    ca = chunk(pg, a, ra)
    embedding(pg, ra, ca)
    for attempt in (lambda: run(pg, b), lambda: chunk(pg, a, rb), lambda: chunk(pg, a2, ra, ordinal=1),
                    lambda: embedding(pg, ra, cb), lambda: embedding(pg, ra, ca),
                    lambda: embedding(pg, ra, ca, model_config_fingerprint='b' * 64)):
        with pytest.raises(DBAPIError), pg.begin_nested():
            attempt()
    with pytest.raises(DBAPIError), pg.begin_nested():
        pg.execute(Run.__table__.delete().where(Run.id == ra))


def test_pg_force_rls_owner_fails_closed(pg):
    ids = {}
    for owner in ('tenant-a', 'tenant-b'):
        sid = source(pg, owner)
        rid = run(pg, sid, owner)
        cid = chunk(pg, sid, rid, owner)
        embedding(pg, rid, cid, owner)
        pg.execute(Job.__table__.insert().values(id=uuid4().hex, tenant_id=owner, source_version_id=sid,
                                               job_type='index', idempotency_key=uuid4().hex))
        ids[owner] = rid
    for owner in ('tenant-a', 'tenant-b', ''):
        tenant(pg, owner)
        for name in TABLES:
            visible = set(pg.execute(text('SELECT tenant_id FROM ' + name)).scalars())
            assert visible == ({owner} if owner else set())
    tenant(pg, '')
    with pytest.raises(DBAPIError), pg.begin_nested():
        run(pg, 'no-source')
    tenant(pg, 'tenant-a')
    with pytest.raises(DBAPIError), pg.begin_nested():
        run(pg, 'no-source', 'tenant-b')
    assert pg.execute(Run.__table__.update().where(Run.id == ids['tenant-b']).values(state='failed')).rowcount == 0
    assert pg.execute(Run.__table__.delete().where(Run.id == ids['tenant-b'])).rowcount == 0


def test_pg_legacy_immutability_remains(pg):
    sid = source(pg)
    for statement in (Version.__table__.update().where(Version.id == sid).values(content_digest='b' * 64),
                      Content.__table__.update().where(Content.id == sid).values(pdf=b'rewrite')):
        with pytest.raises(DBAPIError), pg.begin_nested():
            pg.execute(statement)


def test_pg_schema_verification_rejects_rls_and_constraint_drift(pg):
    for statement in ('ALTER TABLE knowledge_chunks NO FORCE ROW LEVEL SECURITY',
                      'ALTER TABLE knowledge_embeddings DROP CONSTRAINT fk_kem_chunk_scope',
                      'ALTER TABLE knowledge_index_runs DROP CONSTRAINT ck_kir_counts',
                      'GRANT TRUNCATE ON knowledge_chunks TO d2c_test_app'):
        with pg.begin_nested() as savepoint:
            pg.exec_driver_sql(statement)
            with pytest.raises(RuntimeError):
                verify_knowledge_infrastructure(pg)
            savepoint.rollback()


def test_missing_extension_prerequisite_is_explicit():
    class MissingExtension:
        dialect = type('Dialect', (), {'name': 'postgresql'})()
        def execute(self, *args, **kwargs):
            return type('Result', (), {'first': lambda self: None})()
    with pytest.raises(RuntimeError, match='operator-installed pgvector'):
        require_pgvector(MissingExtension())


def test_fresh_serialized_migration_rollback_replay_and_restricted_role(monkeypatch):
    if os.getenv('BE02_PG_SCHEMA') != '1':
        pytest.skip('requires owner-provisioned empty resolv_be02_schema_test and SET ROLE privilege')
    engine = local_engine('resolv_be02_schema_test')
    try:
        with engine.connect() as conn:
            assert not inspect(conn).get_table_names(), 'gate requires an initially empty disposable database; never drops existing tables'
            assert conn.execute(text("SELECT pg_has_role('venkat','d2c_test_app','SET')")).scalar_one()
        all_steps = migration.migration_steps
        normal = lambda: all_steps()[:6]
        def fail(conn):
            normal()[-1][1](conn)
            raise RuntimeError('injected after 006 DDL')
        with monkeypatch.context() as patch:
            patch.setattr(migration, 'migration_steps', lambda: [*normal()[:5], ('006_knowledge_infrastructure', fail)])
            with pytest.raises(RuntimeError, match='injected'):
                migration.apply_migrations(engine, through_revision='006_knowledge_infrastructure')
        with engine.connect() as conn:
            assert not inspect(conn).get_table_names()
        def apply(_):
            other = local_engine('resolv_be02_schema_test')
            try:
                migration.apply_migrations(other, through_revision='006_knowledge_infrastructure')
            finally:
                other.dispose()
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(apply, range(2)))
        migration.apply_migrations(engine, through_revision='006_knowledge_infrastructure')
        migration.verify_schema(engine, through_revision='006_knowledge_infrastructure')
        with engine.begin() as conn:
            assert list(conn.execute(text('SELECT version FROM schema_migrations ORDER BY version')).scalars()) == list(migration.VERSIONS[:6])
            sources = {}
            ids = {}
            for owner in ('tenant-a', 'tenant-b'):
                sid = source(conn, owner)
                sources[owner] = sid
                rid = run(conn, sid, owner)
                cid = chunk(conn, sid, rid, owner)
                embedding(conn, rid, cid, owner)
                conn.execute(Job.__table__.insert().values(id=uuid4().hex, tenant_id=owner, source_version_id=sid,
                    job_type='index', idempotency_key=uuid4().hex))
                ids[owner] = rid
                # Flush legacy deferred integrity checks under the source tenant,
                # before switching tenants or entering the restricted role.
                conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
                conn.exec_driver_sql('SET CONSTRAINTS ALL DEFERRED')
            # SET LOCAL ROLE tests actual restricted privileges and RLS, but is
            # deliberately not qualification of password authentication/pooling.
            conn.exec_driver_sql('SET LOCAL ROLE d2c_test_app')
            assert conn.execute(text('SELECT current_user,rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user')).one() == ('d2c_test_app', False, False)
            assert not conn.execute(text("SELECT has_schema_privilege(current_user,'public','CREATE')")).scalar_one()
            for owner in ('tenant-a', 'tenant-b', ''):
                tenant(conn, owner)
                for name in TABLES:
                    assert set(conn.execute(text('SELECT tenant_id FROM ' + name)).scalars()) == ({owner} if owner else set())
            tenant(conn, 'tenant-a')
            # Same-tenant CRUD is permitted; source and configuration integrity still applies.
            rid = run(conn, sources['tenant-a'])
            cid = chunk(conn, sources['tenant-a'], rid)
            eid = embedding(conn, rid, cid)
            jid = uuid4().hex
            conn.execute(Job.__table__.insert().values(id=jid, tenant_id='tenant-a', source_version_id=sources['tenant-a'],
                         job_type='index', idempotency_key=jid))
            for model, identity, changes in ((Job, jid, {'available_at': datetime(2030, 1, 1)}),
                                            (Run, rid, {'state': 'failed'}), (Chunk, cid, {'token_count': 8}),
                                            (Embedding, eid, {'embedding': [1., 2., 3.]})):
                assert conn.execute(model.__table__.update().where(model.id == identity).values(**changes)).rowcount == 1
            for attempt in (lambda: run(conn, sources['tenant-b']),
                            lambda: run(conn, sources['tenant-b'], 'tenant-b'),
                            lambda: conn.execute(Run.__table__.update().where(Run.id == rid).values(tenant_id='tenant-b'))):
                with pytest.raises(DBAPIError), conn.begin_nested():
                    attempt()
            assert conn.execute(Run.__table__.update().where(Run.id == ids['tenant-b']).values(state='failed')).rowcount == 0
            assert conn.execute(Run.__table__.delete().where(Run.id == ids['tenant-b'])).rowcount == 0
            tenant(conn, '')
            with pytest.raises(DBAPIError), conn.begin_nested():
                run(conn, sources['tenant-a'])
            tenant(conn, 'tenant-a')
            for model, identity in ((Embedding, eid), (Chunk, cid), (Run, rid), (Job, jid)):
                assert conn.execute(model.__table__.delete().where(model.id == identity)).rowcount == 1
    finally:
        engine.dispose()
