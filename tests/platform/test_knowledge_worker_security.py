"""M3-B static definitions, role sequencing, SQLite and administrative gate qualification."""
from datetime import datetime, timezone
import ast
import inspect as python_inspect
from types import SimpleNamespace
import pytest
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.dialects import postgresql
from db import migrate
from db import knowledge_worker_security as spec
from db import migrations_v8 as v8
from db.knowledge_worker_attestation import expected_hba, validate_attestation


def test_exact_metadata_allowlist_and_definitions_have_no_unbound_parameters():
    from db.session import Base
    import db.models
    assert len(spec.WORKER_COLUMNS) == 14
    forbidden={'pdf','chunks_json','embedding','float32_le','request_canonical','execution_policy_canonical',
               'text_content','chunk_plan_canonical','embedding_manifest_canonical','source_provenance'}
    for table, columns in spec.WORKER_COLUMNS.items():
        assert set(columns) <= set(Base.metadata.tables[table].columns.keys())
        assert not forbidden & set(columns)
        assert len(columns)==len(set(columns))
    for sql in (spec.ALLOWLIST_SQL,spec.REGISTRY_SQL,spec.GUARD_SQL,spec.SCOPE_SQL,spec.POLICY_SQL):
        assert not text(sql)._bindparams
        assert str(text(sql).compile(dialect=postgresql.dialect()))
    assert {'lo_create','lo_get','lo_from_bytea','lo_import','lo_export','lowrite'} <= set(spec.BLOCKED_CATALOG_ROUTINES)
    assert 'SERIALIZABLE' in spec.GUARD_SQL
    assert 'serializable' in spec.GUARD_SQL
    assert '[1-9][0-9]{0,2}' in spec.REGISTRY_SQL
    assert spec.pilot_logins(spec.DATABASES[0])[3].endswith('a4')
    assert 'DELETE FROM' not in spec.SCOPE_SQL and 'INSERT INTO' not in spec.SCOPE_SQL


def test_migration_ownership_sequence(monkeypatch):
    operations=[]
    monkeypatch.setattr(v8,'preflight',lambda conn: None)
    monkeypatch.setattr(v8,'_run',lambda conn,sql: operations.append(sql))
    v8.migrate_worker_security(SimpleNamespace(dialect=SimpleNamespace(name='postgresql')))
    role='migration'
    private_created=False
    for sql in operations:
        if sql.startswith('SET LOCAL ROLE '):role=sql.removeprefix('SET LOCAL ROLE ')
        elif sql=='RESET ROLE':role='migration'
        elif sql.startswith('CREATE SCHEMA'):
            assert role=='migration';private_created=True
        elif sql.startswith('REVOKE ALL ON SCHEMA') or sql.startswith('GRANT USAGE ON SCHEMA knowledge_security'):
            assert role==spec.OWNER and private_created
        elif sql in (spec.REGISTRY_SQL,spec.GUARD_SQL):assert role==spec.OWNER
        elif sql==spec.SCOPE_SQL:assert role==spec.HELPER_OWNER
        elif sql in (spec.ALLOWLIST_SQL,spec.POLICY_SQL):assert role=='migration'
    assert role=='migration'
    assert operations.index('GRANT REFERENCES (id) ON public.tenants TO '+spec.OWNER) < operations.index(spec.REGISTRY_SQL)
    assert operations.index('REVOKE REFERENCES (id) ON public.tenants FROM '+spec.OWNER) > operations.index(spec.REGISTRY_SQL)
    assert 'REVOKE CREATE ON SCHEMA knowledge_security FROM '+spec.HELPER_OWNER in operations


def test_policy_construction_has_only_temporary_schema_resolution_authority(monkeypatch):
    """Model role/ACL prerequisites, not PostgreSQL execution qualification."""
    role = 'migration'
    usage = False
    calls = []

    def execute(conn, sql):
        nonlocal role, usage
        calls.append((role, sql))
        if sql.startswith('SET LOCAL ROLE '):
            role = sql.removeprefix('SET LOCAL ROLE ')
        elif sql == 'RESET ROLE':
            role = 'migration'
        elif sql == 'GRANT USAGE ON SCHEMA knowledge_security TO SESSION_USER':
            assert role == spec.OWNER
            usage = True
        elif sql == 'REVOKE USAGE ON SCHEMA knowledge_security FROM SESSION_USER':
            assert role == spec.OWNER and usage
            usage = False
        elif sql == spec.POLICY_SQL:
            assert role == 'migration' and usage

    monkeypatch.setattr(v8, 'preflight', lambda conn: None)
    monkeypatch.setattr(v8, '_run', execute)
    v8.migrate_worker_security(SimpleNamespace(dialect=SimpleNamespace(name='postgresql')))
    assert role == 'migration' and not usage
    assert calls[-2:] == [(spec.OWNER, 'REVOKE USAGE ON SCHEMA knowledge_security FROM SESSION_USER'),
                         (spec.OWNER, 'RESET ROLE')]
    assert not any('GRANT EXECUTE' in sql and 'TO SESSION_USER' in sql for _, sql in calls)
    assert not any('GRANT CREATE' in sql and 'TO SESSION_USER' in sql for _, sql in calls)


