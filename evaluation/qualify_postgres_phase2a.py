"""Local PG16 qualification in newly allocated synthetic databases; never Supabase."""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from sqlalchemy import create_engine, text, inspect, MetaData, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import DBAPIError

OUT = Path(os.getenv('POSTGRES_QUALIFICATION_OUTPUT_DIR', 'docs/backend-release/evidence/phase2a'))


def main():
    url = make_url(os.environ['POSTGRES_TEST_ADMIN_URL'])
    if (url.host, url.port, url.database, url.username) != ('127.0.0.1', 55432, 'd2c_test', 'testadmin'):
        raise RuntimeError('This runner is guarded for the explicitly authorized local disposable container only')
    os.environ.update(DATABASE_URL=url.render_as_string(hide_password=False), TOOLS_MODE='mock',
        LIVE_REFUNDS_ENABLED='0', OPENAI_API_KEY='unconfigured', PINECONE_API_KEY='', KNOWLEDGE_EMBEDDINGS='none')
    from db.session import Base, SessionLocal
    import db.models as models
    import db.migrate as migration
    from controlplane.tenant_context import use_tenant
    from controlplane.provenance import provenance_scope
    admin=create_engine(url,isolation_level='AUTOCOMMIT')
    nonce=uuid.uuid4().hex[:8]
    allocated=[]; report={'engine':'PostgreSQL','supabase':'NOT CONNECTED','tests':{},'databases':allocated}
    def new_database(tag):
        name=f'd2c_test_p2a_{nonce}_{tag}'
        assert re.fullmatch(r'd2c_test_p2a_[a-z0-9_]+',name)
        with admin.connect() as conn:
            conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
        allocated.append(name)
        return create_engine(url.set(database=name))
    def ledger(engine):
        with engine.connect() as conn:
            return list(conn.execute(text('SELECT version FROM schema_migrations ORDER BY version')).scalars())
    fresh=new_database('fresh')
    migration.apply_migrations(fresh);migration.verify_schema(fresh)
    report['tests']['fresh_migrations']={'status':'PASS','ledger':ledger(fresh)}
    migration.apply_migrations(fresh)
    assert len(ledger(fresh))==len(migration.VERSIONS)
    report['tests']['migration_replay']='PASS'
    for version in ('001_pilot','002_conversation_provenance'):
        engine=new_database('upgrade'+version[:3])
        old=MetaData()
        for table in Base.metadata.sorted_tables:
            if table.name not in {'knowledge_documents','knowledge_versions','security_sessions','password_resets','auth_locks','security_audit','tenant_pauses'}:
                table.to_metadata(old)
        if version=='001_pilot':
            for table in old.tables.values():
                if 'provenance' in table.c:
                    table.indexes={i for i in table.indexes if 'provenance' not in i.columns}
                    table._columns.remove(table.c.provenance)
        with engine.begin() as conn:
            old.create_all(conn)
            conn.execute(text('CREATE TABLE schema_migrations (version VARCHAR(64) PRIMARY KEY, applied_at TIMESTAMP)'))
            conn.execute(text("INSERT INTO schema_migrations(version) VALUES ('001_pilot')"))
            if version.startswith('002'):
                conn.execute(text("INSERT INTO schema_migrations(version) VALUES ('002_conversation_provenance')"))
            for table,values in [('sessions',{'session_id':'historical-session','tenant_id':'historical-tenant','customer_id':'historical-customer'}),
                                 ('cases',{'case_id':'historical-case','session_id':'historical-session','tenant_id':'historical-tenant','customer_id':'historical-customer'})]:
                if 'provenance' in old.tables[table].c:values['provenance']='LEGACY'
                conn.execute(old.tables[table].insert().values(**values))
            content='1. Returns are accepted within thirty days with original packaging.'
            conn.execute(old.tables['knowledge_snapshots'].insert().values(id='historical-snapshot',tenant_id='historical-tenant',filename='Historical returns',page_count=0,status='ingested'))
            conn.execute(old.tables['knowledge_contents'].insert().values(id='historical-snapshot',tenant_id='historical-tenant',pdf=b'',sha256=hashlib.sha256(content.encode()).hexdigest(),chunks_json=[{'page_content':content,'metadata':{'tenant_id':'historical-tenant','knowledge_snapshot':'historical-snapshot','chunk_id':'historical-chunk','source_id':'historical-source'}}]))
        migration.apply_migrations(engine);migration.verify_schema(engine);migration.apply_migrations(engine)
        with engine.connect() as conn:
            assert conn.execute(text('SELECT provenance FROM cases')).scalar_one()=='LEGACY'
            assert conn.execute(text('SELECT active_version_id FROM knowledge_documents')).scalar_one()=='historical-snapshot'
        report['tests']['upgrade_'+version]='PASS: historical case, LEGACY provenance and policy retained; replay verified'
        engine.dispose()
    failed=new_database('rollback')
    normal=migration.migration_steps
    def fail(conn):
        conn.execute(text('CREATE TABLE synthetic_rollback_probe (id INTEGER)'))
        raise RuntimeError('intentional migration failure')
    migration.migration_steps=lambda:[*normal()[:2],(migration.VERSIONS[2],fail)]
    try:
        try:migration.apply_migrations(failed)
        except RuntimeError as exc:assert str(exc)=='intentional migration failure'
        else:raise AssertionError('failure did not abort')
    finally:migration.migration_steps=normal
    with failed.connect() as conn:
        assert not inspect(conn).get_table_names()
    migration.apply_migrations(failed);migration.verify_schema(failed)
    report['tests']['failed_migration_rollback_recovery']='PASS: transactional DDL and ledger rollback, then successful retry'
    failed.dispose()
    concurrent=new_database('concurrent');concurrent_url=concurrent.url;concurrent.dispose()
    barrier=Barrier(2)
    def migrate(_):
        engine=create_engine(concurrent_url)
        try:barrier.wait(timeout=15);migration.apply_migrations(engine)
        finally:engine.dispose()
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(migrate,range(2)))
    concurrent=create_engine(concurrent_url);migration.verify_schema(concurrent)
    assert ledger(concurrent)==list(migration.VERSIONS)
    report['tests']['concurrent_migrations']='PASS: two independent engines, one ordered ledger'
    concurrent.dispose()
    app_url=fresh.url.set(username='d2c_test_app',password='integration-test-only')
    app_engine=create_engine(app_url,pool_size=2,max_overflow=0)
    def grant(engine):
        with engine.begin() as conn:
            conn.execute(text('REVOKE CREATE ON SCHEMA public FROM PUBLIC'))
            conn.execute(text('GRANT USAGE ON SCHEMA public TO d2c_test_app'))
            conn.execute(text('GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO d2c_test_app'))
            conn.execute(text('GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO d2c_test_app'))
            conn.execute(text('REVOKE INSERT,UPDATE,DELETE ON schema_migrations FROM d2c_test_app'))
    grant(fresh)
    factory=sessionmaker(app_engine)
    SessionLocal.configure(bind=app_engine)
    from controlplane.keys import ensure_tenant
    from identity.session import create_customer_session
    from memory.service import MemoryService
    from controlplane.knowledge import store_text,store_pdf
    from rag.managed import TenantRetriever
    tenant_a,tenant_b='synthetic-a','synthetic-b'
    test_case=None;test_run=None;test_customer=None
    for tenant in (tenant_a,tenant_b):
        with use_tenant(tenant),provenance_scope('LIVE'):
            ensure_tenant(tenant,'Synthetic recovery tenant')
            auth=create_customer_session(tenant,tenant+'-live')
            memory=MemoryService();session=memory.create_session(tenant_id=tenant,customer_id=auth.customer_ref)
            live_case=memory.create_case(tenant_id=tenant,customer_id=auth.customer_ref,session_id=session.session_id)
            with factory() as db:
                db.add(models.MessageRow(session_id=session.session_id,case_id=live_case.case_id,role='user',content='Synthetic LIVE policy question'));db.commit()
            first=store_text(tenant,'Returns','returns','1. Returns are accepted within thirty days in original packaging.')
        with use_tenant(tenant),provenance_scope('TEST'):
            auth=create_customer_session(tenant,tenant+'-test')
            memory=MemoryService();session=memory.create_session(tenant_id=tenant,customer_id=auth.customer_ref)
            case=memory.create_case(tenant_id=tenant,customer_id=auth.customer_ref,session_id=session.session_id)
            with factory() as db:
                run_id=uuid.uuid4().hex
                db.add(models.MessageRow(session_id=session.session_id,case_id=case.case_id,role='user',content='Synthetic TEST policy question'))
                db.add(models.WorkflowRunRow(id=run_id,tenant_id=tenant,case_id=case.case_id,workflow_name='refund',status='waiting_input',input_json={'tools_mode':'live'}));db.commit()
            if tenant==tenant_a:test_case,test_run,test_customer=case.case_id,run_id,auth.customer_ref
    with use_tenant(tenant_a),factory() as db:
        rows=db.execute(select(models.CaseRow)).scalars().all()
        assert len(rows)==2 and all(r.tenant_id==tenant_a for r in rows)
    with use_tenant(''),factory() as db:assert not db.execute(select(models.CaseRow)).scalars().all()
    report['tests']['seeded_restricted_role_isolation']='PASS: LIVE/TEST parents inserted; tenant A sees only its two cases; missing context sees none'
    # Valid role schema startup: production verification against existing schema,
    # not production TLS transport qualification (this is localhost PostgreSQL).
    import db.session as session_module
    previous_engine=session_module.engine;previous_env=os.environ.get('APP_ENV')
    session_module.engine=app_engine;os.environ['APP_ENV']='production'
    try:session_module.ensure_schema()
    finally:
        session_module.engine=previous_engine
        if previous_env is None:os.environ.pop('APP_ENV',None)
        else:os.environ['APP_ENV']=previous_env
    with app_engine.begin() as conn:
        try:
            with conn.begin_nested():conn.execute(text('CREATE TABLE forbidden_app_ddl (id INTEGER)'))
        except DBAPIError:pass
        else:raise AssertionError('application role can create tables')
    report['tests']['restricted_role_startup_and_ddl_denial']='PASS'
    # New process, restricted role, persisted workflow claims live but must remain TEST.
    child='''
import os,uuid
from sqlalchemy import select
from db.session import SessionLocal
from db.models import InteractionRow,OutboxRow
from controlplane.tenant_context import use_tenant
from workflows.engine import WorkflowEngine
from workflows.context import WorkflowContext
from controlplane.provenance import current
from controlplane.mode import current_tools_mode
from controlplane.outbox import enqueue
with use_tenant(os.environ['P2A_TENANT']):
 engine=WorkflowEngine()
 def step(*args):
  assert current()=='TEST' and current_tools_mode()=='mock'
  with SessionLocal() as db:
   db.add(InteractionRow(interaction_id=uuid.uuid4().hex,conversation_id=uuid.uuid4().hex,tenant_id=os.environ['P2A_TENANT'],customer_id=os.environ['P2A_CUSTOMER'],case_id=os.environ['P2A_CASE']))
   enqueue(db,tenant_id=os.environ['P2A_TENANT'],key='must-not-notify',kind='email',payload={'run_id':os.environ['P2A_RUN'],'to':'never@example.test'});db.commit()
  return 'safe'
 engine._walk_steps=step
 assert engine._walk(os.environ['P2A_RUN'],WorkflowContext(tenant_id=os.environ['P2A_TENANT'],case_id=os.environ['P2A_CASE'],customer_id=os.environ['P2A_CUSTOMER'],tools_mode='live'),None)=='safe'
 with SessionLocal() as db:
  assert db.query(InteractionRow).filter(InteractionRow.case_id==os.environ['P2A_CASE']).one().provenance=='TEST'
  assert db.query(OutboxRow).count()==0
'''
    env=dict(os.environ,DATABASE_URL=app_url.render_as_string(hide_password=False),P2A_TENANT=tenant_a,P2A_CASE=test_case,P2A_RUN=test_run,P2A_CUSTOMER=test_customer,TOOLS_MODE='live')
    result=subprocess.run([sys.executable,'-B','-c',child],env=env,capture_output=True,text=True)
    if result.returncode:raise RuntimeError('Restricted TEST restart failed: '+result.stderr)
    report['tests']['persisted_test_restart']='PASS: separate process, forced mock, inherited TEST interaction, no notification'
    # Version activation and retrieval under the restricted role.
    with use_tenant(tenant_a):
        first=store_text(tenant_a,'Shipping','shipping','1. Shipping is free on qualifying orders over one hundred dollars.')
        replacement=store_text(tenant_a,'Shipping updated','shipping','1. Shipping takes five business days after processing.',document_id=first['document_id'],expected_revision=1)
        docs=TenantRetriever().retrieve('shipping processing',metadata_filter={'tenant_id':tenant_a})
        assert docs and all(d.metadata['knowledge_snapshot']==replacement['id'] for d in docs)
        assert not TenantRetriever().retrieve('shipping processing',metadata_filter={'tenant_id':tenant_b})
    report['tests']['retrieval_after_version_activation']='PASS: only active authorized version retrieved'
    # Searchable PDF included in recovery source without importing application tests.
    import io
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
    writer=PdfWriter();page=writer.add_blank_page(width=612,height=792)
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})})})
    stream=DecodedStreamObject();stream.set_data(b'BT /F1 12 Tf 50 700 Td (1. Refunds require inspection within fourteen days.) Tj ET');page[NameObject('/Contents')]=writer._add_object(stream)
    binary=io.BytesIO();writer.write(binary)
    with use_tenant(tenant_a):store_pdf(tenant_a,'Refunds.pdf',binary.getvalue())
    restored=new_database('restored')
    start=time.perf_counter()
    dump=subprocess.run(['docker','exec','resolv-phase2-postgres','pg_dump','-U','testadmin','-d',fresh.url.database,'--format=custom','--no-owner','--no-acl'],capture_output=True,check=True)
    backup_seconds=time.perf_counter()-start
    archive=Path('artifacts/backend-release/phase2a')/f'{nonce}-synthetic.dump'
    archive.parent.mkdir(parents=True,exist_ok=True);archive.write_bytes(dump.stdout)
    start=time.perf_counter()
    subprocess.run(['docker','exec','-i','resolv-phase2-postgres','pg_restore','-U','testadmin','-d',restored.url.database,'--no-owner','--no-acl','--exit-on-error'],input=dump.stdout,capture_output=True,check=True)
    restore_seconds=time.perf_counter()-start
    migration.apply_migrations(restored);migration.verify_schema(restored);grant(restored)
    def counts(engine):
        with engine.connect() as conn:
            return {table:conn.execute(text(f'SELECT count(*) FROM "{table}"')).scalar_one() for table in inspect(conn).get_table_names()}
    assert counts(fresh)==counts(restored)
    with fresh.connect() as src,restored.connect() as dst:
        assert src.execute(text('SELECT id,sha256 FROM knowledge_contents ORDER BY id')).all()==dst.execute(text('SELECT id,sha256 FROM knowledge_contents ORDER BY id')).all()
        assert src.execute(text('SELECT id,active_version_id FROM knowledge_documents ORDER BY id')).all()==dst.execute(text('SELECT id,active_version_id FROM knowledge_documents ORDER BY id')).all()
        assert dst.execute(text('SELECT count(*) FROM cases c JOIN sessions s ON c.session_id=s.session_id WHERE c.tenant_id<>s.tenant_id OR c.provenance<>s.provenance')).scalar_one()==0
    restored_app=create_engine(restored.url.set(username='d2c_test_app',password='integration-test-only'),pool_size=1,max_overflow=0)
    SessionLocal.configure(bind=restored_app)
    with use_tenant(tenant_a),SessionLocal() as db:
        rows=db.execute(select(models.CaseRow)).scalars().all()
        assert len(rows)==2 and all(r.tenant_id==tenant_a for r in rows)
    with use_tenant(tenant_a):
        assert TenantRetriever().retrieve('refunds fourteen',metadata_filter={'tenant_id':tenant_a})
    with use_tenant(''),SessionLocal() as db:assert not db.execute(select(models.CaseRow)).scalars().all()
    session_module.engine=restored_app;os.environ['APP_ENV']='production'
    try:session_module.ensure_schema()
    finally:
        session_module.engine=previous_engine
        if previous_env is None:os.environ.pop('APP_ENV',None)
        else:os.environ['APP_ENV']=previous_env
    report['tests']['postgresql_backup_restore']={'status':'PASS','archive':str(archive),'archive_sha256':hashlib.sha256(dump.stdout).hexdigest(),'backup_bytes':len(dump.stdout),'backup_seconds':backup_seconds,'restore_seconds':restore_seconds,'row_counts':counts(restored),'active_versions_digests_relationships':'PASS','restricted_role_isolation_retrieval_startup':'PASS','source_preserved':True}
    with fresh.connect() as conn:
        report['schema']={'tables':[{ 'name':t,'columns':inspect(conn).get_columns(t),'foreign_keys':inspect(conn).get_foreign_keys(t),'indexes':inspect(conn).get_indexes(t),'checks':inspect(conn).get_check_constraints(t)} for t in inspect(conn).get_table_names()]}
        report['server_version']=conn.execute(text('SHOW server_version')).scalar_one()
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'postgres-qualification.json').write_text(json.dumps(report,indent=2,default=str))
    for engine in (restored_app,app_engine,fresh,restored,admin):engine.dispose()
    print('PostgreSQL Phase2A qualification PASS; Supabase NOT CONNECTED')
    print('Synthetic databases retained:',', '.join(allocated))


if __name__=='__main__':main()
