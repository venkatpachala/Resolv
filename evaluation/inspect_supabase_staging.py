"""Read-only, project-pinned Supabase inspection. Never applies migrations or roles."""
import argparse
import json
import os
from pathlib import Path
import time

HOST = 'aws-1-eu-west-1.pooler.supabase.com'
PROJECT = 'ivoguqhmqfpjaobhardk'


def inspect_staging(password_file, ca_file):
    import psycopg2
    secret = Path(password_file)
    if secret.stat().st_uid != os.getuid() or secret.stat().st_mode & 0o077:
        raise ValueError('Password file must be owned by this user and owner-readable only')
    started = time.monotonic()
    # Fixed endpoint and administrator login deliberately cannot target other projects.
    connection = psycopg2.connect(host=HOST, port=5432, dbname='postgres',
        user='postgres.' + PROJECT, password=secret.read_text().rstrip('\r\n'),
        sslmode='verify-full', sslrootcert=str(Path(ca_file).resolve()),
        connect_timeout=10, options='-c statement_timeout=20000',
        application_name='resolv-staging-readonly-inspection')
    connection.set_session(readonly=True)
    report = {'project_ref': PROJECT, 'endpoint': HOST, 'database': 'postgres',
        'mode': 'session', 'tls': 'verify-full', 'persistent_changes': False}
    queries = {
        'identity': 'SELECT current_database(), current_user, session_user, version()',
        'transaction_read_only': 'SHOW transaction_read_only',
        'statement_timeout': 'SHOW statement_timeout',
        'max_connections': 'SHOW max_connections',
        'roles': "SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolcanlogin, rolbypassrls FROM pg_roles WHERE rolname=current_user OR rolname IN ('resolv_app','resolv_migrator')",
        'memberships': 'SELECT pg_get_userbyid(roleid), pg_get_userbyid(member) FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=current_user)',
        'schemas': 'SELECT nspname, pg_get_userbyid(nspowner) FROM pg_namespace ORDER BY nspname',
        'public_relations': "SELECT c.relname, c.relkind, pg_get_userbyid(c.relowner), c.relrowsecurity, c.relforcerowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' ORDER BY c.relname",
        'policies': "SELECT schemaname, tablename, policyname, roles, cmd FROM pg_policies WHERE schemaname='public'",
        'extensions': 'SELECT extname, extversion FROM pg_extension ORDER BY extname',
        'create_privileges': "SELECT has_database_privilege(current_user,current_database(),'CREATE'), has_schema_privilege(current_user,'public','CREATE')",
        'connection_count': 'SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()',
        'connection_limits': 'SELECT datconnlimit, rolconnlimit FROM pg_database CROSS JOIN pg_roles WHERE datname=current_database() AND rolname=current_user',
        'default_privileges': "SELECT pg_get_userbyid(defaclrole), COALESCE(n.nspname,'ALL_SCHEMAS'), defaclobjtype, defaclacl::text FROM pg_default_acl a LEFT JOIN pg_namespace n ON n.oid=a.defaclnamespace ORDER BY 1,2,3",
    }
    try:
        with connection.cursor() as cursor:
            for label, query in queries.items():
                cursor.execute(query)
                report[label] = cursor.fetchall()
        assert report['transaction_read_only'] == [('on',)]
        assert report['identity'][0][0] == 'postgres'
        connection.rollback()
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('app.tenant_id','resolv_readonly_probe',true)")
        connection.rollback()
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_setting('app.tenant_id',true)")
            report['transaction_local_reset'] = cursor.fetchone()[0] in (None, '')
        connection.rollback()
        report['duration_seconds'] = round(time.monotonic() - started, 3)
        report['client_tls_in_use'] = connection.info.ssl_in_use
        return report
    finally:
        connection.close()


def inspect_application_pool(password_file, ca_file):
    """Use the application's actual engine builder without application startup DDL."""
    from unittest.mock import patch
    from sqlalchemy import URL, text
    configuration = dict(DATABASE_URL='sqlite:///:memory:', APP_ENV='production',
        DB_CONNECTION_MODE='session', DB_SSLMODE='verify-full',
        DB_SSLROOTCERT=str(Path(ca_file).resolve()), DB_POOL_SIZE='1',
        DB_MAX_OVERFLOW='0', DB_POOL_TIMEOUT_SECONDS='10',
        DB_CONNECT_TIMEOUT_SECONDS='10', DB_STATEMENT_TIMEOUT_MS='20000')
    with patch.dict(os.environ, configuration):
        from db.session import build_database_engine
        url = URL.create('postgresql+psycopg2', username='postgres.' + PROJECT,
            password=Path(password_file).read_text().rstrip('\r\n'), host=HOST,
            port=5432, database='postgres')
        engine = build_database_engine(url.render_as_string(hide_password=False))
        report = {}
        try:
            with engine.connect() as connection:
                connection.execute(text('SET TRANSACTION READ ONLY'))
                report['timeout'] = connection.execute(text('SHOW statement_timeout')).scalar_one()
                report['backend_pid'] = connection.execute(text('SELECT pg_backend_pid()')).scalar_one()
                connection.execute(text("SELECT set_config('app.tenant_id','probe',true)"))
            with engine.connect() as connection:
                connection.execute(text('SET TRANSACTION READ ONLY'))
                report['reused_backend_pid'] = connection.execute(text('SELECT pg_backend_pid()')).scalar_one()
                report['tenant_reset'] = connection.execute(text("SELECT current_setting('app.tenant_id',true)")).scalar_one() in ('', None)
                report['timeout_after_reuse'] = connection.execute(text('SHOW statement_timeout')).scalar_one()
            assert report['timeout'] == report['timeout_after_reuse'] == '20s'
            assert report['tenant_reset']
            return report
        finally:
            engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--password-file', required=True)
    parser.add_argument('--ca-file', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    try:
        report = inspect_staging(args.password_file, args.ca_file)
        report['application_pool_readonly'] = inspect_application_pool(args.password_file, args.ca_file)
    except Exception as exc:
        # Never print driver error text: providers may echo connection parameters.
        print(json.dumps({'status': 'FAILED', 'exception_type': type(exc).__name__,
                          'sqlstate': getattr(exc, 'pgcode', None)}))
        raise SystemExit(1)
    Path(args.output).write_text(json.dumps(report, indent=2, default=str) + '\n')
    print('Read-only inspection completed; sanitized catalog report:', args.output)


if __name__ == '__main__':
    main()
