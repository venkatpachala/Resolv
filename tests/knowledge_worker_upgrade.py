"""Qualification-only empty-006 admission. No live work occurs during import.

Administrative counts run separately as postgres in a pinned READ ONLY
transaction. The migration connection retains its identity and acquires table
locks before those counts; no privilege or historical schema changes are made.
"""
from contextlib import contextmanager
import ast
import inspect as python_inspect
import json
import os
from pathlib import Path
import re
import subprocess
from uuid import uuid4

from sqlalchemy import event, inspect, text
from db import migrate
from db.session import Base
from tests import knowledge_worker_pg_preflight as preflight

UPGRADE_DATABASE = 'resolv_be02_m3_upgrade'
CLUSTER_ID = '7725449361572733740'
REVISION = '006_knowledge_infrastructure'
MIGRATION_LOCK = 20261224


def require_upgrade_authorization(stage):
    if (os.getenv('BE02_M3B_PG') != '1' or os.getenv('M3B_OPERATOR_ACK') != '1'
            or os.getenv('M3B_STAGE') != stage or preflight.cluster_pin() != CLUSTER_ID):
        raise RuntimeError('Explicit pinned upgrade qualification authorization required')
    flag = {'upgrade-resume': 'M3B_UPGRADE_RESUME',
            'upgrade-fixture': 'M3B_UPGRADE_FIXTURE_REGRESSIONS'}[stage]
    if os.getenv(flag) != '1' or (stage == 'upgrade-resume' and os.getenv('BE02_M3B_APPLY') != '1'):
        raise RuntimeError('Explicit upgrade stage opt-in required')
    preflight.load_attestation()


def expected_tables():
    import db.models  # populate the existing reviewed metadata
    return {table.name: table for table in Base.metadata.sorted_tables
            if table.info.get('introduced_in') in (None, REVISION)}


@contextmanager
def borrowed_connection(conn):
    yield conn


class SingleSessionEngine:
    """Keep apply_migrations' own transactions on the session holding its lock."""
    def __init__(self, conn):
        self.conn = conn

    @contextmanager
    def connect(self):
        try:
            yield self.conn
        finally:
            self.conn.rollback()

    @contextmanager
    def begin(self):
        with self.conn.begin():
            yield self.conn


@contextmanager
def serialized_upgrade(engine, stage):
    require_upgrade_authorization(stage)
    with engine.connect() as conn:
        identity = conn.exec_driver_sql(
            "SELECT current_user,session_user,current_database(),current_setting('port'),"
            "rolsuper,rolbypassrls,current_setting('transaction_isolation') "
            "FROM pg_roles WHERE rolname=current_user").one()
        validate_identity(identity)
        # This session lock is compatible with this same session's historical
        # transaction lock. Other normal migration sessions remain blocked even
        # between fixture, 007, injected-008 rollback and successful-008 commits.
        conn.exec_driver_sql(f'SELECT pg_advisory_lock({MIGRATION_LOCK})')
        conn.commit()  # only the lock/identity transaction; no fixture work yet
        try:
            yield SingleSessionEngine(conn)
        finally:
            conn.rollback()
            released = conn.exec_driver_sql(f'SELECT pg_advisory_unlock({MIGRATION_LOCK})').scalar_one()
            conn.rollback()
            if released is not True:
                raise RuntimeError('Upgrade serialization lock was not held')


def validate_identity(identity):
    if tuple(identity) != ('venkat', 'venkat', UPGRADE_DATABASE, '55433', False, False, 'read committed'):
        raise RuntimeError('Unexpected upgrade migration identity/database/isolation')


def _document_function_body():
    from db import migrations_v3
    tree = ast.parse(python_inspect.getsource(migrations_v3))
    definition = next(node.value for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
        and 'CREATE OR REPLACE FUNCTION resolv_document_integrity()' in node.value)
    return definition.split('AS $$', 1)[1].rsplit('$$', 1)[0].strip()


def _native_column_type(column_type, dialect):
    compiled = column_type.compile(dialect=dialect)
    # PostgreSQL's unqualified SQL FLOAT is float8. Reflection returns its
    # canonical DOUBLE PRECISION spelling. No other type aliases are admitted.
    return 'DOUBLE PRECISION' if compiled == 'FLOAT' else compiled


