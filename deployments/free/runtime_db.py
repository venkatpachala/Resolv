"""Apply the existing Phase 3 privilege model to the private free-host app role.

This is a deployment step after the canonical schema migrations. It only
accepts the dedicated Compose database and migration identity.
"""
import os

from sqlalchemy import text
from sqlalchemy.engine import make_url

from db.session import build_database_engine

SECURITY_TABLES = {
    "security_sessions": "last_seen_at, revoked_at",
    "password_resets": "used_at",
    "auth_locks": "failures, window_start, locked_until, disabled",
    "security_audit": "",
    "tenant_pauses": "active, actor_id, reason, updated_at",
}


def install(connection):
    role = connection.execute(text("""
        SELECT rolsuper OR rolbypassrls OR rolcreatedb OR rolcreaterole OR rolreplication
        FROM pg_roles WHERE rolname = 'd2c_app'
    """)).scalar_one()
    if role:
        raise RuntimeError("Free-host database runtime role has elevated privileges")
    for table, writable in SECURITY_TABLES.items():
        protected = connection.execute(text("""
            SELECT relrowsecurity AND relforcerowsecurity FROM pg_class
            WHERE oid=to_regclass(:table)
        """), {"table": f"public.{table}"}).scalar_one()
        if not protected:
            raise RuntimeError(f"Expected forced row security on {table}")
        predicate = "tenant_id = current_setting('app.tenant_id', true)" if table == "tenant_pauses" else "true"
        policy = f"security_runtime_d2c_app_{table}"
        connection.exec_driver_sql(f"DROP POLICY IF EXISTS {policy} ON public.{table}")
        connection.exec_driver_sql(f"CREATE POLICY {policy} ON public.{table} TO d2c_app USING ({predicate}) WITH CHECK ({predicate})")
        connection.exec_driver_sql(f"REVOKE ALL ON public.{table} FROM d2c_app")
        connection.exec_driver_sql(f"GRANT SELECT, INSERT ON public.{table} TO d2c_app")
        if writable:
            connection.exec_driver_sql(f"GRANT UPDATE ({writable}) ON public.{table} TO d2c_app")
    connection.exec_driver_sql("REVOKE UPDATE, DELETE, TRUNCATE ON public.owner_accounts FROM d2c_app")
    connection.exec_driver_sql("GRANT UPDATE (password_hash) ON public.owner_accounts TO d2c_app")
    connection.exec_driver_sql("REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON public.schema_migrations FROM d2c_app")
    from db.migrations_v5 import install_identity_privileges
    install_identity_privileges(connection, "d2c_app")


def main():
    url = make_url(os.environ["DATABASE_URL"])
    if os.getenv("FREE_HOSTING") != "1" or (url.host, url.database, url.username) != ("db", "d2c", "d2c_migrator"):
        raise RuntimeError("Only the dedicated free-host Compose migration role can provision runtime policies")
    engine = build_database_engine()
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(20261224)")
            install(connection)
        print("Free-host restricted runtime policies verified")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
