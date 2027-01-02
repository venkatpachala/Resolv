"""008 read-only pilot boundary. No cluster provisioning, binding backfill or execution."""
from sqlalchemy import text
from db.knowledge_worker_security import (
    DATABASES, ROLES, READER, OWNER, HELPER_OWNER, TABLES,
    REGISTRY_SQL, GUARD_SQL, SCOPE_SQL, POLICY_SQL, ALLOWLIST_SQL,
)


def _run(conn, sql):
    conn.execute(text(sql))


def preflight(conn):
    """Database-local prerequisites only; privileged HBA attestation is separate."""
    user, session, database, port, version = conn.execute(text(
        "SELECT current_user,session_user,current_database(),current_setting('port'),"
        "current_setting('server_version_num')::int")).one()
    if user != session or database not in DATABASES or port != '55433' or version < 180000:
        raise RuntimeError('008 requires an independently authenticated migration owner on the new pilot cluster')
    flags = conn.execute(text('SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user')).one()
    if any(flags):
        raise RuntimeError('008 does not permit superuser or BYPASSRLS migration execution')
    for role in ROLES:
        row = conn.execute(text('SELECT rolcanlogin,rolinherit,rolsuper,rolbypassrls,rolcreatedb,rolcreaterole,rolreplication '
                                'FROM pg_roles WHERE rolname=:role'), {'role': role}).one_or_none()
        if row is None or any(row):
            raise RuntimeError('008 private roles must be explicitly provisioned NOLOGIN least-privilege roles')
        parents = conn.execute(text('SELECT count(*) FROM pg_auth_members m JOIN pg_roles r '
                                    'ON r.oid=m.member WHERE r.rolname=:role'), {'role': role}).scalar_one()
        if parents:
            raise RuntimeError('008 group/private roles cannot inherit another role')
    for role in (OWNER, HELPER_OWNER):
        allowed = conn.execute(text("SELECT pg_has_role(current_user,:role,'SET'),"
                                    "pg_has_role(current_user,:role,'USAGE')"), {'role': role}).one()
        if allowed != (True, False):
            raise RuntimeError('008 requires INHERIT FALSE / SET TRUE private-owner membership')
    for table in TABLES:
        owner = conn.execute(text('SELECT pg_get_userbyid(relowner) FROM pg_class '
                                  'WHERE oid=to_regclass(:name)'), {'name': 'public.' + table}).scalar_one_or_none()
        if owner != user:
            raise RuntimeError('008 migration identity must own all 14 public relations')
    if conn.execute(text("SELECT to_regnamespace('knowledge_security') IS NOT NULL")).scalar_one():
        raise RuntimeError('008 private schema collision; never adopts existing objects')


def migrate_worker_security(conn):
    if conn.dialect.name == 'sqlite':
        return  # Ledger-only unsupported security capability; storage guards remain.
    if conn.dialect.name != 'postgresql':
        raise RuntimeError('008 supports PostgreSQL and the explicitly unsupported SQLite adapter only')
    preflight(conn)
    # Entry identity owns public objects and has SET, not inherited owner authority.
    _run(conn, f'CREATE SCHEMA knowledge_security AUTHORIZATION {OWNER}')
    _run(conn, f'SET LOCAL ROLE {OWNER}')
    _run(conn, 'REVOKE ALL ON SCHEMA knowledge_security FROM PUBLIC')
    _run(conn, f'GRANT USAGE ON SCHEMA knowledge_security TO {HELPER_OWNER},{READER}')
    _run(conn, 'RESET ROLE')
    _run(conn, f'GRANT USAGE ON SCHEMA public TO {READER},{OWNER},{HELPER_OWNER}')
    _run(conn, f'GRANT SELECT (id,killed_at,purge_requested_at) ON public.tenants TO {OWNER},{HELPER_OWNER}')
    _run(conn, f'GRANT REFERENCES (id) ON public.tenants TO {OWNER}')
    _run(conn, f'SET LOCAL ROLE {OWNER}')
    _run(conn, REGISTRY_SQL)
    _run(conn, GUARD_SQL)
    _run(conn, f'GRANT CREATE ON SCHEMA knowledge_security TO {HELPER_OWNER}')
    _run(conn, 'RESET ROLE')
    _run(conn, f'SET LOCAL ROLE {HELPER_OWNER}')
    _run(conn, SCOPE_SQL)
    _run(conn, 'RESET ROLE')
    _run(conn, f'SET LOCAL ROLE {OWNER}')
    _run(conn, f'REVOKE CREATE ON SCHEMA knowledge_security FROM {HELPER_OWNER}')
    # The public-table owner must resolve the helper while parsing policies.
    # SESSION_USER remains the independently authenticated migration identity
    # through SET ROLE; no name is accepted from application input. Parsing does
    # not execute the helper, so do not grant routine EXECUTE or registry access.
    _run(conn, 'GRANT USAGE ON SCHEMA knowledge_security TO SESSION_USER')
    _run(conn, 'RESET ROLE')
    _run(conn, f'REVOKE REFERENCES (id) ON public.tenants FROM {OWNER}')
    _run(conn, POLICY_SQL)
    _run(conn, ALLOWLIST_SQL)
    # GRANT/REVOKE are transactional. Failure above rolls the grant back with
    # all 008 DDL; success removes it before the outer migration can commit.
    _run(conn, f'SET LOCAL ROLE {OWNER}')
    _run(conn, 'REVOKE USAGE ON SCHEMA knowledge_security FROM SESSION_USER')
    _run(conn, 'RESET ROLE')