def _fk_signature(columns, schema, table, targets, options):
    return (tuple(columns), schema or 'public', table, tuple(targets),
            options.get('onupdate') or 'NO ACTION', options.get('ondelete') or 'NO ACTION',
            options.get('match') or 'SIMPLE', bool(options.get('deferrable')),
            options.get('initially') or 'IMMEDIATE')


def verify_revision006_schema(conn):
    """Existing 006 verifier plus closed inventory and fixture-critical guards."""
    from types import SimpleNamespace
    migrate.verify_schema(SimpleNamespace(connect=lambda: borrowed_connection(conn)), through_revision=REVISION)
    inspector = inspect(conn)
    models = expected_tables()
    actual = set(inspector.get_table_names(schema='public'))
    if actual != set(models) | {'schema_migrations'}:
        raise RuntimeError('Unexpected revision-006 table inventory')
    if inspector.get_view_names(schema='public') or inspector.get_materialized_view_names(schema='public'):
        raise RuntimeError('Unexpected revision-006 views')
    for name, model in models.items():
        columns = inspector.get_columns(name, schema='public')
        expected = [(c.name, _native_column_type(c.type, conn.dialect), c.nullable) for c in model.columns]
        found = [(c['name'], _native_column_type(c['type'], conn.dialect), c['nullable']) for c in columns]
        if found != expected:
            raise RuntimeError('Revision-006 column drift: ' + name)
        if inspector.get_pk_constraint(name, schema='public')['constrained_columns'] != list(model.primary_key.columns.keys()):
            raise RuntimeError('Revision-006 primary key drift: ' + name)
        expected_fks = []
        for fk in model.foreign_key_constraints:
            elements = list(fk.elements)
            expected_fks.append(_fk_signature(fk.column_keys, elements[0].column.table.schema,
                elements[0].column.table.name, [e.column.name for e in elements],
                {key: getattr(fk, key) for key in ('onupdate','ondelete','match','deferrable','initially')}))
        actual_fks = [_fk_signature(fk['constrained_columns'], fk['referred_schema'], fk['referred_table'],
            fk['referred_columns'], fk.get('options', {})) for fk in inspector.get_foreign_keys(name, schema='public')]
        if sorted(actual_fks) != sorted(expected_fks):
            raise RuntimeError('Revision-006 foreign key drift: ' + name)
    row = conn.exec_driver_sql("SELECT p.prosrc,p.prosecdef,p.proconfig,pg_get_userbyid(p.proowner),l.lanname "
        "FROM pg_proc p JOIN pg_language l ON l.oid=p.prolang "
        "WHERE p.oid='public.resolv_document_integrity()'::regprocedure").one()
    if tuple(row) != (_document_function_body(), False, None, 'venkat', 'plpgsql'):
        # prosrc includes the original leading/trailing whitespace.
        if (row[0].strip(), *row[1:]) != (_document_function_body(), False, None, 'venkat', 'plpgsql'):
            raise RuntimeError('Historical document integrity function drift')
    triggers = conn.exec_driver_sql("SELECT c.relname,t.tgtype,t.tgenabled,t.tgdeferrable,t.tginitdeferred,"
        "t.tgqual IS NULL,t.tgnargs,t.tgfoid='public.resolv_document_integrity()'::regprocedure "
        "FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace "
        "WHERE n.nspname='public' AND t.tgname='document_integrity' ORDER BY c.relname").all()
    if [tuple(r) for r in triggers] != [(name, 21, 'O', True, True, True, 0, True)
                                       for name in ('knowledge_documents', 'knowledge_versions')]:
        raise RuntimeError('Historical document integrity trigger drift')
    # At 006 require only the historical policy on the four source relations.
    # Policy comparisons below use the already reviewed historical normalizer.
    from db.migrations_v6 import _normalized_policy
    for name in ('knowledge_documents','knowledge_versions','knowledge_snapshots','knowledge_contents'):
        flags = conn.execute(text("SELECT relrowsecurity,relforcerowsecurity,pg_get_userbyid(relowner) "
            "FROM pg_class WHERE oid=to_regclass(:name)"), {'name': 'public.' + name}).one()
        policies = conn.execute(text("SELECT policyname,permissive,roles,cmd,qual,with_check FROM pg_policies "
            "WHERE schemaname='public' AND tablename=:name"), {'name': name}).all()
        using = "current_setting('app.tenant_id', true) <> '' AND tenant_id = current_setting('app.tenant_id', true)"
        check = "tenant_id = current_setting('app.tenant_id', true)"
        if (tuple(flags) != (True, True, 'venkat') or len(policies) != 1
                or tuple(policies[0][:4]) != ('d2c_tenant_' + name, 'PERMISSIVE', ['public'], 'ALL')
                or _normalized_policy(policies[0][4]) != _normalized_policy(using)
                or _normalized_policy(policies[0][5]) != _normalized_policy(check)):
            raise RuntimeError('Revision-006 historical RLS drift: ' + name)


