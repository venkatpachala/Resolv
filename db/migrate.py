"""Ordered, serialized migration lifecycle. Application startup only verifies in production."""
from pathlib import Path
from sqlalchemy import inspect, text
from db.session import engine

MIGRATIONS = Path(__file__).resolve().parent / "migrations"
_BOOT = "001_pilot"
VERSIONS = (_BOOT, "002_conversation_provenance", "003_integrity_and_documents", "004_security_lifecycle", "005_owner_identity", "006_knowledge_infrastructure", "007_knowledge_processing_ownership", "008_knowledge_worker_security")
# 008 is a dedicated-cluster pilot, never an application startup prerequisite.
DEFAULT_REVISION = "007_knowledge_processing_ownership"
DEFAULT_VERSIONS = VERSIONS[:VERSIONS.index(DEFAULT_REVISION) + 1]


def _statements(sql):
    return ["\n".join(line for line in part.splitlines() if line.strip() and not line.strip().startswith("--"))
            for part in sql.split(';') if any(line.strip() and not line.strip().startswith('--') for line in part.splitlines())]


def _bootstrap(conn):
    from db.session import Base
    import db.models
    # Historical bootstrap must not emit PostgreSQL VECTOR columns before the
    # extension prerequisite in 006 has been checked by the migration role.
    Base.metadata.create_all(conn, tables=[table for table in Base.metadata.sorted_tables
                                         if not table.info.get("introduced_in")])
    for statement in _statements((MIGRATIONS / "001_pilot.sql").read_text()):
        conn.execute(text(statement))


def migration_steps():
    from db.migrations_v2 import migrate_provenance
    from db.migrations_v3 import migrate_integrity
    from db.migrations_v4 import migrate_security
    from db.migrations_v5 import migrate_owner_identity
    from db.migrations_v6 import migrate_knowledge_infrastructure
    from db.migrations_v7 import migrate_processing_ownership
    from db.migrations_v8 import migrate_worker_security
    return [(_BOOT, _bootstrap), (VERSIONS[1], migrate_provenance), (VERSIONS[2], migrate_integrity),
            (VERSIONS[3], migrate_security), (VERSIONS[4], migrate_owner_identity),
            (VERSIONS[5], migrate_knowledge_infrastructure), (VERSIONS[6], migrate_processing_ownership), (VERSIONS[7], migrate_worker_security)]


def _target_versions(through_revision=None):
    if through_revision is None:
        return DEFAULT_VERSIONS
    if through_revision not in VERSIONS:
        raise ValueError("Unsupported target revision")
    return VERSIONS[:VERSIONS.index(through_revision)+1]


def apply_migrations(target_engine=None, *, through_revision=None):
    target = target_engine or engine
    versions = _target_versions(through_revision)
    with target.connect() as conn:
        if conn.dialect.name == 'sqlite':
            conn.exec_driver_sql('BEGIN IMMEDIATE')
        else:
            conn.begin()
            conn.execute(text('SELECT pg_advisory_xact_lock(20261224)'))
        try:
            conn.execute(text('CREATE TABLE IF NOT EXISTS schema_migrations (version VARCHAR(64) PRIMARY KEY, applied_at TIMESTAMP)'))
            existing = set(conn.execute(text('SELECT version FROM schema_migrations')).scalars())
            unknown = existing - set(versions)
            if unknown:
                raise RuntimeError('Database has unsupported migration revisions')
            if existing and existing != set(versions[:len(existing)]):
                raise RuntimeError('Database migration ledger is not an ordered prefix')
            for version, migrate in migration_steps():
                if version in versions and version not in existing:
                    migrate(conn)
                    conn.execute(text('INSERT INTO schema_migrations (version, applied_at) VALUES (:version, CURRENT_TIMESTAMP)'), {'version': version})
            conn.commit()
        except BaseException:
            conn.rollback()
            raise


def verify_schema(target_engine=None, *, through_revision=None):
    from db.session import Base
    import db.models
    target = target_engine or engine
    expected_versions = _target_versions(through_revision)
    with target.connect() as conn:
        inspector = inspect(conn)
        if 'schema_migrations' not in inspector.get_table_names():
            raise RuntimeError('Database migrations required')
        versions = set(conn.execute(text('SELECT version FROM schema_migrations')).scalars())
        if versions != set(expected_versions):
            raise RuntimeError('Database schema revision is incomplete or incompatible')
        for table in Base.metadata.sorted_tables:
            if table.info.get("introduced_in") and table.info["introduced_in"] not in expected_versions:
                continue
            if table.name not in inspector.get_table_names():
                raise RuntimeError('Database table missing: ' + table.name)
            present = {c['name'] for c in inspector.get_columns(table.name)}
            if set(table.columns.keys()) - present:
                raise RuntimeError('Database columns missing: ' + table.name)
        if "008_knowledge_worker_security" in expected_versions and conn.dialect.name == "postgresql":
            from db.knowledge_worker_verification import verify_worker_security
            verify_worker_security(conn)
            return
        from db.migrations_v6 import verify_knowledge_infrastructure
        if "006_knowledge_infrastructure" in expected_versions:
            verify_knowledge_infrastructure(conn)
        if "007_knowledge_processing_ownership" in expected_versions:
            from db.migrations_v7 import verify_processing_ownership
            verify_processing_ownership(conn)


# Kept for old callers; now always uses the ordered lifecycle.
def apply_ordered_migrations():
    apply_migrations()


if __name__ == '__main__':
    import argparse
    import os
    from db.session import build_database_engine
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--through-revision', choices=VERSIONS, default=DEFAULT_REVISION,
                        help='Explicit target; 008 requires the separately provisioned pilot cluster')
    args = parser.parse_args()
    target = build_database_engine(os.getenv('MIGRATION_DATABASE_URL') or os.getenv('DATABASE_URL'))
    try:
        apply_migrations(target, through_revision=args.through_revision)
        verify_schema(target, through_revision=args.through_revision)
        print('Database migrations verified: ' + args.through_revision)
    finally:
        target.dispose()
