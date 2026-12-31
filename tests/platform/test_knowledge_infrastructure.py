"""006 database contracts. SQLite is an adapter, not pgvector/RLS qualification."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from uuid import uuid4

# Historical 006 contracts are pinned to 006; current ownership is tested separately.
import pytest
from sqlalchemy import create_engine, event, inspect, select, text
from sqlalchemy.exc import DBAPIError

import db.migrate as migration
from db.models import (
    KnowledgeSnapshotRow as Snapshot, KnowledgeContentRow as Content,
    KnowledgeDocumentRow as Document, KnowledgeVersionRow as Version,
    KnowledgeProcessingJobRow as Job, KnowledgeIndexRunRow as Run,
    KnowledgeChunkRow as Chunk, KnowledgeEmbeddingRow as Embedding,
)
from db.knowledge_models import TABLES

HASH = 'a' * 64


def tenant(conn, value):
    if conn.dialect.name == 'postgresql':
        conn.execute(text("SELECT set_config('app.tenant_id', :tenant, true)"), {'tenant': value})


def source(conn, owner='tenant-a'):
    """Immutable synthetic source through the existing canonical tables."""
    tenant(conn, owner)
    sid = uuid4().hex
    conn.execute(Snapshot.__table__.insert().values(id=sid, tenant_id=owner, filename='policy.txt', status='ingested'))
    conn.execute(Content.__table__.insert().values(id=sid, tenant_id=owner, pdf=b'original bytes',
                                                 chunks_json=[{'text': 'original exception'}], sha256=HASH))
    conn.execute(Document.__table__.insert().values(id=sid, tenant_id=owner, title='Policy', active_version_id=None))
    conn.execute(Version.__table__.insert().values(id=sid, tenant_id=owner, document_id=sid,
                                                 source_type='text', content_digest=HASH))
    conn.execute(Document.__table__.update().where(Document.id == sid).values(active_version_id=sid))
    return sid


def run(conn, sid, owner='tenant-a', **changes):
    values = dict(id=uuid4().hex, tenant_id=owner, source_version_id=sid, parser_version='parser-1',
                  chunker_version='chunker-1', mode='hybrid', embedding_provider='synthetic',
                  embedding_model='fixture-3', embedding_dimensions=3, embedding_config_fingerprint=HASH,
                  configuration_fingerprint=HASH, expected_chunk_count=1, expected_embedded_chunk_count=1)
    values.update(changes)
    conn.execute(Run.__table__.insert().values(**values))
    return values['id']


def chunk(conn, sid, rid, owner='tenant-a', **changes):
    values = dict(id=uuid4().hex, tenant_id=owner, source_version_id=sid, index_run_id=rid, ordinal=0,
                  text_content='Refund exception after 30 days', content_sha256=HASH, token_count=7)
    values.update(changes)
    conn.execute(Chunk.__table__.insert().values(**values))
    return values['id']


def embedding(conn, rid, cid, owner='tenant-a', **changes):
    values = dict(id=uuid4().hex, tenant_id=owner, index_run_id=rid, chunk_id=cid,
                  model_config_fingerprint=HASH, dimensions=3, embedding=[0.1, 0.2, 0.3])
    values.update(changes)
    conn.execute(Embedding.__table__.insert().values(**values))
    return values['id']


def legacy_state(conn, sid):
    return tuple(tuple(conn.execute(select(model.__table__).where(model.id == sid)).one())
                 for model in (Snapshot, Content, Document, Version))


def install_five(engine, monkeypatch):
    all_steps = migration.migration_steps
    normal = lambda: all_steps()[:6]
    with monkeypatch.context() as patch:
        patch.setattr(migration, 'migration_steps', lambda: normal()[:5])
        migration.apply_migrations(engine, through_revision='006_knowledge_infrastructure')
    # Metadata knows this additive candidate key; a real 005 database does not.
    with engine.begin() as conn:
        conn.exec_driver_sql('DROP INDEX IF EXISTS uq_knowledge_versions_tenant_id')


@pytest.fixture(params=[False, True], ids=['sqlite-fk-off', 'sqlite-fk-on'])
def schema(tmp_path, request):
    engine = create_engine('sqlite:///' + str(tmp_path / 'schema.db'))
    if request.param:
        @event.listens_for(engine, 'connect')
        def enable_fk(dbapi_conn, _):
            dbapi_conn.execute('PRAGMA foreign_keys=ON')
    migration.apply_migrations(engine, through_revision='006_knowledge_infrastructure')
    yield engine
    engine.dispose()


def test_fresh_replay_and_generated_storage(schema):
    migration.apply_migrations(schema, through_revision='006_knowledge_infrastructure')
    migration.verify_schema(schema, through_revision='006_knowledge_infrastructure')
    with schema.begin() as conn:
        assert list(conn.execute(text('SELECT version FROM schema_migrations ORDER BY version')).scalars()) == list(migration.VERSIONS[:6])
        sid = source(conn)
        rid = run(conn, sid)
        cid = chunk(conn, sid, rid)
        embedding(conn, rid, cid)
        assert conn.execute(select(Chunk.search_vector).where(Chunk.id == cid)).scalar_one() == 'Refund exception after 30 days'
        assert conn.execute(select(Chunk.page_start, Chunk.offset_basis).where(Chunk.id == cid)).one() == (None, 'unavailable')
        assert all(not index.get('postgresql_using') for index in inspect(conn).get_indexes('knowledge_embeddings'))


def test_upgrade_five_preserves_sources_and_pointer(tmp_path, monkeypatch):
    engine = create_engine('sqlite:///' + str(tmp_path / 'upgrade.db'))
    install_five(engine, monkeypatch)
    with engine.begin() as conn:
        assert not set(TABLES) & set(inspect(conn).get_table_names())
        sid = source(conn)
        before = legacy_state(conn, sid)
    migration.apply_migrations(engine, through_revision='006_knowledge_infrastructure')
    migration.verify_schema(engine, through_revision='006_knowledge_infrastructure')
    with engine.connect() as conn:
        assert legacy_state(conn, sid) == before
        assert all(conn.execute(text('SELECT count(*) FROM ' + name)).scalar_one() == 0 for name in TABLES)
    engine.dispose()


def test_failed_six_rolls_back_ddl_and_ledger(tmp_path, monkeypatch):
    engine = create_engine('sqlite:///' + str(tmp_path / 'rollback.db'))
    install_five(engine, monkeypatch)
    with engine.begin() as conn:
        sid = source(conn)
        before = legacy_state(conn, sid)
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
        assert not set(TABLES) & set(inspect(conn).get_table_names())
        assert len(conn.execute(text('SELECT version FROM schema_migrations')).all()) == 5
        assert legacy_state(conn, sid) == before
        assert 'uq_knowledge_versions_tenant_id' not in {x['name'] for x in inspect(conn).get_indexes('knowledge_versions')}
    migration.apply_migrations(engine, through_revision='006_knowledge_infrastructure')
    migration.verify_schema(engine, through_revision='006_knowledge_infrastructure')
    engine.dispose()


@pytest.mark.parametrize('bad', [dict(state='unknown'), dict(attempt_count=-1), dict(fence_generation=-1),
    dict(state='running'), dict(lease_owner='worker'), dict(state='failed'), dict(error_code='raw private exception')])
def test_job_checks(schema, bad):
    with schema.begin() as conn:
        sid = source(conn)
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(Job.__table__.insert().values(id=uuid4().hex, tenant_id='tenant-a', source_version_id=sid,
                                                       job_type='index', idempotency_key='request-1', **bad))


def test_idempotency_and_lease_metadata(schema):
    with schema.begin() as conn:
        sid = source(conn)
        values = dict(tenant_id='tenant-a', source_version_id=sid, job_type='index', idempotency_key='request-1')
        conn.execute(Job.__table__.insert().values(id=uuid4().hex, **values))
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(Job.__table__.insert().values(id=uuid4().hex, **values))
        conn.execute(Job.__table__.insert().values(id=uuid4().hex, **{**values, 'idempotency_key': 'request-2'},
            state='running', attempt_count=1, fence_generation=1, lease_owner='worker', lease_expires_at=datetime(2030, 1, 1)))


@pytest.mark.parametrize('bad', [dict(mode='other'), dict(expected_chunk_count=-1), dict(embedding_dimensions=0), dict(embedding_dimensions=2.5),
    dict(embedding_config_fingerprint='bad'), dict(configuration_fingerprint='bad'), dict(embedding_model=None),
    dict(mode='sparse'), dict(expected_embedded_chunk_count=0), dict(state='ready'), dict(state='other')])
def test_run_checks(schema, bad):
    with schema.begin() as conn:
        sid = source(conn)
        with pytest.raises(DBAPIError), conn.begin_nested():
            run(conn, sid, **bad)


def test_multiple_runs_and_sparse_configuration(schema):
    with schema.begin() as conn:
        sid = source(conn)
        first = run(conn, sid)
        second = run(conn, sid)
        assert first != second
        sparse = run(conn, sid, mode='sparse', embedding_provider=None, embedding_model=None, embedding_dimensions=None,
                     embedding_config_fingerprint=None, expected_embedded_chunk_count=0)
        cid = chunk(conn, sid, sparse)
        with pytest.raises(DBAPIError), conn.begin_nested():
            embedding(conn, sparse, cid)
        # Declared ready metadata does not prove cross-table completeness. The future
        # coordinator must validate actual counts before setting readiness/serving.
        run(conn, sid, state='ready', ready_at=datetime(2030, 1, 1))
        assert conn.execute(select(Document.active_version_id).where(Document.id == sid)).scalar_one() == sid


@pytest.mark.parametrize('bad', [dict(ordinal=-1), dict(token_count=-1), dict(text_content=' '),
    dict(content_sha256='bad'), dict(page_start=1), dict(page_start=2, page_end=1), dict(page_start=1.5, page_end=2),
    dict(offset_start=0, offset_end=2), dict(offset_basis='normalized_text_codepoints', offset_start=2, offset_end=1),
    dict(offset_basis='normalized_text_codepoints', offset_start=0.5, offset_end=2),
    dict(section_path={}), dict(source_provenance=[])])
def test_chunk_checks(schema, bad):
    with schema.begin() as conn:
        sid = source(conn)
        rid = run(conn, sid)
        with pytest.raises(DBAPIError), conn.begin_nested():
            chunk(conn, sid, rid, **bad)


def test_chunk_order_provenance_and_parent_restrictions(schema):
    with schema.begin() as conn:
        sid = source(conn)
        rid = run(conn, sid)
        cid = chunk(conn, sid, rid, page_start=1, page_end=2, offset_basis='normalized_text_codepoints',
                    offset_start=0, offset_end=30, section_path=['Refunds', 'Exceptions'], source_provenance={'source_type': 'text'})
        with pytest.raises(DBAPIError), conn.begin_nested():
            chunk(conn, sid, rid)
        for statement in (Run.__table__.delete().where(Run.id == rid),
                          Run.__table__.update().where(Run.id == rid).values(source_version_id='other'),
                          Version.__table__.delete().where(Version.id == sid)):
            with pytest.raises(DBAPIError), conn.begin_nested():
                conn.execute(statement)
        embedding(conn, rid, cid)
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(Chunk.__table__.delete().where(Chunk.id == cid))


def test_cross_tenant_and_mismatched_associations(schema):
    with schema.begin() as conn:
        a = source(conn)
        a2 = source(conn)
        b = source(conn, 'tenant-b')
        ra, rb = run(conn, a), run(conn, b, 'tenant-b')
        ca, cb = chunk(conn, a, ra), chunk(conn, b, rb, 'tenant-b')
        attempts = [lambda: run(conn, b), lambda: chunk(conn, a, rb), lambda: chunk(conn, a2, ra, ordinal=1),
                    lambda: embedding(conn, ra, cb), lambda: embedding(conn, rb, ca),
                    lambda: embedding(conn, ra, ca, model_config_fingerprint='b' * 64),
                    lambda: embedding(conn, ra, ca, dimensions=2, embedding=[1., 2.]),
                    lambda: conn.execute(Job.__table__.insert().values(id=uuid4().hex, tenant_id='tenant-a',
                        source_version_id=b, job_type='index', idempotency_key='foreign'))]
        for attempt in attempts:
            with pytest.raises(DBAPIError), conn.begin_nested():
                attempt()


@pytest.mark.parametrize('bad', [dict(embedding=[1., 2.]), dict(embedding=[]), dict(embedding=[0., 0., 0.]),
    dict(embedding=[True, 1, 2]), dict(embedding=['word', 1, 2]), dict(embedding=[float('inf'), 1, 2]),
    dict(embedding=[float('nan'), 1, 2]), dict(embedding=None), dict(dimensions=0)])
def test_sqlite_embedding_validation(schema, bad):
    with schema.begin() as conn:
        sid = source(conn)
        rid = run(conn, sid)
        cid = chunk(conn, sid, rid)
        with pytest.raises(DBAPIError), conn.begin_nested():
            embedding(conn, rid, cid, **bad)


def test_embedding_uniqueness_and_update_validation(schema):
    with schema.begin() as conn:
        sid = source(conn)
        rid = run(conn, sid)
        cid = chunk(conn, sid, rid)
        eid = embedding(conn, rid, cid)
        with pytest.raises(DBAPIError), conn.begin_nested():
            embedding(conn, rid, cid)
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(Embedding.__table__.update().where(Embedding.id == eid).values(embedding=[0, 0, 0]))


def test_verification_detects_guard_removal(schema):
    with schema.begin() as conn:
        conn.exec_driver_sql('DROP TRIGGER knowledge_vector_insert')
    with pytest.raises(RuntimeError, match='vector guard'):
        migration.verify_schema(schema, through_revision='006_knowledge_infrastructure')


def test_concurrent_fresh_migration(tmp_path):
    url = 'sqlite:///' + str(tmp_path / 'concurrent.db')
    def migrate(_):
        engine = create_engine(url, connect_args={'timeout': 30})
        try:
            migration.apply_migrations(engine, through_revision='006_knowledge_infrastructure')
        finally:
            engine.dispose()
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(migrate, range(2)))
    engine = create_engine(url)
    migration.verify_schema(engine, through_revision='006_knowledge_infrastructure')
    engine.dispose()
