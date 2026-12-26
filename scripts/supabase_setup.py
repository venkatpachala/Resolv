"""Prepare the Supabase Postgres database Resolv runs on when deployed.

    uv run --env-file .env python scripts/supabase_setup.py

Reads SUPABASE_ADMIN_URL (the project's postgres login, from Supabase -> Connect).
Then, as that admin login:
  1. turns on pgvector,
  2. builds every table, the pilot migration and the tenant row-level security,
  3. takes the tables away from Supabase's web API roles (anon, authenticated),
  4. creates the login the app uses, d2c_app, which cannot bypass row-level security,
     with a new random password,
and writes that login's URL into .env as SUPABASE_DATABASE_URL. Safe to run again: the
tables are kept and d2c_app gets a fresh password. No password is ever printed.
Local development and tests keep using SQLite; this is only for the deployed database.
"""
from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

APP_ROLE = "d2c_app"
ENV_FILE = ROOT / ".env"

# Supabase grants new public tables to the roles behind its web API. Resolv never uses that
# API, and its login tables (owner_accounts, api_keys) sit outside tenant RLS by design.
LOCKDOWN_SQL = (
    "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated",
    "REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated",
    "REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon, authenticated",
    "ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated",
    "ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated",
    "ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM anon, authenticated",
)

GRANT_SQL = (
    f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}",
    f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}",
    f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}",
    f"ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {APP_ROLE}",
    f"ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {APP_ROLE}",
)


def require_supabase(url: str) -> None:
    from sqlalchemy.engine import make_url

    try:
        parsed = make_url(url)
    except Exception:
        raise SystemExit("SUPABASE_ADMIN_URL is missing or not a database URL")
    host = parsed.host or ""
    if not parsed.drivername.startswith("postgres") or not (
        host.endswith(".supabase.com") or host.endswith(".supabase.co")
    ):
        raise SystemExit("SUPABASE_ADMIN_URL must be a Supabase Postgres URL (host ending supabase.com/.co)")


def app_url_from_admin(admin_url: str, password: str) -> str:
    """Same host, port and database; the user becomes d2c_app (keeping the pooler's .ref suffix)."""
    from sqlalchemy.engine import make_url

    admin = make_url(admin_url)
    user = admin.username or ""
    suffix = user.split(".", 1)[1] if "." in user else ""
    app_user = APP_ROLE + ("." + suffix if suffix else "")
    port = f":{admin.port}" if admin.port else ""
    return f"postgresql://{app_user}:{password}@{admin.host}{port}/{admin.database}?sslmode=require"


def upsert_env(path: Path, key: str, value: str) -> None:
    data = path.read_bytes() if path.exists() else b""
    newline = b"\r\n" if b"\r\n" in data else b"\n"
    lines = data.splitlines()
    line = f"{key}={value}".encode()
    for i, existing in enumerate(lines):
        if existing.startswith(key.encode() + b"="):
            lines[i] = line
            break
    else:
        lines.append(line)
    path.write_bytes(newline.join(lines) + newline)


def main() -> int:
    admin_url = os.environ.get("SUPABASE_ADMIN_URL", "").strip()
    require_supabase(admin_url)
    os.environ["DATABASE_URL"] = admin_url  # db.session builds its engine from this at import

    from psycopg2.extensions import encrypt_password
    from sqlalchemy import create_engine, text

    from db.session import engine, init_db

    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions"))
    print("1/5 pgvector on")

    init_db()
    from resolv.models import create_tables, missing_schema

    create_tables()  # the new product's resolv_* tables and their tenant policy
    if missing_schema():
        raise SystemExit(f"new tables not in place: {missing_schema()}")
    print("2/5 tables (legacy and resolv_*), migration and tenant row-level security in place")

    with engine.begin() as conn:
        for statement in LOCKDOWN_SQL:
            conn.execute(text(statement))
    print("3/5 Supabase web API roles (anon, authenticated) have no access to Resolv's tables")

    password = secrets.token_urlsafe(32)
    with engine.begin() as conn:
        conn.execute(text(f"""DO $$ BEGIN
            CREATE ROLE {APP_ROLE} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
            EXCEPTION WHEN duplicate_object THEN NULL; END $$;"""))
        # Supabase's postgres login is not a superuser, so it may not name SUPERUSER here; a new
        # role never is one, and step 5 checks it.
        conn.execute(text(f"ALTER ROLE {APP_ROLE} LOGIN NOCREATEDB NOCREATEROLE NOBYPASSRLS"))
        # Hash on this machine, so the plain password never reaches the server or its logs.
        hashed = encrypt_password(password, APP_ROLE, conn.connection.dbapi_connection, "scram-sha-256")
        conn.exec_driver_sql(f"ALTER ROLE {APP_ROLE} PASSWORD %s", (hashed,))
        for statement in GRANT_SQL:
            conn.execute(text(statement))
    print(f"4/5 app login {APP_ROLE} ready (no superuser, cannot bypass row-level security)")

    app_url = app_url_from_admin(admin_url, password)
    app_engine = create_engine(app_url.replace("postgresql://", "postgresql+psycopg2://", 1),
                               pool_pre_ping=True)
    with app_engine.connect() as conn:
        superuser, bypass = conn.execute(text(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")).one()
        hidden = conn.execute(text("SELECT COUNT(*) FROM cases")).scalar()
        hidden += conn.execute(text("SELECT COUNT(*) FROM resolv_brand_profiles")).scalar()
        conn.execute(text("SELECT COUNT(*) FROM resolv_owner_sessions"))  # granted, no tenant lock
    app_engine.dispose()
    if superuser or bypass or hidden:
        raise SystemExit("app login check failed: it can bypass row-level security")
    upsert_env(ENV_FILE, "SUPABASE_DATABASE_URL", app_url)
    print("5/5 app login connects, sees no rows without a tenant; SUPABASE_DATABASE_URL written to .env")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