def administrative_snapshot(conn):
    """Counts bypass RLS only in the existing separate administrator process."""
    require_upgrade_authorization(os.environ['M3B_STAGE'])
    pid, nonce = conn.exec_driver_sql("SELECT pg_backend_pid(),current_setting('application_name')").one()
    if not isinstance(pid, int) or not preflight.re.fullmatch(r'm3q_[0-9a-f]{32}', nonce):
        raise RuntimeError('Missing independently certified upgrade backend')
    names = sorted(expected_tables())
    counts = ' UNION ALL '.join("SELECT '" + name + "' AS name,count(*) AS n FROM public.\"" + name + '\"' for name in names)
    sql = """BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout='20s'; SET LOCAL lock_timeout='2s';
DO $pin$ BEGIN
 IF current_user<>'postgres' OR session_user<>'postgres'
 OR current_database()<>'resolv_be02_m3_upgrade' OR current_setting('port')<>'55433'
 OR (SELECT system_identifier::text FROM pg_catalog.pg_control_system())<>'7725449361572733740'
 THEN RAISE EXCEPTION 'Pinned upgrade administrative identity mismatch'; END IF;
END $pin$;
SELECT jsonb_build_object(
 'database',current_database(),'port',current_setting('port'),
 'system_identifier',(SELECT system_identifier::text FROM pg_catalog.pg_control_system()),
 'read_only',current_setting('transaction_read_only'),
 'backend_proof',EXISTS(SELECT 1 FROM pg_stat_activity WHERE pid=PID_LITERAL
    AND usename='venkat' AND datname=current_database() AND application_name='NONCE_LITERAL'),
 'migration_lock',EXISTS(SELECT 1 FROM pg_locks WHERE pid=PID_LITERAL AND locktype='advisory'
    AND classid=0 AND objid=20261224 AND objsubid=1 AND mode='ExclusiveLock' AND granted),
 'locked_tables',(SELECT coalesce(jsonb_agg(c.relname ORDER BY c.relname),'[]'::jsonb)
    FROM pg_locks l JOIN pg_class c ON c.oid=l.relation JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE l.pid=PID_LITERAL AND l.granted AND l.mode='ShareRowExclusiveLock' AND n.nspname='public'),
 'ledger',(SELECT jsonb_agg(version ORDER BY version) FROM public.schema_migrations),
 'counts',(SELECT jsonb_object_agg(name,n) FROM (COUNTS_LITERAL) x),
 'schemas',(SELECT jsonb_agg(nspname ORDER BY nspname) FROM pg_namespace
    WHERE nspname NOT LIKE 'pg_%' AND nspname<>'information_schema'),
 'relations',(SELECT jsonb_agg(jsonb_build_array(n.nspname,c.relname,c.relkind) ORDER BY n.nspname,c.relname)
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname<>'information_schema' AND c.relkind IN ('r','p','v','m','f')),
 'security_objects',(SELECT coalesce(jsonb_agg(name ORDER BY name),'[]'::jsonb) FROM (
    SELECT n.nspname||'.'||p.proname AS name FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
      WHERE p.proname IN ('worker_scope_v1','guard_worker_binding_v1') OR n.nspname='knowledge_security'
    UNION ALL SELECT schemaname||'.'||tablename||'.'||policyname FROM pg_policies
      WHERE policyname='knowledge_worker_bound_v1' OR qual LIKE '%worker_scope_v1%') objects),
 'catalog',(SELECT jsonb_agg(item ORDER BY item::text) FROM (
    SELECT to_jsonb(a) AS item FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='public' AND c.relkind IN ('r','p')
    UNION ALL SELECT to_jsonb(k) FROM pg_constraint k JOIN pg_namespace n ON n.oid=k.connamespace WHERE n.nspname='public'
    UNION ALL SELECT to_jsonb(t) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'
    UNION ALL SELECT to_jsonb(p) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public') objects)
);
ROLLBACK;""".replace('PID_LITERAL', str(pid)).replace('NONCE_LITERAL', nonce).replace('COUNTS_LITERAL', counts)
    result = subprocess.run(['sudo','-n','-u','postgres','psql','-X','-qAt','-v','ON_ERROR_STOP=1',
        '-h','/var/run/postgresql','-p','55433','-U','postgres','-d',UPGRADE_DATABASE,'-c',sql],
        capture_output=True, text=True, timeout=45)
    if result.returncode:
        raise RuntimeError('Pinned read-only upgrade evidence failed; no identity fallback')
    report = json.loads(result.stdout)
    validate_resume_evidence(report)
    return report