def test_sqlite_008_is_no_security_capability(tmp_path):
    engine=create_engine('sqlite:///'+str(tmp_path/'new.db'))
    migrate.apply_migrations(engine,through_revision=spec.REVISION)
    migrate.verify_schema(engine,through_revision=spec.REVISION)
    with engine.connect() as conn:
        assert conn.execute(text('SELECT count(*) FROM schema_migrations')).scalar_one()==8
        assert 'worker_bindings' not in inspect(conn).get_table_names()
        with pytest.raises(RuntimeError,match='unsupported'):
            spec.require_postgresql(conn)
    engine.dispose()


def test_007_upgrade_to_008_noop_preserves_storage(tmp_path):
    from tests.platform.test_knowledge_processing_migration import seed_legacy,snapshot
    engine=create_engine('sqlite:///'+str(tmp_path/'upgrade.db'))
    migrate.apply_migrations(engine,through_revision='006_knowledge_infrastructure')
    with engine.begin() as conn:
        seed_legacy(conn,'tenant-a')
        seed_legacy(conn,'tenant-b')
    migrate.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
    with engine.connect() as conn:before=snapshot(conn)
    migrate.apply_migrations(engine,through_revision=spec.REVISION)
    migrate.apply_migrations(engine,through_revision=spec.REVISION)
    migrate.verify_schema(engine,through_revision=spec.REVISION)
    with engine.connect() as conn:assert snapshot(conn)==before
    engine.dispose()


def test_008_failure_rolls_back_ledger(tmp_path,monkeypatch):
    engine=create_engine('sqlite:///'+str(tmp_path/'rollback.db'))
    migrate.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
    normal=migrate.migration_steps
    def fail(conn):
        raise RuntimeError('injected 008 failure')
    monkeypatch.setattr(migrate,'migration_steps',lambda:[*normal()[:-1],(spec.REVISION,fail)])
    with pytest.raises(RuntimeError,match='injected'):migrate.apply_migrations(engine,through_revision=spec.REVISION)
    with engine.connect() as conn:assert conn.execute(text('SELECT count(*) FROM schema_migrations')).scalar_one()==7
    engine.dispose()


def report():
    rows=[dict(role=role,database=target,connect=target==home,create=False,temporary=False)
          for home in spec.DATABASES for role in spec.pilot_logins(home)
          for target in (*spec.DATABASES,'postgres','template0','template1')]
    names=[*spec.ROLES,*(role for db in spec.DATABASES for role in spec.pilot_logins(db))]
    roles=[dict(name=name,login=False,inherit=name not in spec.ROLES,superuser=False,bypassrls=False,
                createdb=False,createrole=False,replication=False,connection_limit=2 if name not in spec.ROLES else -1) for name in names]
    memberships=[(spec.READER, name, True, False, False) for name in names if name not in spec.ROLES]
    memberships.extend((owner,'venkat',False,True,False) for owner in (spec.OWNER,spec.HELPER_OWNER))
    return dict(version=1,roles=roles,memberships=memberships,recorded_at=datetime.now(timezone.utc).isoformat(),system_identifier='synthetic-id',
                collector_superuser=True,collector_database='postgres',port='55433',listen_addresses='127.0.0.1',
                hba=[list(r) for r in expected_hba()],hba_options=False,hba_errors=False,database_privileges=rows)


def test_administrative_evidence_gate():
    assert validate_attestation(report(),expected_system_identifier='synthetic-id')
    with pytest.raises(RuntimeError):validate_attestation(None,expected_system_identifier='synthetic-id')


