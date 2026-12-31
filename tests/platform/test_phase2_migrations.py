"""Synthetic SQLite migration lifecycle. PostgreSQL is a separate executable gate."""
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import create_engine, MetaData, text, inspect
from db.session import Base
import db.models
from db.migrate import DEFAULT_VERSIONS as VERSIONS, apply_migrations, verify_schema


def fresh_engine(path):
    return create_engine('sqlite:///'+str(path), connect_args={'timeout':30})


def test_fresh_replay_and_schema_verification(tmp_path):
    engine=fresh_engine(tmp_path/'fresh.db')
    apply_migrations(engine)
    apply_migrations(engine)
    verify_schema(engine)
    with engine.connect() as conn:
        assert set(conn.execute(text('SELECT version FROM schema_migrations')).scalars())==set(VERSIONS)
        assert 'knowledge_documents' in inspect(conn).get_table_names()
    engine.dispose()


@pytest.mark.parametrize('version',['001_pilot','002_conversation_provenance'])
def test_upgrade_preserves_historical_unknown_origin(tmp_path,version):
    engine=fresh_engine(tmp_path/'old.db')
    old=MetaData()
    for table in Base.metadata.sorted_tables:
        # A historical 001/002 fixture must exclude later derived-artifact tables.
        if table.name not in {'knowledge_documents','knowledge_versions'} and not table.info.get('introduced_in'):
            table.to_metadata(old)
    if version=='001_pilot':
        for table in old.tables.values():
            if 'provenance' in table.c:
                table.indexes={i for i in table.indexes if 'provenance' not in i.columns}
                table._columns.remove(table.c.provenance)
    with engine.begin() as conn:
        old.create_all(conn)
        conn.execute(text('CREATE TABLE schema_migrations (version VARCHAR(64) PRIMARY KEY, applied_at TIMESTAMP)'))
        conn.execute(text("INSERT INTO schema_migrations(version) VALUES ('001_pilot')"))
        if version.startswith('002'):
            conn.execute(text("INSERT INTO schema_migrations(version) VALUES ('002_conversation_provenance')"))
        payload={'session_id':'old-session','tenant_id':'old-tenant','customer_id':'old-customer'}
        if 'provenance' in old.tables['sessions'].c:
            payload['provenance']='LEGACY'
        conn.execute(old.tables['sessions'].insert().values(**payload))
    apply_migrations(engine)
    verify_schema(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT provenance FROM sessions WHERE session_id='old-session'")).scalar_one()=='LEGACY'
    engine.dispose()


def test_failed_migration_rolls_back_and_can_recover(tmp_path,monkeypatch):
    import db.migrate as migration
    engine=fresh_engine(tmp_path/'failure.db')
    normal=migration.migration_steps
    def fail(conn):
        conn.execute(text('CREATE TABLE should_rollback (id INTEGER)'))
        raise RuntimeError('synthetic failure')
    monkeypatch.setattr(migration,'migration_steps',lambda:[*normal()[:2],(VERSIONS[2],fail)])
    with pytest.raises(RuntimeError,match='synthetic failure'):
        apply_migrations(engine)
    with engine.connect() as conn:
        assert 'should_rollback' not in inspect(conn).get_table_names()
    monkeypatch.setattr(migration,'migration_steps',normal)
    apply_migrations(engine)
    verify_schema(engine)
    engine.dispose()


def test_serialized_concurrent_migration(tmp_path):
    path=tmp_path/'concurrent.db'
    def run(_):
        engine=fresh_engine(path)
        try:
            apply_migrations(engine)
        finally:
            engine.dispose()
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(run,range(2)))
    engine=fresh_engine(path)
    verify_schema(engine)
    with engine.connect() as conn:
        assert list(conn.execute(text('SELECT version FROM schema_migrations ORDER BY version')).scalars())==list(VERSIONS)
    engine.dispose()


def test_incomplete_and_future_schemas_fail_closed(tmp_path):
    engine=fresh_engine(tmp_path/'incomplete.db')
    with pytest.raises(RuntimeError,match='migrations required'):
        verify_schema(engine)
    apply_migrations(engine)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM schema_migrations WHERE version=:version"),{'version':VERSIONS[-1]})
    with pytest.raises(RuntimeError,match='incomplete'):
        verify_schema(engine)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO schema_migrations(version) VALUES ('999_unknown')"))
    with pytest.raises(RuntimeError,match='unsupported'):
        apply_migrations(engine)
    engine.dispose()
