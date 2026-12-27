"""Pinned, explicitly authorized resolv-staging administrative lifecycle.

Never imports local destructive PostgreSQL evaluators. Secrets stay in ignored files.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import shlex
import time

HOST = 'aws-1-eu-west-1.pooler.supabase.com'
PROJECT = 'ivoguqhmqfpjaobhardk'
PRIVATE = Path('artifacts/backend-release/staging').resolve()
EVIDENCE = Path('docs/backend-release/evidence/phase2b')


def private_read(path):
    path = Path(path)
    if path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        raise RuntimeError('Secret file requires owner-only permissions')
    return path.read_text()


def write_private(path, value):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as handle:
        handle.write(value)


def configuration(identity):
    return json.loads(private_read(PRIVATE / (identity + '.json')))


def connect(identity, admin_password_file=None):
    import psycopg2
    if identity == 'postgres':
        password = private_read(admin_password_file).rstrip('\r\n')
    else:
        password = configuration(identity)['password']
    connection = psycopg2.connect(host=HOST, port=5432, dbname='postgres',
        user=identity + '.' + PROJECT, password=password,
        sslmode='verify-full', sslrootcert=str(PRIVATE / 'prod-ca-2021.crt'),
        connect_timeout=10, application_name='resolv-phase2b-' + identity)
    with connection.cursor() as cursor:
        cursor.execute('SELECT current_database(), current_user, version()')
        database, actor, version = cursor.fetchone()
        if database != 'postgres' or actor != identity or not version.startswith('PostgreSQL 17.12 '):
            connection.close()
            raise RuntimeError('Pinned staging database/role/version mismatch')
        cursor.execute("SELECT set_config('statement_timeout','20000',false)")
    connection.commit()
    return connection


def environment(identity):
    from sqlalchemy import URL
    from cryptography.fernet import Fernet
    record = configuration(identity)
    url = URL.create('postgresql+psycopg2', username=identity + '.' + PROJECT,
        password=record['password'], host=HOST, port=5432, database='postgres').render_as_string(hide_password=False)
    values = dict(APP_ENV='production', DB_CONNECTION_MODE='session', DB_SSLMODE='verify-full',
        DB_SSLROOTCERT=str(PRIVATE / 'prod-ca-2021.crt'), DB_POOL_SIZE='2', DB_MAX_OVERFLOW='0',
        DB_POOL_TIMEOUT_SECONDS='10', DB_CONNECT_TIMEOUT_SECONDS='10', DB_STATEMENT_TIMEOUT_MS='20000',
        TOOLS_MODE='mock', LIVE_REFUNDS_ENABLED='0', KNOWLEDGE_EMBEDDINGS='none',
        PINECONE_API_KEY='', LANGCHAIN_TRACING_V2='false', LLM_PROVIDER='ollama',
        SUPERVISOR_MODEL='qwen2.5:1.5b', PLANNER_MODEL='qwen2.5:1.5b', QA_MODEL='qwen2.5:1.5b',
        PUBLIC_APP_URL='https://resolv-staging.invalid', ALLOW_LEGACY_ACTOR_HEADERS='0')
    values['SHOPIFY_API_VERSION'] = '2026-07'  # Existing repository mock profile; no provider IO.
    if identity == 'resolv_app':
        values['DATABASE_URL'] = url
        shared = PRIVATE / 'application-secrets.json'
        if not shared.exists():
            write_private(shared, json.dumps({'OPS_SESSION_SECRET':secrets.token_urlsafe(48),
                'CREDENTIAL_ENCRYPTION_KEYS':Fernet.generate_key().decode()}))
        values.update(json.loads(private_read(shared)))
    else:
        values['MIGRATION_DATABASE_URL'] = url
    return values


def save_environment(identity):
    values = environment(identity)
    path = PRIVATE / (identity + '.env')
    if not path.exists():
        write_private(path, ''.join(key + '=' + shlex.quote(value) + '\n' for key,value in values.items()))
    elif 'SHOPIFY_API_VERSION=' not in private_read(path):
        with path.open('a') as handle:
            handle.write('SHOPIFY_API_VERSION=2026-07\n')
    return values


def bootstrap(password_file):
    from psycopg2 import sql
    connection = connect('postgres', password_file)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','S','f')")
            if cursor.fetchone()[0]:
                raise RuntimeError('Unexpected public objects: bootstrap refuses populated schema')
            cursor.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('resolv_app','resolv_migrator')")
            if cursor.fetchall():
                raise RuntimeError('Existing roles require explicit resume inspection')
            cursor.execute("SELECT set_config('resolv.approved_project_ref',%s,true)", (PROJECT,))
            cursor.execute(Path('deployments/supabase-staging-bootstrap.sql').read_text())
            for role in ('resolv_migrator', 'resolv_app'):
                record = {'role': role, 'project_ref': PROJECT, 'database': 'postgres', 'password': secrets.token_urlsafe(48)}
                write_private(PRIVATE / (role + '.json'), json.dumps(record))
                cursor.execute(sql.SQL('ALTER ROLE {} PASSWORD %s').format(sql.Identifier(role)), (record['password'],))
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()
    results = {}
    for role in ('resolv_migrator', 'resolv_app'):
        save_environment(role)
        with connect(role) as check:
            with check.cursor() as cursor:
                cursor.execute('SELECT rolname, rolsuper, rolbypassrls, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname=current_user')
                row = cursor.fetchone()
                assert row[0] == role and not any(row[1:])
                results[role] = list(row)
    return {'custom_role_login': results}


def migrate():
    values = save_environment('resolv_migrator')
    os.environ.update(values)
    # No ordinary query ever uses the administrator. Migration engine is explicit.
    os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
    from db.session import build_database_engine
    from db.migrate import apply_migrations, verify_schema, VERSIONS
    if VERSIONS[-1]!='003_integrity_and_documents' and os.getenv('APPROVED_STAGING_MIGRATION')!=VERSIONS[-1]:
        raise RuntimeError('New remote migration revision requires explicit owner-approved plan')
    from sqlalchemy import text, inspect
    engine = build_database_engine(values['MIGRATION_DATABASE_URL'])
    try:
        apply_migrations(engine)
        verify_schema(engine)
        apply_migrations(engine)
        with engine.begin() as connection:
            connection.execute(text(Path('deployments/supabase-staging-roles.sql').read_text()))
            connection.execute(text(Path('deployments/supabase-staging-function-privileges.sql').read_text()))
            connection.execute(text(Path('deployments/supabase-staging-sequences.sql').read_text()))
        with engine.connect() as connection:
            ledger = list(connection.execute(text('SELECT version FROM schema_migrations ORDER BY version')).scalars())
            assert ledger == list(VERSIONS)
            inventory = []
            inspector = inspect(connection)
            for name in inspector.get_table_names(schema='public'):
                inventory.append({'name':name, 'columns':inspector.get_columns(name,schema='public'),
                    'foreign_keys':inspector.get_foreign_keys(name,schema='public'),
                    'indexes':inspector.get_indexes(name,schema='public'),
                    'checks':inspector.get_check_constraints(name,schema='public'),
                    'unique':inspector.get_unique_constraints(name,schema='public')})
        return {'ledger':ledger,'replay':'PASS','inventory':inventory}
    finally:
        engine.dispose()


def global_policies():
    connection = connect('resolv_migrator')
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('resolv.approved_project_ref',%s,true)",(PROJECT,))
            cursor.execute(Path('deployments/supabase-staging-global-policies.sql').read_text())
        connection.commit()
        with connection.cursor() as cursor:
            cursor.execute("SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity,has_table_privilege('resolv_app',c.oid,'SELECT'),has_table_privilege('resolv_app',c.oid,'INSERT'),has_table_privilege('resolv_app',c.oid,'UPDATE'),has_table_privilege('resolv_app',c.oid,'DELETE') FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relname=ANY(%s) ORDER BY c.relname",(['api_keys','owner_accounts','tenants','execution_leases','rate_limit_buckets','worker_heartbeats','schema_migrations'],))
            rows = cursor.fetchall()
        assert len(rows)==7 and all(row[1] and row[2] for row in rows)
        return {'columns':['table','rls','force_rls','select','insert','update','delete'],'effective_permissions':rows}
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['bootstrap','migrate','global-policies'])
    parser.add_argument('--project-ref',required=True)
    parser.add_argument('--authorize-staging-writes',action='store_true')
    parser.add_argument('--admin-password-file')
    args=parser.parse_args()
    if args.project_ref != PROJECT or not args.authorize_staging_writes:
        parser.error('Explicit owner-authorized pinned staging write scope required')
    started=time.monotonic()
    EVIDENCE.mkdir(parents=True,exist_ok=True)
    try:
        if args.action=='bootstrap':
            report=bootstrap(args.admin_password_file)
        elif args.action=='migrate':
            report=migrate()
        else:
            report=global_policies()
        report.update(status='PASS',duration_seconds=round(time.monotonic()-started,3),project_ref=PROJECT)
    except Exception as exc:
        # Do not serialize SQLAlchemy exception strings: they may contain bound secrets.
        report={'status':'FAIL','exception_type':type(exc).__name__,
                'sqlstate':getattr(getattr(exc,'orig',exc),'pgcode',None),
                'duration_seconds':round(time.monotonic()-started,3)}
        if args.action == 'migrate':
            report['diagnostic'] = getattr(getattr(getattr(exc,'orig',exc),'diag',None),'message_primary',None)
            import traceback
            report['locations'] = [{'file':Path(frame.filename).name,'line':frame.lineno,'function':frame.name}
                for frame in traceback.extract_tb(exc.__traceback__)]
    (EVIDENCE/(args.action+'.json')).write_text(json.dumps(report,indent=2,default=str)+'\n')
    print(args.action,report['status'])
    raise SystemExit(report['status']!='PASS')


if __name__=='__main__':
    main()