@pytest.mark.parametrize('fault',['cluster','port','age','hba','options','connect','temporary','incomplete','duplicate','role','membership'])
def test_admin_evidence_faults_fail_closed(fault):
    r=report()
    if fault=='cluster':r['system_identifier']='other'
    if fault=='port':r['port']='55432'
    if fault=='age':r['recorded_at']='2000-01-01T00:00:00+00:00'
    if fault=='hba':r['hba'].insert(0,['host',['all'],['all'],'0.0.0.0','0.0.0.0','trust'])
    if fault=='options':r['hba_options']=True
    if fault=='connect':r['database_privileges'][1]['connect']=True
    if fault=='temporary':r['database_privileges'][0]['temporary']=True
    if fault=='incomplete':r['database_privileges'].pop()
    if fault=='duplicate':r['database_privileges'].append(r['database_privileges'][0])
    if fault=='role':r['roles'][0]['superuser']=True
    if fault=='membership':r['memberships'].append(('venkat','resolv_m3f_a1',True,True,True))
    with pytest.raises(RuntimeError):validate_attestation(r,expected_system_identifier='synthetic-id')


def test_latest_verifier_retains_historical_structural_branches():
    """Forward source parity: only policy block and function name differ."""
    from db.migrations_v6 import verify_knowledge_infrastructure
    from db.migrations_v7 import verify_processing_ownership
    from db.knowledge_worker_verification import verify_legacy_006,verify_legacy_007
    import re
    for old,new,begin,end in [
        (verify_knowledge_infrastructure,verify_legacy_006,'        flags = connection.execute(', '        unvalidated = connection.execute('),
        (verify_processing_ownership,verify_legacy_007,'            flags=conn.execute(', '            for role in _runtime_roles(conn):')]:
        source=python_inspect.getsource(old)
        first=source.index(begin);last=source.index(end,first)
        replacement='        verify_policies(connection, name)\n' if old is verify_knowledge_infrastructure else '            verify_policies(conn, name)\n'
        expected=source[:first]+replacement+source[last:]
        expected=expected.replace(old.__name__,new.__name__,1)
        assert ast.dump(ast.parse(expected),include_attributes=False)==ast.dump(ast.parse(python_inspect.getsource(new)),include_attributes=False)


@pytest.mark.parametrize('fault',[None,'missing','permissive','guc_only','original','with_check','force','roles'])
def test_policy_verifier_rejects_scope_and_composition_drift(fault):
    from db.knowledge_worker_verification import verify_policies
    from db.migrations_v6 import PREDICATE
    rows=[dict(policyname='d2c_tenant_knowledge_chunks',roles=['public'],cmd='ALL',qual=PREDICATE,with_check=PREDICATE,permissive='PERMISSIVE'),
          dict(policyname='knowledge_worker_bound_v1',roles=[spec.READER],cmd='ALL',
               qual="tenant_id=(SELECT s.tenant_id FROM knowledge_security.worker_scope_v1() AS s(tenant_id,login_oid,binding_generation)) AND tenant_id=NULLIF(current_setting('app.tenant_id',true),'')",
               with_check="tenant_id=(SELECT s.tenant_id FROM knowledge_security.worker_scope_v1() s) AND tenant_id=NULLIF(current_setting('app.tenant_id',true),'')",permissive='RESTRICTIVE')]
    if fault=='missing':rows.pop()
    if fault=='permissive':rows[1]['permissive']='PERMISSIVE'
    if fault=='guc_only':rows[1]['qual']=PREDICATE
    if fault=='original':rows[0]['qual']='true'
    if fault=='with_check':rows[1]['with_check']='true'
    if fault=='roles':rows[1]['roles']=['public']
    class Result:
        def one(self):return (True,fault!='force')
        def mappings(self):return self
        def all(self):return rows
    conn=SimpleNamespace(execute=lambda *args,**kwargs:Result())
    if fault is None:verify_policies(conn,'knowledge_chunks')
    else:
        with pytest.raises(RuntimeError):verify_policies(conn,'knowledge_chunks')


def test_sqlite_concurrent_latest_migrations(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    path=tmp_path/'concurrent-008.db'
    def apply(_):
        engine=create_engine('sqlite:///'+str(path),connect_args={'timeout':30})
        try:migrate.apply_migrations(engine,through_revision=spec.REVISION)
        finally:engine.dispose()
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(apply,range(2)))
    engine=create_engine('sqlite:///'+str(path))
    migrate.verify_schema(engine,through_revision=spec.REVISION)
    engine.dispose()
