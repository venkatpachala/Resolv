"""Ordinary startup must not execute or require dedicated pilot security."""
import pytest
from sqlalchemy import create_engine, text
from db import migrate


def test_default_migration_and_verification_exclude_pilot(tmp_path, monkeypatch):
    from db import migrations_v8, knowledge_worker_verification

    def forbidden(*args, **kwargs):
        pytest.fail('ordinary migration/startup reached dedicated pilot security')

    monkeypatch.setattr(migrations_v8, 'migrate_worker_security', forbidden)
    monkeypatch.setattr(knowledge_worker_verification, 'verify_worker_security', forbidden)
    engine = create_engine('sqlite:///' + str(tmp_path / 'application.db'))
    try:
        migrate.apply_migrations(engine)
        migrate.apply_migrations(engine)
        migrate.verify_schema(engine)
        with engine.connect() as conn:
            assert conn.execute(text('SELECT version FROM schema_migrations ORDER BY version')).scalars().all() == list(migrate.DEFAULT_VERSIONS)
    finally:
        engine.dispose()


def test_pilot_requires_explicit_target_and_default_rejects_pilot_ledger(tmp_path):
    engine = create_engine('sqlite:///' + str(tmp_path / 'pilot.db'))
    try:
        migrate.apply_migrations(engine, through_revision=migrate.VERSIONS[-1])
        migrate.verify_schema(engine, through_revision=migrate.VERSIONS[-1])
        # Never silently adopt/ignore the pilot's altered security policies.
        with pytest.raises(RuntimeError, match='incomplete or incompatible'):
            migrate.verify_schema(engine)
        with pytest.raises(RuntimeError, match='unsupported migration revisions'):
            migrate.apply_migrations(engine)
    finally:
        engine.dispose()
