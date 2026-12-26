"""Explicit numbered migration implementations shared by SQLite and PostgreSQL."""
from sqlalchemy import inspect, text


def migrate_provenance(conn):
    for table in ("customer_sessions", "sessions", "cases", "messages", "interactions", "workflow_runs", "delivery_outbox"):
        columns = {c["name"] for c in inspect(conn).get_columns(table)}
        if "provenance" not in columns:
            # Historical records are not guessed to be LIVE or TEST.
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN provenance VARCHAR(16) NOT NULL DEFAULT 'LEGACY'"))
        conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_provenance ON {table} (provenance)"))
