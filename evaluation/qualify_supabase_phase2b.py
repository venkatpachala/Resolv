"""Explicitly pinned PostgreSQL17 staging checks; synthetic data, no destructive reset."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timedelta
import json
import os
import re
from pathlib import Path
import time
from threading import Barrier
import uuid
from unittest.mock import patch

from evaluation.supabase_stage import PROJECT, HOST, EVIDENCE, environment, connect


def main():
    global EVIDENCE
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-ref', required=True)
    parser.add_argument('--authorize-synthetic-writes', action='store_true')
    parser.add_argument('--catalog-only', action='store_true')
    parser.add_argument('--component-smoke', action='store_true')
    parser.add_argument('--resume-run')
    parser.add_argument('--evidence-dir')
    args=parser.parse_args()
    if args.evidence_dir:
        candidate=Path(args.evidence_dir)
        if not candidate.resolve().is_relative_to(Path('docs/backend-release/evidence/phase3a').resolve()):parser.error('Phase3A evidence override must remain under its evidence directory')
        EVIDENCE=candidate;EVIDENCE.mkdir(parents=True,exist_ok=True)
    if args.project_ref!=PROJECT or not args.authorize_synthetic_writes:
        parser.error('Owner-authorized synthetic staging writes required')
    os.environ.update(environment('resolv_app'))
    os.environ.pop('MIGRATION_DATABASE_URL',None)
    from sqlalchemy import select, text, func, inspect
    from sqlalchemy.exc import DBAPIError
    from db.session import engine, SessionLocal, Base, ensure_schema, build_database_engine
    from db import models as m
    from controlplane.tenant_context import use_tenant
    from controlplane.provenance import provenance_scope, current
    from controlplane.keys import ensure_tenant, issue_key
    from identity.session import create_customer_session
    from memory.service import MemoryService
    from fastapi.testclient import TestClient
    from gateway.main import app
    from rag.managed import TenantRetriever
    from controlplane.knowledge import store_text, store_pdf
    from controlplane.outbox import enqueue
    from controlplane.mode import current_tools_mode
    from langchain_core.messages import AIMessage
    report={'project_ref':PROJECT,'database':'postgres','host':HOST,'principal':'resolv_app',
        'ai':'deterministic graph double; retrieval and persistence real',
        'providers':'blocked; mock workflow tools only','checks':{},'started_utc':datetime.utcnow().isoformat()+'Z'}
    run='p2b_'+uuid.uuid4().hex[:12]
    report['run_id']=run
    output=EVIDENCE/(run+'-qualification.json')
    fixtures={}
    resumed=False
    if args.resume_run:
        if not re.fullmatch(r'p2b_[0-9a-f]{12}',args.resume_run):
            parser.error('Invalid synthetic run identifier')
        previous=EVIDENCE/(args.resume_run+'-qualification.json')
        saved=json.loads(previous.read_text())
        assert saved['project_ref']==PROJECT and saved['database']=='postgres' and saved['principal']=='resolv_app'
        required=('restricted_role_schema_data_api_security','synthetic_fixture_seed','tenant_and_parent_isolation',
                  'pool_timeout_reset','provenance_raw_sql','api_journeys_A_B_D','knowledge_journey_C')
        assert all(saved['checks'].get(name,{}).get('status')=='PASS' for name in required)
        assert saved['checks'].get('concurrency_and_journey_F',{}).get('status')=='FAIL'
        archive=EVIDENCE/(args.resume_run+'-before-resume.json')
        if archive.exists():raise RuntimeError('Resume archive exists; inspect before another resume')
        archive.write_text(previous.read_text())
        report=saved
        report['previous_failure_locations']=report.pop('failure_locations',[])
        report['resume']={'retained_executed_checks':list(required),'resumed_utc':datetime.utcnow().isoformat()+'Z',
            'cause':'Test assumed one total outbox row; configured support email also legitimately queues handoff notification. Compare exact pre-failure row set.'}
        fixtures['tenants']=saved['synthetic_tenants'];fixtures['merchants']=[]
        assert all(tenant.startswith(args.resume_run+'_') for tenant in fixtures['tenants'])
        for tenant in fixtures['tenants']:
            with use_tenant(tenant):
                row,key=issue_key(tenant,role='supervisor',mode='test')
                with SessionLocal() as db:
                    db.get(m.ApiKeyRow,row.id).reveal_once=None;db.commit()
            fixtures['merchants'].append({'Authorization':'Bearer '+key})
        output=previous;resumed=True
    def checkpoint():
        output.write_text(json.dumps(report,indent=2,default=str)+'\n')
    def check(name, fn):
        started=time.monotonic()
        try:
            result=fn()
            report['checks'][name]={'status':'PASS','duration_seconds':round(time.monotonic()-started,3),'actual':result}
            print(name,'PASS',flush=True)
        except Exception as exc:
            report['checks'][name]={'status':'FAIL','duration_seconds':round(time.monotonic()-started,3),
                'exception_type':type(exc).__name__,'sqlstate':getattr(getattr(exc,'orig',exc),'pgcode',None),
                'diagnostic':getattr(getattr(getattr(exc,'orig',exc),'diag',None),'message_primary',None)}
            checkpoint()
            raise
        checkpoint()
    def parallel(fn):
        barrier=Barrier(2)
        def call(i):
            barrier.wait(timeout=15)
            return fn(i)
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(call,range(2)))
    def call(method,path,headers=None,body=None,**kwargs):
        client=TestClient(app,base_url='https://resolv-staging.invalid')
        try:
            return client.request(method,path,headers=headers,json=body,**kwargs)
        finally:
            client.close()
    def merchant(i=0):
        return fixtures['merchants'][i]
    def seed():
        fixtures['tenants']=[run+'_a',run+'_b'];fixtures['merchants']=[]
        for tenant in fixtures['tenants']:
            with use_tenant(tenant):
                ensure_tenant(tenant,'Synthetic Phase2B')
                row,key=issue_key(tenant,role='supervisor',mode='test')
                with SessionLocal() as db:
                    stored=db.get(m.ApiKeyRow,row.id)
                    stored.reveal_once=None
                    db.commit()
                fixtures['merchants'].append({'Authorization':'Bearer '+key})
        from identity.accounts import hash_password,tenant_for_credentials
        password=uuid.uuid4().hex
        with SessionLocal() as db:
            db.add(m.OwnerAccountRow(id=uuid.uuid4().hex,email=run+'@example.invalid',password_hash=hash_password(password),tenant_id=fixtures['tenants'][0]))
            db.commit()
        assert tenant_for_credentials(run+'@example.invalid',password)==fixtures['tenants'][0]
        report['synthetic_tenants']=fixtures['tenants']
        return {'tenant_count':2,'api_keys':'hash persisted; raw reveal removed'}
    def security_catalog(require_startup=True):
        if require_startup:
            ensure_schema()
        with engine.connect() as connection:
            assert connection.execute(text('SELECT current_user')).scalar_one()=='resolv_app'
            flags=connection.execute(text('SELECT rolsuper,rolbypassrls,rolcreatedb,rolcreaterole FROM pg_roles WHERE rolname=current_user')).one()
            assert not any(flags)
            assert not connection.execute(text("SELECT pg_has_role(current_user,'resolv_migrator','MEMBER')")).scalar_one()
            inspector=inspect(connection)
            assert set(inspector.get_table_names(schema='public'))==set(Base.metadata.tables)|{'schema_migrations'}
            from db.rls import _TABLES
            rls=list(connection.execute(text("SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity,pg_get_userbyid(c.relowner) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r'")).mappings())
            tenant_tables = _TABLES + ('messages','workflow_steps')
            assert all(r['relrowsecurity'] and r['relforcerowsecurity'] for r in rls if r['relname'] in tenant_tables)
            assert all(r['pg_get_userbyid']=='resolv_migrator' for r in rls)
            leaked=[]
            for role in ('anon','authenticated','service_role'):
                tables=connection.execute(text("SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND CASE WHEN c.relkind='r' THEN has_table_privilege(:role,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') ELSE false END"),{'role':role}).scalars().all()
                sequences=connection.execute(text("SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND CASE WHEN c.relkind='S' THEN has_sequence_privilege(:role,c.oid,'USAGE,SELECT,UPDATE') ELSE false END"),{'role':role}).scalars().all()
                functions=connection.execute(text("SELECT proname FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND pg_get_userbyid(p.proowner)='resolv_migrator' AND has_function_privilege(:role,p.oid,'EXECUTE')"),{'role':role}).scalars().all()
                if tables or sequences or functions:leaked.append({'role':role,'tables':tables,'sequences':sequences,'functions':functions})
            (EVIDENCE/'data-api-effective-privileges.json').write_text(json.dumps({'leaks':leaked},indent=2))
            assert not leaked
            public_acl=connection.execute(text("SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault(CASE WHEN c.relkind='S' THEN 'S'::\"char\" ELSE 'r'::\"char\" END,c.relowner))) a WHERE n.nspname='public' AND c.relkind IN ('r','S') AND a.grantee=0")).scalars().all()
            assert not public_acl
            triggers=list(connection.execute(text("SELECT c.relname,t.tgname FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND NOT t.tgisinternal ORDER BY 1,2")))
            policies=[dict(row)for row in connection.execute(text("SELECT tablename,policyname,roles,cmd,qual,with_check FROM pg_policies WHERE schemaname='public' ORDER BY tablename,policyname")).mappings()]
            (EVIDENCE/'security-catalog.json').write_text(json.dumps({'rls':[dict(r)for r in rls],'policies':policies,'triggers':[list(r)for r in triggers],'data_api_effective_privilege_leaks':leaked,'public_table_sequence_acl':public_acl},indent=2,default=str))
        return {'application_startup_schema':'PASS' if require_startup else 'NOT EXECUTED','role':'NOSUPERUSER NOBYPASSRLS','rls_tables':len(tenant_tables),'tables':len(rls),'triggers':len(triggers),'data_api_exposure':'none observed'}
    def fixture(i=0,provenance='LIVE'):
        tenant=fixtures['tenants'][i]
        with use_tenant(tenant),provenance_scope(provenance):
            if provenance == 'LEGACY':
                # Historical capability fixture, not a newly opened public session
                # (the trusted public constructor deliberately assigns LIVE).
                with SessionLocal() as db:
                    auth=m.CustomerSessionRow(id=uuid.uuid4().hex,tenant_id=tenant,
                        customer_ref='legacy_'+uuid.uuid4().hex,expires_at=datetime.utcnow()+timedelta(hours=1))
                    db.add(auth);db.commit();db.refresh(auth);db.expunge(auth)
            else:
                auth=create_customer_session(tenant,uuid.uuid4().hex)
            memory=MemoryService()
            session=memory.create_session(tenant_id=tenant,customer_id=auth.customer_ref)
            case=memory.create_case(tenant_id=tenant,customer_id=auth.customer_ref,session_id=session.session_id)
            return auth,session,case
    def isolation():
        a,s,c=fixture();fixtures['primary']=(a,s,c)
        for tenant,visible in ((fixtures['tenants'][0],True),(fixtures['tenants'][1],False),('',False),(fixtures['tenants'][0],True)):
            with use_tenant(tenant),SessionLocal() as db:
                assert (db.get(m.CaseRow,c.case_id)is not None)==visible
                if not visible:
                    assert db.execute(text('UPDATE cases SET status=\'resolved\' WHERE case_id=:id'),{'id':c.case_id}).rowcount==0
                    db.rollback()
        with use_tenant(fixtures['tenants'][1]),SessionLocal() as db:
            try:
                db.execute(m.SessionRow.__table__.insert().values(session_id=uuid.uuid4().hex,tenant_id=fixtures['tenants'][0],customer_id='forbidden',provenance='LIVE'))
                db.commit()
            except DBAPIError as exc:
                assert exc.orig.pgcode=='42501';db.rollback()
            else:raise AssertionError('RLS insert accepted')
        with use_tenant(fixtures['tenants'][0]),SessionLocal() as db:
            db.add(m.CaseRow(case_id=uuid.uuid4().hex,session_id=s.session_id,customer_id=s.customer_id,tenant_id=fixtures['tenants'][1]))
            try:db.commit()
            except ValueError as exc:assert str(exc)=='Cross-tenant parent association';db.rollback()
            else:raise AssertionError('ORM association accepted')
        with use_tenant(fixtures['tenants'][1]),SessionLocal() as db:
            try:
                db.execute(m.CaseRow.__table__.insert().values(case_id=uuid.uuid4().hex,session_id=s.session_id,customer_id=s.customer_id,tenant_id=fixtures['tenants'][1],provenance='LIVE'))
                db.commit()
            except DBAPIError as exc:assert exc.orig.pgcode=='P0001';db.rollback()
            else:raise AssertionError('Hidden SQL parent accepted')
        auth={'Authorization':'Session '+a.id}
        assert call('GET',f'/v1/desk/cases/{c.case_id}',merchant(1)).status_code==404
        assert call('GET','/v1/desk/cases').status_code==401
        with use_tenant(fixtures['tenants'][0]):
            _,key=issue_key(fixtures['tenants'][0],role='widget',mode='test')
        assert call('GET','/v1/desk/cases',{'Authorization':'Bearer '+key}).status_code==403
        for caller in (merchant(),auth):
            assert call('GET','/metrics',caller).status_code==401
            for path in ('/v1/worker_heartbeats','/v1/execution_leases','/v1/owner_accounts','/v1/api_keys'):
                assert call('GET',path,caller).status_code==404
        assert call('GET','/v1/me',auth).status_code==401
        assert call('GET','/v1/me',merchant()).json()['tenant_id']==fixtures['tenants'][0]
        for statement in ("INSERT INTO schema_migrations(version) VALUES ('forbidden')",
                          "DELETE FROM owner_accounts WHERE false",
                          "UPDATE owner_accounts SET email='forbidden' WHERE false",
                          "DELETE FROM api_keys WHERE false",
                          "CREATE TABLE public.phase2b_forbidden_ddl(id integer)"):
            with engine.connect() as connection:
                try:connection.execute(text(statement))
                except DBAPIError as exc:assert exc.orig.pgcode=='42501'
                else:raise AssertionError('Forbidden global operation accepted')
        return {'cross_tenant_read_update_insert':'denied','orm_and_raw_parent':'denied','api_auth_role_tenant':'PASS'}
    def pool_deadline():
        with patch.dict(os.environ,{'DB_POOL_SIZE':'1','DB_MAX_OVERFLOW':'0','DB_STATEMENT_TIMEOUT_MS':'50'}):
            pool=build_database_engine()
        try:
            with pool.connect() as conn:
                before=conn.execute(text('SELECT pg_backend_pid()')).scalar_one()
                conn.execute(text("SELECT set_config('app.tenant_id','probe',true)"))
                try:conn.execute(text('SELECT pg_sleep(0.3)'))
                except DBAPIError as exc:assert exc.orig.pgcode=='57014'
                else:raise AssertionError('Timeout not enforced')
            with pool.connect() as conn:
                assert conn.execute(text("SELECT current_setting('app.tenant_id',true)")).scalar_one()in('',None)
                assert conn.execute(text('SHOW statement_timeout')).scalar_one()=='50ms'
                after=conn.execute(text('SELECT pg_backend_pid()')).scalar_one()
            assert before==after
        finally:pool.dispose()
        with engine.connect() as connection:
            assert connection.execute(text('SHOW statement_timeout')).scalar_one()=='20s'
        return {'sqlstate':'57014','same_backend_reused':True,'tenant_reset':True,'runtime_timeout':'20s','runtime_pool_size':engine.pool.size(),'max_overflow':0}
    def provenance():
        for value in ('TEST','LEGACY','LIVE'):
            _,session,case=fixture(provenance=value)
            with use_tenant(fixtures['tenants'][0]),SessionLocal() as db:
                assert db.get(m.CaseRow,case.case_id).provenance==value
                try:
                    db.execute(text("UPDATE cases SET provenance=:new WHERE case_id=:id"),{'new':'LIVE' if value!='LIVE' else 'TEST','id':case.case_id})
                    db.commit()
                except DBAPIError as exc:assert exc.orig.pgcode=='P0001';db.rollback()
                else:raise AssertionError('Raw provenance mutation accepted')
            if value=='TEST':
                with use_tenant(fixtures['tenants'][0]),SessionLocal() as db:
                    enqueue(db,tenant_id=fixtures['tenants'][0],key=uuid.uuid4().hex,kind='email',payload={'case_id':case.case_id,'to':'never@example.invalid'})
                    db.commit()
                    assert db.execute(select(func.count()).select_from(m.OutboxRow).where(m.OutboxRow.payload_json['case_id'].as_string()==case.case_id)).scalar_one()==0
        return {'persisted_scopes':['TEST','LIVE','LEGACY'],'raw_updates':'denied','TEST_notification':'not enqueued'}
    def deterministic_graph(inputs):
        tenant=inputs['tenant_id']
        docs=TenantRetriever().retrieve('returns packaging',metadata_filter={'tenant_id':tenant})
        return {**inputs,'messages':list(inputs.get('messages')or[])+[AIMessage(content='Returns require original packaging within thirty days.')],
            'intent':'policy_query','intent_type':'knowledge','citations':[d.metadata['citation']for d in docs],
            'retrieved_docs':docs,'needs_escalation':False,'escalated':False}
    def journeys():
        import gateway.main as gateway
        from controlplane import turns
        from runtime.chat_command import ChatCommand
        # Only graph/model decision is doubled; normal runtime, API, DB and retrieval execute.
        with patch.object(gateway.support_runtime,'graph_invoker',deterministic_graph):
            headers=merchant();tenant=fixtures['tenants'][0]
            saved=call('PUT','/v1/desk/settings',headers,{'brand_name':'Synthetic Phase2B','website_url':'https://example.invalid','support_email':'support@example.invalid'})
            assert saved.status_code==200
            created=call('POST','/v1/knowledge/text',headers,{'title':'Returns','category':'returns','text':'1. Returns require original packaging within thirty days and a receipt.'})
            assert created.status_code==200
            fixtures['document']=created.json()
            start=call('POST','/v1/desk/test/sessions',headers)
            assert start.status_code==200
            sid=start.json()['session_id']
            before=call('GET','/v1/desk/dashboard',headers).json()['total_live_conversations']
            test=call('POST',f'/v1/desk/test/sessions/{sid}/messages',headers,{'message':'What is the returns policy?'})
            assert test.status_code==200
            tcid=test.json()['case_id']
            evidence=call('GET',f'/v1/desk/test/sessions/{sid}/evidence',headers)
            assert evidence.status_code==200
            setup=call('PUT','/v1/desk/setup',headers,{'accept_test':True,'skip_installation':True})
            assert setup.status_code==200 and setup.json()['completed']
            active=call('POST','/v1/desk/activation',headers,{'enabled':True})
            assert active.status_code==200 and not active.json()['financial_actions_enabled'] and not active.json()['order_checks_enabled']
            shopper=call('POST',f'/w/{tenant}/session',body={'customer_ref':'ignored-client-reference'})
            assert shopper.status_code==200
            customer={'Authorization':'Session '+shopper.json()['session_id']}
            answer=call('POST','/v1/chat',customer,{'message':'What is your returns policy?'})
            assert answer.status_code==200
            cid=answer.json()['case_id']
            handoff=call('POST',f'/v1/customer/cases/{cid}/handoff',customer,{'email':'synthetic@example.invalid','order_number':'SYNTH-001'})
            assert handoff.status_code==200
            assert call('POST',f'/v1/desk/cases/{cid}/action',headers,{'action':'claim'}).status_code==200
            reply=call('POST',f'/v1/desk/cases/{cid}/reply',{**headers,'Idempotency-Key':'journey-reply'},{'body':'Synthetic operator reply.'})
            assert reply.status_code==200 and reply.json()['email_status']=='queued'
            history=call('GET',f'/v1/customer/cases/{cid}/messages',customer)
            assert history.status_code==200 and any(row['text']=='Synthetic operator reply.'for row in history.json()['items'])
            assert call('POST',f'/v1/desk/cases/{cid}/action',headers,{'action':'resolve'}).status_code==200
            assert call('POST',f'/v1/desk/test/sessions/{sid}/reset',headers).status_code==200
            assert call('POST',f'/v1/desk/test/sessions/{sid}/messages',headers,{'message':'again'}).status_code==404
            inbox=call('GET','/v1/desk/cases',headers).json()['items']
            assert tcid not in [row['id']for row in inbox]
            assert call('GET',f'/v1/customer/cases/{tcid}/messages',customer).status_code==404
            assert call('GET','/v1/desk/dashboard',headers).json()['total_live_conversations']==before+1
            fixtures['shopper_case']=(customer,cid)
            report['response_fixtures']={'setup':setup.json(),'activation':active.json(),'test_evidence':evidence.json(),'shopper_response':{'answer_delivery':answer.json().get('answer_delivery'),'disposition':answer.json().get('disposition')},'operator_reply':{k:v for k,v in reply.json().items()if k!='message_id'}}
        return {'A':'profile/knowledge/Test/setup/activation PASS','B':'shopper/chat/handoff/takeover/reply/history/resolve PASS','D':'Test evidence/reset/live isolation PASS','evidence_count':len(evidence.json()['items'])}
    def knowledge():
        from tests.platform.test_launch_integration import pdf
        tenant=fixtures['tenants'][0];headers=merchant();first=fixtures['document'];doc=first['document_id']
        with use_tenant(tenant):
            assert TenantRetriever().retrieve('returns packaging',metadata_filter={'tenant_id':tenant})
        replaced=call('PUT',f'/v1/knowledge/{doc}/text',headers,{'title':'Updated','category':'returns','text':'1. Returns require inspection and packaging within fourteen days.','expected_revision':1})
        assert replaced.status_code==200
        active=replaced.json()['active_version_id']
        # Invalid searchable-PDF replacement is an actual parser failure, not a model double.
        failed=call('PUT',f'/v1/knowledge/{doc}/pdf',headers,files={'file':('broken.pdf',b'%PDF-broken','application/pdf')},data={'expected_revision':'2'})
        assert failed.status_code==400
        after=call('GET',f'/v1/knowledge/{doc}/active',headers).json()
        assert after['active_version_id']==active and after['revision']==2
        with use_tenant(tenant):
            found=TenantRetriever().retrieve('returns inspection',metadata_filter={'tenant_id':tenant})
            assert found and all(row.metadata['knowledge_snapshot']==active for row in found)
        restored=call('POST',f'/v1/knowledge/{doc}/restore',headers,{'version_id':first['id'],'expected_revision':2})
        assert restored.status_code==200 and restored.json()['active_version_id']==first['id']
        with use_tenant(tenant):
            found=TenantRetriever().retrieve('returns packaging',metadata_filter={'tenant_id':tenant})
            assert found and all(row.metadata['knowledge_snapshot']==first['id']for row in found)
            pdf_policy=store_pdf(tenant,'synthetic-shipping.pdf',pdf('1. Synthetic shipping takes seven business days.'))
            assert TenantRetriever().retrieve('shipping business',metadata_filter={'tenant_id':tenant})
        assert call('GET',f'/v1/knowledge/{doc}/versions',merchant(1)).status_code==404
        return {'C':'replacement/failed PDF retains active/restore/active-only retrieval PASS','searchable_pdf':'PASS','cross_tenant_versions':'404'}
    def concurrency():
        tenant=fixtures['tenants'][0];headers=merchant()
        auth,session,case=fixture();customer={'Authorization':'Session '+auth.id};cid=case.case_id
        def handoff(i):return call('POST',f'/v1/customer/cases/{cid}/handoff',customer,{'email':'race@example.invalid'})
        sent=parallel(handoff)
        assert [r.status_code for r in sent]==[200,200]and sent[0].json()['id']==sent[1].json()['id']
        other_auth,other_session,other_case=fixture()
        conflicting=parallel(lambda i:call('POST',f'/v1/customer/cases/{other_case.case_id}/handoff',{'Authorization':'Session '+other_auth.id},{'email':f'conflict{i}@example.invalid'}))
        assert sorted(r.status_code for r in conflicting)==[200,409]
        reply_headers={**headers,'Idempotency-Key':'race-reply'}
        replies=parallel(lambda _:call('POST',f'/v1/desk/cases/{cid}/reply',reply_headers,{'body':'Saved once'}))
        assert all(r.status_code==200 for r in replies)
        assert call('POST',f'/v1/desk/cases/{cid}/reply',reply_headers,{'body':'different'}).status_code==409
        with use_tenant(tenant),SessionLocal()as db:
            assert db.scalar(select(func.count()).select_from(m.MessageRow).where(m.MessageRow.case_id==cid,m.MessageRow.role=='operator'))==1
            assert db.scalar(select(func.count()).select_from(m.ChatReceiptRow).where(m.ChatReceiptRow.tenant_id==tenant,m.ChatReceiptRow.session_id==cid))==1
            assert db.scalar(select(func.count()).select_from(m.OutboxRow).where(m.OutboxRow.dedup_key=='operator-reply:'+str(replies[0].json()['message_id'])))==1
            baseline_outbox_ids=set(db.execute(select(m.OutboxRow.id).where(m.OutboxRow.payload_json['case_id'].as_string()==cid)).scalars())
        def fail_enqueue(*args,**kwargs):
            enqueue(*args,**kwargs)
            raise RuntimeError('synthetic pre-commit failure')
        retry_headers={**headers,'Idempotency-Key':'rollback-reply'}
        with patch('controlplane.outbox.enqueue',fail_enqueue):
            response=TestClient(app,base_url='https://resolv-staging.invalid',raise_server_exceptions=False).post(f'/v1/desk/cases/{cid}/reply',headers=retry_headers,json={'body':'Rollback me'})
            assert response.status_code==500
        with use_tenant(tenant),SessionLocal()as db:
            assert db.scalar(select(func.count()).select_from(m.MessageRow).where(m.MessageRow.case_id==cid,m.MessageRow.role=='operator'))==1
            assert db.scalar(select(func.count()).select_from(m.ChatReceiptRow).where(m.ChatReceiptRow.session_id==cid,m.ChatReceiptRow.tenant_id==tenant))==1
            assert set(db.execute(select(m.OutboxRow.id).where(m.OutboxRow.payload_json['case_id'].as_string()==cid)).scalars())==baseline_outbox_ids
        assert call('POST',f'/v1/desk/cases/{cid}/reply',retry_headers,{'body':'Rollback me'}).status_code==200
        intake=parallel(lambda _:call('POST','/v1/desk/order-check-requests',headers))
        assert all(r.status_code==200 for r in intake)and intake[0].json()['id']==intake[1].json()['id']
        assert not intake[0].json()['enabled']
        with use_tenant(tenant),SessionLocal()as db:
            assert db.scalar(select(func.count()).select_from(m.IntakeRequestRow).where(m.IntakeRequestRow.tenant_id==tenant,m.IntakeRequestRow.kind=='order_checks_pending'))==1
        from controlplane.quota import consume_chat,_day
        with use_tenant(tenant),SessionLocal()as db:
            row=db.execute(select(m.DailyUsageRow).where(m.DailyUsageRow.tenant_id==tenant,m.DailyUsageRow.day==_day())).scalar_one_or_none()
            if row is None:row=m.DailyUsageRow(tenant_id=tenant,day=_day(),requests=1);db.add(row)
            else:row.requests=1
            db.commit()
        with patch.dict(os.environ,{'DAILY_REQUEST_CAP':'2'}):
            def quota(_):
                with use_tenant(tenant):return consume_chat(tenant)
            assert sum(parallel(quota))==1
        with use_tenant(tenant),SessionLocal()as db:
            assert db.scalar(select(m.DailyUsageRow.requests).where(m.DailyUsageRow.tenant_id==tenant,m.DailyUsageRow.day==_day()))==2
            for _ in range(4):db.add(m.EvidenceFileRow(id=uuid.uuid4().hex,tenant_id=tenant,case_id=cid,filename='synthetic',media_type='image/png',content=b'synthetic'))
            db.commit()
        def upload(_):
            return TestClient(app,base_url='https://resolv-staging.invalid').post(f'/v1/customer/cases/{cid}/evidence',headers=customer,files={'file':('fixture.png',b'\x89PNG\r\n\x1a\nsynthetic','image/png')})
        assert sorted(r.status_code for r in parallel(upload))==[200,400]
        from workflows.approvals import _decide,ApprovalError
        task_id=uuid.uuid4().hex
        with use_tenant(tenant),SessionLocal()as db:
            assert db.scalar(select(func.count()).select_from(m.EvidenceFileRow).where(m.EvidenceFileRow.case_id==cid))==5
            db.add(m.HumanTaskRow(id=task_id,tenant_id=tenant,case_id=cid,task_type='refund_approval',status='pending',payload_json={}))
            db.commit()
        def decision(i):
            with use_tenant(tenant):
                try:_decide(SessionLocal,task_id,status='approved'if i else'rejected',actor_id='synthetic',note='test');return 200
                except ApprovalError as exc:return exc.status_code
        assert sorted(parallel(decision))==[200,409]
        with use_tenant(tenant):first=store_text(tenant,'Race','returns','1. Returns are accepted with original packaging within thirty days.')
        replaced=parallel(lambda i:call('PUT',f"/v1/knowledge/{first['document_id']}/text",headers,{'title':'Race','category':'returns','text':f'1. Returns require inspection of original packaging number {i}.','expected_revision':1}))
        assert sorted(r.status_code for r in replaced)==[200,409]
        with use_tenant(tenant),SessionLocal()as db:
            assert db.get(m.KnowledgeDocumentRow,first['document_id']).revision==2
            assert db.scalar(select(func.count()).select_from(m.KnowledgeVersionRow).where(m.KnowledgeVersionRow.document_id==first['document_id']))==2
            task=db.get(m.HumanTaskRow,task_id)
            assert task.status in{'approved','rejected'}and task.decided_at and task.decided_by=='synthetic'
        return {'handoff':'one id','reply':'one message/receipt/outbox, payload conflict409','rollback':'no partial message/receipt; retry succeeds','F_order_intake':'one pending row, disabled','quota':'last slot consumed once','evidence':'four to five,200/400','approval':'200/409','replacement':'200/409,revision2','concurrency':2}
    def workflow_identity():
        from gateway.routers.customer import _digest
        from workflows.engine import WorkflowEngine
        from workflows.context import WorkflowContext
        tenant=fixtures['tenants'][0]
        auth,session,case=fixture()
        customer={'Authorization':'Session '+auth.id};challenge=uuid.uuid4().hex
        with use_tenant(tenant),SessionLocal()as db:
            db.add(m.VerificationChallengeRow(id=challenge,tenant_id=tenant,session_id=auth.id,case_id=case.case_id,order_id='SYNTH-001',code_hash=_digest(challenge,'123456'),expires_at=datetime.utcnow()+timedelta(minutes=10)))
            db.commit()
        assert call('POST',f'/v1/customer/verification/{challenge}',customer,{'code':'123456'}).json()['verified']
        class MockTools:
            calls=0
            def get(self,name):
                if name!='shopify_get_order':raise AssertionError('Unexpected workflow tool')
                def get_order(params):
                    self.calls+=1
                    return {'status':'success','data':{'order_id':'SYNTH-001','status':'delivered'}}
                return get_order
        tools=MockTools()
        with use_tenant(tenant),SessionLocal() as db:
            brand=db.get(m.PlatformTenantRow,tenant)
            config=dict(brand.config_json or {})
            config['automations']={'order_status':True}
            brand.config_json=config
            db.commit()
        with use_tenant(tenant),provenance_scope('LIVE'):
            result=WorkflowEngine(tool_registry=tools,sleeper=lambda _:None).start('order_status',WorkflowContext(tenant_id=tenant,case_id=case.case_id,customer_id=auth.customer_ref,auth_level='verified',tools_mode='mock',slots={'order_id':'SYNTH-001'}))
            assert result.status=='succeeded'and tools.calls==1
            with SessionLocal()as db:
                runrow=db.get(m.WorkflowRunRow,result.run_id)
                assert runrow.provenance=='LIVE'and runrow.status=='succeeded'
        with use_tenant(tenant),SessionLocal() as db:
            brand=db.get(m.PlatformTenantRow,tenant)
            config=dict(brand.config_json or {})
            config['automations']={'order_status':False}
            brand.config_json=config
            db.commit()
        return {'E':'persisted synthetic verification challenge confirmed; mocked read-only order workflow succeeded','email':'not sent','provider':'double, one call'}
    def worker():
        import controlplane.worker as worker_module
        from controlplane import outbox
        from controlplane.settings import validate_environment
        validate_environment();ensure_schema()
        # Startup, heartbeat and tenant scan are real. Delivery is deliberately held.
        seen=[]
        with patch('sys.argv',['worker','--once']),patch.object(worker_module,'drain',lambda tenant:seen.append(tenant)):
            worker_module.main()
            deadline=time.monotonic()+10
            while time.monotonic()<deadline:
                with SessionLocal() as db:
                    if db.scalar(select(func.count()).select_from(m.WorkerHeartbeatRow))>0:break
                time.sleep(.2)
        with SessionLocal()as db:
            assert db.scalar(select(func.count()).select_from(m.WorkerHeartbeatRow))>0
        with engine.connect()as connection:
            connections=connection.execute(text("SELECT count(*) FROM pg_stat_activity WHERE usename='resolv_app'")).scalar_one()
            maximum=connection.execute(text('SHOW max_connections')).scalar_one()
        return {'startup':'production validation/schema/heartbeat/tenant scan PASS','delivery':'held by explicit test double','application_connections_observed':connections,'database_max_connections':maximum,'runtime_pool':2,'overflow':0}
    def forbidden(*args,**kwargs):raise RuntimeError('External model/provider IO forbidden in staging qualification')
    if args.catalog_only:
        try:
            check('read_only_security_catalog',lambda:security_catalog(False))
            report['status']='CATALOG PASS; APPLICATION NOT EXECUTED'
        finally:
            checkpoint()
            engine.dispose()
        return
    try:
        with ExitStack() as stack:
            stack.enter_context(patch('langchain_openai.ChatOpenAI.invoke',forbidden))
            stack.enter_context(patch('langchain_ollama.ChatOllama.invoke',forbidden))
            stack.enter_context(patch('requests.sessions.Session.request',forbidden))
            stack.enter_context(patch('smtplib.SMTP',forbidden))
            stack.enter_context(TestClient(app,base_url='https://resolv-staging.invalid'))
            check('restricted_role_schema_data_api_security',security_catalog)
            if not resumed:
                check('synthetic_fixture_seed',seed)
            if args.component_smoke:
                assert call('PUT','/v1/desk/settings',merchant(),{'brand_name':'Synthetic component fixture'}).status_code==200
                check('concurrency_and_journey_F',concurrency)
                check('verified_workflow_journey_E',workflow_identity)
                report['status']='COMPONENT SMOKE PASS'
                checkpoint()
                print('Component smoke evidence:',output,flush=True)
                return
            if not resumed:
                check('tenant_and_parent_isolation',isolation)
                check('pool_timeout_reset',pool_deadline)
                check('provenance_raw_sql',provenance)
                check('api_journeys_A_B_D',journeys)
                check('knowledge_journey_C',knowledge)
            check('concurrency_and_journey_F',concurrency)
            check('verified_workflow_journey_E',workflow_identity)
            check('worker_startup_connection_budget',worker)
        report['status']='PASS'
    except Exception as exc:
        report['status']='FAIL'
        import traceback
        report['failure_locations']=[{'file':Path(frame.filename).name,'line':frame.lineno,'function':frame.name}for frame in traceback.extract_tb(exc.__traceback__)]
        print('Qualification FAIL:',type(exc).__name__,flush=True)
    finally:
        checkpoint()
        engine.dispose()
    print('Evidence:',str(output),flush=True)
    raise SystemExit(report['status']!='PASS')


if __name__=='__main__':main()