def validate_resume_evidence(report):
    names = set(expected_tables())
    required = {'database','port','system_identifier','read_only','backend_proof','migration_lock',
                'ledger','schemas','security_objects','relations','counts','locked_tables','catalog'}
    if not isinstance(report, dict) or not required <= report.keys():
        raise RuntimeError('Incomplete administrative upgrade evidence')
    if (report['database'],report['port'],report['system_identifier'],report['read_only'],report['backend_proof']) != (
            UPGRADE_DATABASE, '55433', CLUSTER_ID, 'on', True):
        raise RuntimeError('Wrong pinned administrative upgrade evidence')
    if report['ledger'] != list(migrate.VERSIONS[:6]):
        raise RuntimeError('Resume requires exact migration ledger 001-006')
    if report['schemas'] != ['public'] or report['security_objects']:
        raise RuntimeError('Unexpected upgrade schemas/security objects')
    expected_relations = [['public', name, 'r'] for name in sorted(names | {'schema_migrations'})]
    if report['relations'] != expected_relations:
        raise RuntimeError('Unexpected upgrade relation inventory')
    if set(report['counts']) != names or any(type(n) is not int or n != 0 for n in report['counts'].values()):
        raise RuntimeError('Resume requires administrator-confirmed all-tenant emptiness')
    if report['migration_lock'] is not True or report['locked_tables'] != sorted(names | {'schema_migrations'}):
        raise RuntimeError('Upgrade emptiness evidence is not protected by table locks')


def admit_empty006(conn):
    names = sorted(set(expected_tables()) | {'schema_migrations'})
    conn.exec_driver_sql('LOCK TABLE ' + ','.join('public."' + name + '"' for name in names)
                         + ' IN SHARE ROW EXCLUSIVE MODE')
    verify_revision006_schema(conn)
    evidence = administrative_snapshot(conn)
    # Re-read on READ COMMITTED after the administrative snapshot. Existing-table
    # DML/DDL is locked; normal migrations use our already-held advisory lock.
    verify_revision006_schema(conn)
    return evidence


@contextmanager
def forbid_commit(conn):
    """Rollback regression envelope: reject SQLAlchemy and raw SQL commits."""
    attempts = []
    def reject(connection):
        attempts.append('commit')
        raise RuntimeError('Rollback-only fixture regression prohibits COMMIT')
    def reject_statement(connection, cursor, statement, parameters, context, executemany):
        if re.match(r'^\s*(COMMIT|END|PREPARE\s+TRANSACTION)\b', statement, re.IGNORECASE):
            reject(connection)
    event.listen(conn, 'commit', reject)
    event.listen(conn, 'before_cursor_execute', reject_statement)
    try:
        yield attempts
    finally:
        event.remove(conn, 'before_cursor_execute', reject_statement)
        event.remove(conn, 'commit', reject)


def save_evidence(label, **values):
    directory = Path(os.environ['M3B_UPGRADE_EVIDENCE_DIR']).expanduser().resolve()
    repo = Path(__file__).resolve().parents[1]
    if directory == repo or repo in directory.parents:
        raise RuntimeError('Private upgrade evidence must remain outside Git checkout')
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.stat().st_uid != os.getuid() or directory.stat().st_mode & 0o077:
        raise RuntimeError('Upgrade evidence directory must be owner-only')
    path = directory / (label + '-' + uuid4().hex + '.json')
    with open(path, 'x', opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
        json.dump(values, stream, indent=2, default=str)
    return path
