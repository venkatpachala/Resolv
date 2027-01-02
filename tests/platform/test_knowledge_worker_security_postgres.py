"""PREPARED, NOT EXECUTED M3-B gates. New owner-provisioned port 55433 only.

BE02_M3B_PG=1 enables read/negative tests. BE02_M3B_APPLY=1 additionally
acknowledges initial fresh/upgrade migration tests. Explicit M3B_STAGE, pinned
operator evidence and M3B_OPERATOR_ACK are required. No fallback DATABASE_URL,
existing lab access, database reset, role creation or password literals.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
from threading import Barrier

import pytest
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import URL
from sqlalchemy.exc import DBAPIError
from db import migrate
from db import knowledge_worker_security as spec
from db.knowledge_worker_verification import verify_worker_security, verify_worker_columns
from tests.knowledge_worker_hba_assertions import assert_explicit_hba_rejection
from tests.knowledge_worker_pg_preflight import (MIGRATION_OPTIONS, COORDINATION_OPTIONS,
    operator_sql, load_attestation, qualification_nonce, attach_qualification_identity, STAGE_TESTS, stage_for, termination_statement)

pytestmark=pytest.mark.skipif(os.getenv('BE02_M3B_PG')!='1',reason='M3-B PostgreSQL provisioning/execution not authorized')


@pytest.fixture(autouse=True)
def explicit_qualification_stage(request):
    selected=os.environ.get('M3B_STAGE')
    if selected not in STAGE_TESTS:
        pytest.fail('Explicit M3B_STAGE is required; never run all one-shot gates implicitly')
    if os.environ.get('M3B_OPERATOR_ACK')!='1':
        pytest.fail('Explicit operator acknowledgment is required before live connections')
    required=stage_for(request.node.originalname or request.node.name)
    if required not in ('common',selected):
        pytest.skip('Gate belongs to a different explicit qualification stage')
    load_attestation()
    # Each stage runs independently; no earlier binding/verifier test may be
    # relied on to register canonical parents, columns or candidate indexes.
    import db.models  # noqa: F401


def owner(database=spec.DATABASES[0]):
    assert database in spec.DATABASES
    nonce=qualification_nonce()
    engine=create_engine(URL.create('postgresql+psycopg2',username='venkat',database=database,
        query={'host':'/var/run/postgresql','port':'55433'}),pool_size=2,max_overflow=0,
        connect_args={'connect_timeout':5,'options':MIGRATION_OPTIONS,'application_name':nonce})
    attach_qualification_identity(engine,login='venkat',database=database,nonce=nonce)
    with engine.connect() as conn:
        assert conn.execute(text('SELECT current_user,session_user,current_database(),current_setting(\'port\')')).one()==('venkat','venkat',database,'55433')
        assert conn.execute(text('SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user')).one()==(False,False)
    return engine


def authenticate(login,database=spec.DATABASES[0],*,coordinated=False):
    assert login in spec.pilot_logins(database)
    # Operator supplies protected libpq PGPASSFILE or an environment secret.
    nonce=qualification_nonce()
    options={'connect_timeout':5,'application_name':nonce}
    if coordinated:options['options']=COORDINATION_OPTIONS
    engine=create_engine(URL.create('postgresql+psycopg2',username=login,
        password=os.environ.get('M3B_PASSWORD_'+login.upper()),host='127.0.0.1',port=55433,database=database),
        pool_size=1,max_overflow=0,hide_parameters=True,connect_args=options)
    attach_qualification_identity(engine,login=login,database=database,nonce=nonce)
    return engine


def role_state(login, *, enabled):
    assert any(login in spec.pilot_logins(db) for db in spec.DATABASES)
    operator_sql('ALTER ROLE '+login+(' LOGIN' if enabled else ' NOLOGIN'))
    if not enabled:
        expiry=(datetime.now(timezone.utc)+timedelta(hours=23)).isoformat()
        operator_sql('ALTER ROLE '+login+" VALID UNTIL '"+expiry+"'")


def issue(engine,login,tenant,generation,predecessor=None,*,isolation='SERIALIZABLE',barrier=None):
    with engine.connect().execution_options(isolation_level=isolation) as conn:
        with conn.begin():
            conn.exec_driver_sql('SET LOCAL ROLE '+spec.OWNER)
            if barrier:
                # Establish snapshots before both issuers proceed.
                conn.exec_driver_sql('SELECT count(*) FROM knowledge_security.worker_bindings')
                barrier.wait(timeout=10)
            conn.execute(text("INSERT INTO knowledge_security.worker_bindings "
                "(login_oid,login_name,tenant_id,binding_generation,predecessor_login_oid,issue_reason,change_ref,valid_until) "
                "SELECT r.oid,r.rolname,:tenant,:generation,p.oid,:reason,'m3-controlled-fixture',r.rolvaliduntil "
                "FROM pg_roles r LEFT JOIN pg_roles p ON p.rolname=:predecessor WHERE r.rolname=:login"),
                {'tenant':tenant,'generation':generation,'predecessor':predecessor,
                 'reason':'initial' if predecessor is None else 'rotation','login':login})


def revoke(engine,login,barrier=None):
    with engine.connect().execution_options(isolation_level='SERIALIZABLE') as conn:
        with conn.begin():
            conn.exec_driver_sql('SET LOCAL ROLE '+spec.OWNER)
            if barrier:barrier.wait(timeout=10)
            conn.execute(text("UPDATE knowledge_security.worker_bindings SET state='revoked',revoked_at=statement_timestamp(),"
                              "revoked_by=SESSION_USER,revoke_reason='rotation_complete' WHERE login_name=:login"), {'login':login})


def active_rows(engine):
    with engine.begin() as conn:
        conn.exec_driver_sql('SET LOCAL ROLE '+spec.OWNER)
        return conn.execute(text("SELECT login_name,binding_generation,state FROM knowledge_security.worker_bindings "
                                 "WHERE tenant_id='m3-tenant-a' ORDER BY binding_generation")).all()


def test_00_operator_attestation_required_before_any_migration():
    assert load_attestation()


def test_01_fresh_rollback_replay_serialized_migration(monkeypatch):
    if os.getenv('BE02_M3B_APPLY')!='1':pytest.skip('initial database migration execution requires separate explicit opt-in')
    engine=owner()
    try:
        with engine.connect() as conn:
            assert not inspect(conn).get_table_names(),'requires NEW empty database; never clears existing rows'
        normal=migrate.migration_steps
        def fail(conn):
            normal()[-1][1](conn)
            assert_migration_authority_removed(conn)
            verify_worker_security(conn)
            raise RuntimeError('injected after 008')
        with monkeypatch.context() as patch:
            patch.setattr(migrate,'migration_steps',lambda:[*normal()[:-1],(spec.REVISION,fail)])
            with pytest.raises(RuntimeError,match='injected'):migrate.apply_migrations(engine,through_revision=spec.REVISION)
        with engine.connect() as conn:
            assert not inspect(conn).get_table_names()
            assert conn.execute(text("SELECT to_regnamespace('knowledge_security')")).scalar_one() is None
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(migrate.apply_migrations,engine,through_revision=spec.REVISION) for _ in range(2)]
            for f in futures:f.result(timeout=240)
        migrate.apply_migrations(engine,through_revision=spec.REVISION)
        migrate.verify_schema(engine,through_revision=spec.REVISION)
        with engine.connect() as conn:assert_migration_authority_removed(conn)
    finally:engine.dispose()


def assert_migration_authority_removed(conn):
    # Exercise the real catalog query and every native policy family within
    # the existing authorized fresh/upgrade gates, including injected rollback.
    from db.knowledge_worker_verification import verify_registry_columns, verify_registry_foreign_keys, verify_policies
    verify_registry_columns(conn)
    verify_registry_foreign_keys(conn)
    for table in spec.WORKER_COLUMNS:
        verify_policies(conn, table)
    # OID catalog lookup needs no private-schema name-resolution privilege.
    assert conn.exec_driver_sql("SELECT current_user=session_user").scalar_one()
    assert conn.exec_driver_sql("SELECT has_schema_privilege(session_user,n.oid,'USAGE'),"
        "has_schema_privilege(session_user,n.oid,'CREATE') FROM pg_namespace n "
        "WHERE n.nspname='knowledge_security'").one() == (False, False)
    assert conn.exec_driver_sql("SELECT has_function_privilege(session_user,p.oid,'EXECUTE') "
        "FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace "
        "WHERE n.nspname='knowledge_security' AND p.proname='worker_scope_v1'").scalar_one() is False


def legacy_runtime_permissions(conn):
    rows=[]
    for table in spec.TABLES:
        for verb in ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER'):
            rows.append((table,verb,conn.execute(text("SELECT has_table_privilege('resolv_app',:table,:verb)"),
                {'table':'public.'+table,'verb':verb}).scalar_one()))
    return tuple(rows)


def qualify_populated_upgrade(engine, monkeypatch, *, resume=False):
    from tests.platform.test_knowledge_processing_migration import seed_legacy
    from tests.platform.test_knowledge_processing_postgres import legacy_snapshot
    if not resume:
        with engine.connect() as conn:assert not inspect(conn).get_table_names(),'NEW upgrade DB only'
        migrate.apply_migrations(engine,through_revision='006_knowledge_infrastructure')
    with engine.begin() as conn:
        if resume:
            from tests.knowledge_worker_upgrade import admit_empty006, save_evidence
            evidence=admit_empty006(conn)
            save_evidence('resume-empty-006-admission', evidence=evidence)
        for tenant in ('m3-tenant-a','m3-tenant-b'):
            seed_legacy(conn,tenant)
            conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
            conn.exec_driver_sql('SET CONSTRAINTS ALL DEFERRED')
    migrate.apply_migrations(engine,through_revision='007_knowledge_processing_ownership')
    with engine.connect() as conn:
        before={t:legacy_snapshot(conn,t) for t in ('m3-tenant-a','m3-tenant-b')}
        permissions_before=legacy_runtime_permissions(conn)
        if resume:
            save_evidence('resume-populated-007-baseline', snapshot=before, permissions=permissions_before)
    normal=migrate.migration_steps
    def fail(conn):
        normal()[-1][1](conn)
        raise RuntimeError('008 upgrade rollback')
    with monkeypatch.context() as patch:
        patch.setattr(migrate,'migration_steps',lambda:[*normal()[:-1],(spec.REVISION,fail)])
        with pytest.raises(RuntimeError):migrate.apply_migrations(engine,through_revision=spec.REVISION)
    with engine.connect() as conn:
        assert {t:legacy_snapshot(conn,t) for t in before}==before
        assert conn.execute(text('SELECT count(*) FROM schema_migrations')).scalar_one()==7
    migrate.apply_migrations(engine,through_revision=spec.REVISION)
    migrate.verify_schema(engine,through_revision=spec.REVISION)
    with engine.connect() as conn:
        assert_migration_authority_removed(conn)
        assert {t:legacy_snapshot(conn,t) for t in before}==before
        assert legacy_runtime_permissions(conn)==permissions_before


def test_02_populated_007_upgrade_preservation_and_rollback(monkeypatch):
    if os.getenv('BE02_M3B_APPLY')!='1':pytest.skip('initial upgrade execution not authorized')
    engine=owner(spec.DATABASES[1])
    try:
        qualify_populated_upgrade(engine,monkeypatch)
    finally:engine.dispose()


def test_03_resume_empty_006_populated_upgrade(monkeypatch):
    from tests.knowledge_worker_upgrade import require_upgrade_authorization, serialized_upgrade, save_evidence
    require_upgrade_authorization('upgrade-resume')
    # Refuse unsafe/missing evidence destination before opening a live engine.
    save_evidence('resume-start', baseline='127df48a28b40e63a133df7093576662fbe80f50')
    engine=owner(spec.DATABASES[1])
    try:
        with serialized_upgrade(engine,'upgrade-resume') as locked:
            qualify_populated_upgrade(locked,monkeypatch,resume=True)
        save_evidence('resume-pass', result='populated 007 to 008 qualified from empty committed 006')
    finally:engine.dispose()


@pytest.mark.parametrize('case', ['unflushed','flushed','wrong-tenant','missing-parent','invalid-active','concurrent-writer'])
def test_04_rollback_only_upgrade_fixture_integrity(case):
    """Prepared native checks; writes always rolled back, COMMIT prohibited."""
    from uuid import uuid4
    from db import models
    from tests.knowledge_processing_schema_fixtures import source, context
    from tests.platform.test_knowledge_processing_migration import seed_legacy
    from tests.knowledge_worker_upgrade import (require_upgrade_authorization, serialized_upgrade,
                                               admit_empty006, save_evidence, forbid_commit)
    require_upgrade_authorization('upgrade-fixture')
    save_evidence('fixture-start', case=case)
    engine=owner(spec.DATABASES[1])
    try:
        with serialized_upgrade(engine,'upgrade-fixture') as locked, forbid_commit(locked.conn) as attempts:
            conn=locked.conn
            tx=conn.begin()
            pre=None
            try:
                pre=admit_empty006(conn)
                save_evidence('fixture-pre', case=case, evidence=pre)
                def exercise():
                    if case in ('unflushed','flushed'):
                        for tenant in ('m3-tenant-a','m3-tenant-b'):
                            seed_legacy(conn,tenant)
                            if case=='flushed':
                                conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
                                conn.exec_driver_sql('SET CONSTRAINTS ALL DEFERRED')
                        # Execute the same pending queue as commit without ever
                        # attempting COMMIT, even if the negative assertion fails.
                        conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
                    elif case=='invalid-active':
                        sid,did=source(conn,'m3-tenant-a')
                        other,_=source(conn,'m3-tenant-a')
                        conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
                        conn.exec_driver_sql('SET CONSTRAINTS ALL DEFERRED')
                        conn.execute(models.KnowledgeDocumentRow.__table__.update().where(
                            models.KnowledgeDocumentRow.id==did).values(active_version_id=other))
                        conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
                    else:
                        _,document=source(conn,'m3-tenant-b')
                        conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
                        conn.exec_driver_sql('SET CONSTRAINTS ALL DEFERRED')
                        context(conn,'m3-tenant-a')
                        sid=uuid4().hex
                        conn.execute(models.KnowledgeSnapshotRow.__table__.insert().values(
                            id=sid,tenant_id='m3-tenant-a',filename='Negative fixture',status='ingested'))
                        conn.execute(models.KnowledgeVersionRow.__table__.insert().values(id=sid,
                            tenant_id='m3-tenant-a',document_id=document if case=='wrong-tenant' else uuid4().hex,
                            source_type='text',content_digest='a'*64))
                        conn.exec_driver_sql('SET CONSTRAINTS ALL IMMEDIATE')
                if case=='concurrent-writer':
                    with engine.connect() as peer:
                        peer_tx=peer.begin()
                        try:
                            with pytest.raises(DBAPIError) as blocked:
                                peer.exec_driver_sql('LOCK TABLE public.knowledge_documents IN ROW EXCLUSIVE MODE NOWAIT')
                            assert blocked.value.orig.pgcode=='55P03'
                        finally:
                            peer_tx.rollback()
                elif case=='flushed':
                    exercise()
                    for tenant in ('m3-tenant-a','m3-tenant-b'):
                        context(conn,tenant)
                        for table in ('knowledge_documents','knowledge_versions','knowledge_snapshots',
                                      'knowledge_contents','knowledge_processing_jobs','knowledge_index_runs',
                                      'knowledge_chunks','knowledge_embeddings'):
                            assert conn.exec_driver_sql('SELECT count(*) FROM public.'+table).scalar_one()==1
                else:
                    with pytest.raises(DBAPIError) as failure:
                        exercise()
                    assert failure.value.orig.pgcode==('23503' if case=='missing-parent' else 'P0001')
                    if case!='missing-parent':
                        assert ('invalid active document version' if case=='invalid-active' else
                                'invalid version parent') in str(failure.value.orig)
            finally:
                tx.rollback()
                if pre is not None:
                    post_tx=conn.begin()
                    try:
                        post=admit_empty006(conn)
                        assert post==pre, 'Rollback-only fixture changed logical catalog/row state'
                        save_evidence('fixture-rollback', case=case, before=pre, after=post,
                                      logical_state_equal=True, commit_attempts=attempts)
                    finally:
                        post_tx.rollback()
                assert attempts==[], 'Fixture regression attempted COMMIT'
    finally:engine.dispose()


def test_10_controlled_initial_bindings_and_owned_metadata():
    from tests.knowledge_processing_schema_fixtures import owned_job,attempt_graph,embedding_graph,context,Q
    from db.models import TenantAccountRow
    engine=owner()
    try:
        with engine.begin() as conn:
            # Refuses replay rather than deleting immutable binding tombstones.
            conn.exec_driver_sql('SET LOCAL ROLE '+spec.OWNER)
            assert conn.exec_driver_sql('SELECT count(*) FROM knowledge_security.worker_bindings').scalar_one()==0
        for suffix,tenant in [('a1','m3-tenant-a'),('b1','m3-tenant-b')]:
            with engine.begin() as conn:
                conn.execute(TenantAccountRow.__table__.insert().values(id=tenant))
                graph=embedding_graph(conn,attempt_graph(conn,owned_job(conn,tenant)))
                from uuid import uuid4
                conn.execute(Q.insert().values(id=uuid4().hex,tenant_id=tenant,job_id=graph['job'],
                    attempt_id=graph['attempt'],fence_generation=1,operation_kind='embedding.batch-v1',
                    operation_key='schema-fixture',operation_fingerprint='a'*64,state='reserved',
                    calls_ceiling=1,embedding_tokens_ceiling=22,vector_bytes_ceiling=16,
                    reserved_at=datetime.now(timezone.utc).replace(tzinfo=None)))
            login='resolv_m3f_'+suffix
            role_state(login,enabled=False)
            issue(engine,login,tenant,1)
            role_state(login,enabled=True)
        role_state('resolv_m3f_unbound',enabled=False)
        role_state('resolv_m3f_unbound',enabled=True)
    finally:engine.dispose()


@pytest.mark.parametrize('suffix,tenant',[('a1','m3-tenant-a'),('b1','m3-tenant-b')])
def test_20_independent_authenticated_forged_context_denial(suffix,tenant):
    engine=authenticate('resolv_m3f_'+suffix,coordinated=True)
    try:
        with engine.connect() as conn:
            assert conn.execute(text('SELECT current_user,session_user')).one()==('resolv_m3f_'+suffix,)*2
            for scope in ('',tenant,'m3-tenant-b' if suffix=='a1' else 'm3-tenant-a'):
                conn.execute(text("SELECT set_config('app.tenant_id',:scope,true)"), {'scope':scope})
                for table in spec.TABLES:
                    seen=set(conn.exec_driver_sql('SELECT tenant_id FROM public.'+table).scalars())
                    assert seen == ({tenant} if scope==tenant else set())
                conn.rollback()
            conn.execute(text("SELECT set_config('app.tenant_id',:scope,true)"), {'scope':tenant})
            for table,columns in spec.WORKER_COLUMNS.items():
                conn.exec_driver_sql('SELECT '+','.join(columns)+' FROM public.'+table+' LIMIT 1').all()
            from db.session import Base
            for table in spec.TABLES:
                for column in set(Base.metadata.tables[table].columns.keys())-set(spec.WORKER_COLUMNS[table]):
                    with pytest.raises(DBAPIError) as denied,conn.begin_nested():
                        conn.exec_driver_sql('SELECT '+column+' FROM public.'+table)
                    assert denied.value.orig.pgcode=='42501'
            for table,column in [('knowledge_contents','pdf'),('knowledge_contents','chunks_json'),
                ('knowledge_chunks','text_content'),('knowledge_embeddings','embedding'),
                ('knowledge_processing_requests','request_canonical'),('knowledge_embedding_artifacts','float32_le')]:
                with pytest.raises(DBAPIError),conn.begin_nested():conn.exec_driver_sql('SELECT '+column+' FROM public.'+table)
            for statement in ['SET ROLE venkat','SET ROLE '+spec.OWNER,'SET ROLE '+spec.HELPER_OWNER,
                              "SET SESSION AUTHORIZATION 'venkat'",'CREATE TABLE public.forbidden (id int)',
                              'CREATE TEMP TABLE forbidden (id int)','SELECT * FROM public.tenants',
                              'SELECT * FROM knowledge_security.worker_bindings']:
                with pytest.raises(DBAPIError),conn.begin_nested():conn.exec_driver_sql(statement)
            conn.rollback()
    finally:engine.dispose()


def test_21_unbound_login_has_no_scope():
    engine=authenticate('resolv_m3f_unbound')
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("SELECT set_config('app.tenant_id','m3-tenant-a',true)")
            assert conn.exec_driver_sql('SELECT * FROM knowledge_security.worker_scope_v1()').all()==[]
            assert conn.exec_driver_sql('SELECT id FROM public.knowledge_documents').all()==[]
    finally:engine.dispose()


@pytest.mark.parametrize('table',spec.TABLES)
def test_22_worker_dml_and_maintenance_denied(table):
    engine=authenticate('resolv_m3f_b1',coordinated=True)
    try:
        with engine.begin() as conn:
            for statement in ['DELETE FROM public.'+table,'TRUNCATE public.'+table,
                              'UPDATE public.'+table+' SET tenant_id=tenant_id',
                              "INSERT INTO public."+table+" (tenant_id) VALUES ('m3-tenant-a')",
                              'SELECT tenant_id FROM public.'+table+' FOR UPDATE',
                              'SELECT tenant_id FROM public.'+table+' FOR SHARE']:
                with pytest.raises(DBAPIError) as denied,conn.begin_nested():conn.exec_driver_sql(statement)
                assert denied.value.orig.pgcode=='42501'
            import io
            from psycopg2 import Error as DriverError
            with pytest.raises(DriverError) as denied,conn.begin_nested():
                with conn.connection.driver_connection.cursor() as cursor:
                    cursor.copy_expert('COPY public.'+table+' FROM STDIN',io.StringIO(''))
            assert denied.value.pgcode=='42501'
    finally:engine.dispose()


def test_23_database_local_verification_does_not_replace_admin_evidence():
    from db.knowledge_worker_attestation import require_pilot_evidence
    engine=owner()
    try:
        with engine.connect() as conn:
            verify_worker_security(conn)
            with pytest.raises(RuntimeError,match='attestation'):
                require_pilot_evidence(conn,None,expected_system_identifier='not-evidence')
            for role in spec.pilot_logins(spec.DATABASES[0]):verify_worker_columns(conn,role)
    finally:engine.dispose()


def test_30_registry_tombstones_immutability_and_purge_fk():
    engine=owner()
    try:
        with engine.connect().execution_options(isolation_level='SERIALIZABLE') as conn:
            tx=conn.begin();conn.exec_driver_sql('SET LOCAL ROLE '+spec.OWNER)
            for statement in ["UPDATE knowledge_security.worker_bindings SET tenant_id='m3-tenant-b'",
                              'DELETE FROM knowledge_security.worker_bindings','TRUNCATE knowledge_security.worker_bindings']:
                with pytest.raises(DBAPIError),conn.begin_nested():conn.exec_driver_sql(statement)
            tx.rollback()
        with engine.begin() as conn:
            with pytest.raises(DBAPIError) as blocked,conn.begin_nested():
                conn.exec_driver_sql("DELETE FROM public.tenants WHERE id='m3-tenant-a'")
            assert blocked.value.orig.pgcode=='23503'
    finally:engine.dispose()


def test_40_concurrent_generation_two_and_third_active_denial():
    engine=owner();role_state('resolv_m3f_a2',enabled=False);role_state('resolv_m3f_a3',enabled=False)
    try:
        barrier=Barrier(2)
        def attempt():
            try:
                issue(engine,'resolv_m3f_a2','m3-tenant-a',2,'resolv_m3f_a1',barrier=barrier)
                return 'committed'
            except DBAPIError as exc:
                assert exc.orig.pgcode in ('40001','23505','42501')
                return 'rejected'
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:attempt(),range(2)))
        assert sorted(results)==['committed','rejected']
        with pytest.raises(DBAPIError):issue(engine,'resolv_m3f_a3','m3-tenant-a',3,'resolv_m3f_a2')
        assert sum(r[2]=='active' for r in active_rows(engine))==2
        role_state('resolv_m3f_a2',enabled=True)
        client=authenticate('resolv_m3f_a2')
        try:
            with client.connect() as conn:
                assert conn.exec_driver_sql('SELECT binding_generation FROM knowledge_security.worker_scope_v1()').scalar_one()==2
        finally:client.dispose()
    finally:engine.dispose()


def test_41_rejected_stale_isolation_generation_reuse_and_revocation_race():
    engine=owner()
    try:
        with pytest.raises(DBAPIError) as stale:
            issue(engine,'resolv_m3f_a3','m3-tenant-a',3,'resolv_m3f_a2',isolation='REPEATABLE READ')
        assert stale.value.orig.pgcode=='25001'
        with pytest.raises(DBAPIError):issue(engine,'resolv_m3f_a3','m3-tenant-a',2,'resolv_m3f_a1')
        barrier=Barrier(2)
        def rotation():
            try:issue(engine,'resolv_m3f_a3','m3-tenant-a',3,'resolv_m3f_a2',barrier=barrier);return True
            except DBAPIError as exc:
                assert exc.orig.pgcode in ('40001','42501','23505');return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            revocation=pool.submit(revoke,engine,'resolv_m3f_a1',barrier)
            new=pool.submit(rotation)
            revocation.result(timeout=30);committed=new.result(timeout=30)
        if not committed:issue(engine,'resolv_m3f_a3','m3-tenant-a',3,'resolv_m3f_a2')
        assert len(active_rows(engine))==3
        assert sum(r[2]=='active' for r in active_rows(engine))==2
        role_state('resolv_m3f_a3',enabled=True)
    finally:engine.dispose()


def test_42_generation_four_preserves_revoked_tombstones():
    engine=owner();role_state('resolv_m3f_a4',enabled=False)
    try:
        revoke(engine,'resolv_m3f_a2')
        issue(engine,'resolv_m3f_a4','m3-tenant-a',4,'resolv_m3f_a3')
        assert [(r[1],r[2]) for r in active_rows(engine)]==[(1,'revoked'),(2,'revoked'),(3,'active'),(4,'active')]
        role_state('resolv_m3f_a4',enabled=True)
        with engine.connect().execution_options(isolation_level='SERIALIZABLE') as conn:
            tx=conn.begin();conn.exec_driver_sql('SET LOCAL ROLE '+spec.OWNER)
            with pytest.raises(DBAPIError),conn.begin_nested():
                conn.exec_driver_sql("UPDATE knowledge_security.worker_bindings SET state='active',revoked_at=NULL,revoked_by=NULL,revoke_reason=NULL WHERE binding_generation=1")
            tx.rollback()
    finally:engine.dispose()


def test_50_prepared_statement_rechecks_binding_on_new_snapshot():
    engine=owner();client=authenticate('resolv_m3f_a3',coordinated=True)
    try:
        with client.connect() as conn:
            conn.exec_driver_sql('PREPARE m3_scope_probe AS SELECT tenant_id FROM knowledge_security.worker_scope_v1()')
            assert conn.exec_driver_sql('EXECUTE m3_scope_probe').scalar_one()=='m3-tenant-a';conn.commit()
            revoke(engine,'resolv_m3f_a3')
            assert conn.exec_driver_sql('EXECUTE m3_scope_probe').all()==[];conn.rollback()
            conn.exec_driver_sql('DEALLOCATE m3_scope_probe');conn.commit()
    finally:client.dispose();engine.dispose()


def test_51_snapshot_soft_revocation_and_operator_termination_barrier():
    engine=owner();client=authenticate('resolv_m3f_a4',coordinated=True)
    try:
        with client.connect().execution_options(isolation_level='REPEATABLE READ') as conn:
            conn.exec_driver_sql('SELECT tenant_id FROM knowledge_security.worker_scope_v1()').scalar_one()
            pid,nonce=conn.exec_driver_sql("SELECT pg_backend_pid(),current_setting('application_name')").one()
            revoke(engine,'resolv_m3f_a4')
            # Explicit documented soft-revocation limitation, not worker support for RR.
            assert conn.exec_driver_sql('SELECT tenant_id FROM knowledge_security.worker_scope_v1()').scalar_one()=='m3-tenant-a'
            assert type(pid) is int and pid>0
            operator_sql('ALTER ROLE resolv_m3f_a4 NOLOGIN')
            assert operator_sql(termination_statement(pid=pid,login='resolv_m3f_a4',database=spec.DATABASES[0],nonce=nonce))=='t'
            with pytest.raises(DBAPIError):conn.exec_driver_sql('SELECT 1')
        assert all(r[2]=='revoked' for r in active_rows(engine))
        with engine.begin() as conn:
            with pytest.raises(DBAPIError) as blocked,conn.begin_nested():
                conn.exec_driver_sql("DELETE FROM public.tenants WHERE id='m3-tenant-a'")
            assert blocked.value.orig.pgcode=='23503'
    finally:client.dispose();engine.dispose()


@pytest.mark.parametrize('statement',[
    'DROP POLICY knowledge_worker_bound_v1 ON public.knowledge_chunks',
    'DROP INDEX public.uq_knowledge_versions_tenant_id CASCADE',
    'ALTER TABLE public.knowledge_index_runs ALTER COLUMN parser_version DROP NOT NULL',
    'ALTER TABLE public.knowledge_processing_jobs DROP CONSTRAINT uq_kpj_idempotency',
    'ALTER TABLE public.knowledge_chunks DROP CONSTRAINT fk_kch_index_source',
    'ALTER TABLE public.knowledge_index_runs DROP CONSTRAINT ck_kir_mode',
    'ALTER TABLE public.knowledge_chunks ALTER COLUMN search_vector DROP EXPRESSION',
    'ALTER TABLE public.knowledge_embeddings ALTER COLUMN embedding TYPE public.vector(4)',
    'REVOKE SELECT ON public.knowledge_processing_jobs FROM resolv_app',
    'ALTER INDEX public.uq_kpj_state_scope RENAME TO broken_m3_candidate',
    'ALTER TABLE public.knowledge_processing_attempts ALTER COLUMN worker_login DROP NOT NULL',
    'ALTER TABLE public.knowledge_processing_attempts DROP CONSTRAINT uq_kpa_fence',
    'ALTER TABLE public.knowledge_processing_attempts DROP CONSTRAINT fk_kpa_request',
    'ALTER INDEX public.uq_kpa_running RENAME TO broken_m3_partial',
    'ALTER TABLE public.knowledge_embeddings NO FORCE ROW LEVEL SECURITY',
    'GRANT UPDATE ON public.knowledge_processing_attempts TO resolv_app',
    'ALTER FUNCTION public.m2_processing_attempts_insert_fn() SECURITY DEFINER',
    'ALTER TABLE knowledge_security.worker_bindings DROP CONSTRAINT worker_bindings_tenant_id_fkey',
    'ALTER DEFAULT PRIVILEGES FOR ROLE resolv_knowledge_security_owner GRANT EXECUTE ON ROUTINES TO PUBLIC',
    'ALTER TABLE knowledge_security.worker_bindings DISABLE TRIGGER binding_row_guard',
    'GRANT SELECT (pdf) ON public.knowledge_contents TO resolv_knowledge_reader',
    'GRANT EXECUTE ON FUNCTION knowledge_security.guard_worker_binding_v1() TO resolv_knowledge_reader',
])
def test_60_real_catalog_tamper_rejected_in_rolled_back_transaction(statement):
    engine=owner()
    try:
        with engine.connect() as conn:
            tx=conn.begin()
            if 'knowledge_security' in statement:conn.exec_driver_sql('SET LOCAL ROLE '+spec.OWNER)
            conn.exec_driver_sql(statement)
            conn.exec_driver_sql('RESET ROLE')
            with pytest.raises(RuntimeError):verify_worker_security(conn)
            tx.rollback()
    finally:engine.dispose()


@pytest.mark.parametrize('statements', [
    ("ALTER TABLE knowledge_security.worker_bindings ALTER COLUMN revoked_by TYPE varchar",),
    ("ALTER TABLE knowledge_security.worker_bindings ALTER COLUMN revoked_by TYPE text",),
    ("CREATE DOMAIN knowledge_security.native_name_domain AS pg_catalog.name",
     "ALTER TABLE knowledge_security.worker_bindings ALTER COLUMN revoked_by TYPE knowledge_security.native_name_domain"),
    ("ALTER TABLE knowledge_security.worker_bindings ALTER COLUMN change_ref TYPE varchar(129)",),
    ("ALTER TABLE knowledge_security.worker_bindings ALTER COLUMN created_by DROP NOT NULL",),
    ("ALTER TABLE knowledge_security.worker_bindings ADD COLUMN unexpected text",),
    ("ALTER TABLE knowledge_security.worker_bindings DROP COLUMN revoke_reason CASCADE",),
    ("ALTER TABLE knowledge_security.worker_bindings DROP COLUMN revoked_by CASCADE",
     "ALTER TABLE knowledge_security.worker_bindings ADD COLUMN revoked_by name"),
], ids=['varchar-for-name', 'text-for-name', 'domain-for-name', 'typmod',
        'nullability', 'extra-column', 'missing-column', 'dropped-readded'])
def test_61_native_registry_attribute_tamper_rollback(statements):
    """Prepared real catalog gate; always rollback, including DDL errors."""
    from db.knowledge_worker_verification import verify_registry_columns
    engine = owner()
    try:
        with engine.connect() as conn:
            tx = conn.begin()
            try:
                verify_registry_columns(conn)
                conn.exec_driver_sql('SET LOCAL ROLE ' + spec.OWNER)
                for statement in statements:
                    conn.exec_driver_sql(statement)
                conn.exec_driver_sql('RESET ROLE')
                with pytest.raises(RuntimeError, match='columns/types/nullability'):
                    verify_registry_columns(conn)
            finally:
                tx.rollback()
        with engine.connect() as conn:
            verify_registry_columns(conn)
    finally:
        engine.dispose()


# Self-FK mutations need only the existing registry owner's authority. The
# temporary public.tenants REFERENCES grant remains revoked; never regrant it.
_SELF_FK = 'worker_bindings_tenant_id_predecessor_login_oid_fkey'
_DROP_SELF_FK = 'ALTER TABLE knowledge_security.worker_bindings DROP CONSTRAINT ' + _SELF_FK
_ADD_SELF_FK = ('ALTER TABLE knowledge_security.worker_bindings ADD CONSTRAINT ' + _SELF_FK +
    ' FOREIGN KEY (tenant_id,predecessor_login_oid) REFERENCES '
    'knowledge_security.worker_bindings(tenant_id,login_oid)')


@pytest.mark.parametrize('statements', [
    (_DROP_SELF_FK,),
    ('ALTER TABLE knowledge_security.worker_bindings RENAME CONSTRAINT ' + _SELF_FK + ' TO wrong_fk',),
    ('ALTER TABLE knowledge_security.worker_bindings ADD CONSTRAINT extra_fk '
     'FOREIGN KEY (tenant_id,predecessor_login_oid) REFERENCES '
     'knowledge_security.worker_bindings(tenant_id,login_oid)',),
    (_DROP_SELF_FK, _ADD_SELF_FK + ' ON UPDATE CASCADE'),
    (_DROP_SELF_FK, _ADD_SELF_FK + ' ON DELETE RESTRICT'),
    ('ALTER TABLE knowledge_security.worker_bindings ALTER CONSTRAINT ' + _SELF_FK +
     ' DEFERRABLE INITIALLY IMMEDIATE',),
    ('ALTER TABLE knowledge_security.worker_bindings ALTER CONSTRAINT ' + _SELF_FK +
     ' DEFERRABLE INITIALLY DEFERRED',),
    (_DROP_SELF_FK, _ADD_SELF_FK + ' NOT VALID'),
    (_DROP_SELF_FK,
     'ALTER TABLE knowledge_security.worker_bindings ADD CONSTRAINT ' + _SELF_FK +
     ' FOREIGN KEY (predecessor_login_oid,tenant_id) REFERENCES '
     'knowledge_security.worker_bindings(login_oid,tenant_id)'),
], ids=['missing', 'renamed', 'additional', 'cascade', 'restrict', 'deferrable',
        'deferred', 'unvalidated', 'reordered-columns'])
def test_62_native_registry_fk_tamper_rollback(statements):
    """Prepared PG18 gate: baseline, native rejection, rollback, baseline."""
    from db.knowledge_worker_verification import verify_registry_foreign_keys
    engine = owner()
    try:
        with engine.connect() as conn:
            tx = conn.begin()
            try:
                verify_registry_foreign_keys(conn)
                conn.exec_driver_sql('SET LOCAL ROLE ' + spec.OWNER)
                for statement in statements:
                    conn.exec_driver_sql(statement)
                conn.exec_driver_sql('RESET ROLE')
                with pytest.raises(RuntimeError, match='retention FK mismatch'):
                    verify_registry_foreign_keys(conn)
            finally:
                tx.rollback()
        with engine.connect() as conn:
            verify_registry_foreign_keys(conn)
    finally:
        engine.dispose()


@pytest.mark.parametrize('target',['postgres','template0','template1',spec.DATABASES[1]])
def test_24_hba_rejects_other_databases_independent_of_client_admission(target):
    # Arbitrary client, intentionally not authenticate()'s home-database checker.
    login='resolv_m3f_b1'
    engine=create_engine(URL.create('postgresql+psycopg2',username=login,
        password=os.environ.get('M3B_PASSWORD_'+login.upper()),host='127.0.0.1',port=55433,database=target),
        hide_parameters=True,connect_args={'connect_timeout':5})
    try:
        with pytest.raises(DBAPIError) as denied:
            with engine.connect():pass
        assert_explicit_hba_rejection(denied.value.orig, host='127.0.0.1', login=login,
                                     database=target, port=55433)
    finally:engine.dispose()


@pytest.mark.parametrize('statement',[
    'SELECT pg_catalog.lo_create(0)',
    'SELECT pg_catalog.lo_creat(-1)',
    "SELECT pg_catalog.lo_from_bytea(0,decode('01','hex'))",
    'SELECT pg_catalog.lo_get(1)',
])
def test_25_large_object_catalog_calls_denied(statement):
    engine=authenticate('resolv_m3f_b1')
    try:
        with engine.begin() as conn:
            with pytest.raises(DBAPIError) as denied,conn.begin_nested():conn.exec_driver_sql(statement)
            assert denied.value.orig.pgcode=='42501'
    finally:engine.dispose()



def test_26_default_worker_timeouts_remain_short():
    engine=authenticate('resolv_m3f_b1')
    try:
        with engine.connect() as conn:
            assert conn.exec_driver_sql("SELECT current_setting('statement_timeout'),current_setting('lock_timeout'),current_setting('transaction_timeout')").one()==('2s','250ms','5s')
    finally:engine.dispose()
