"""Guarded real-storage performance matrix; deterministic AI and no provider IO."""
from __future__ import annotations
import argparse, json, os, time, uuid, sys, statistics, math, hashlib, resource
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline-code',action='store_true')
    p.add_argument('--phase4a-code',action='store_true')
    p.add_argument('--evidence-phase',choices=['phase4a','phase4b'],default='phase4a')
    p.add_argument('--concurrency-repeats',type=int,default=2)
    p.add_argument('--population',type=int,default=0)
    p.add_argument('--history-messages',type=int,default=0)
    p.add_argument('--cold-pool',action='store_true')
    p.add_argument('--actual-graph',action='store_true')
    p.add_argument('--target',choices=['sqlite','local','staging'],required=True)
    p.add_argument('--label',required=True)
    p.add_argument('--simulated-model-wait',type=float,default=0.0)
    p.add_argument('--samples',type=int,default=2,help='Warm repetitions after one first-use sample')
    p.add_argument('--project-ref');p.add_argument('--authorize-synthetic-writes',action='store_true')
    p.add_argument('--application-mode',choices=['development','production'],default='production');p.add_argument('--operations',default='all');p.add_argument('--concurrency',default='')
    args=p.parse_args()
    if not args.authorize_synthetic_writes or not 1<=args.samples<=20:p.error('Explicit bounded synthetic authorization required')
    if not __import__('re').fullmatch('[a-zA-Z0-9_-]{1,60}',args.label):p.error('Invalid evidence label')
    baseline_loader=None
    if args.baseline_code:
        from evaluation.profile_baseline import install
        baseline_loader=install()
    if args.phase4a_code:
        assert not args.baseline_code
        from evaluation.profile_baseline import install_phase4a
        baseline_loader=install_phase4a()
    from evaluation.supabase_stage import PROJECT,environment
    if args.target=='staging' and args.project_ref!=PROJECT:p.error('Pinned project required')
    assert 1<=args.concurrency_repeats<=10 and 0<=args.population<=500 and 0<=args.history_messages<=2000
    OUT=Path('docs/backend-release/evidence')/args.evidence_phase/args.label
    if OUT.exists():p.error('Evidence destination exists; choose a new label')
    OUT.mkdir(parents=True);private=Path('artifacts/backend-release/phase4a');private.mkdir(exist_ok=True)
    import faulthandler
    trace=(private/(args.label+'-stacks.log')).open('w')
    faulthandler.dump_traceback_later(90,repeat=True,file=trace)
    if args.target=='staging':values=environment('resolv_app')
    else:
        from cryptography.fernet import Fernet
        values=dict(APP_ENV='development',TOOLS_MODE='mock',LIVE_REFUNDS_ENABLED='0',KNOWLEDGE_EMBEDDINGS='none',OPENAI_API_KEY='unconfigured',PINECONE_API_KEY='',LANGCHAIN_TRACING_V2='false',LLM_PROVIDER='openai',SUPERVISOR_MODEL='gpt-4o-mini',PLANNER_MODEL='gpt-4o-mini',QA_MODEL='gpt-4o-mini',PUBLIC_APP_URL='https://resolv-staging.invalid',OPS_SESSION_SECRET=uuid.uuid4().hex+uuid.uuid4().hex,CREDENTIAL_ENCRYPTION_KEYS=Fernet.generate_key().decode(),DB_POOL_SIZE='2',DB_MAX_OVERFLOW='0',DB_POOL_TIMEOUT_SECONDS='10',DB_STATEMENT_TIMEOUT_MS='20000')
        values['DATABASE_URL']='sqlite:///'+str((private/(args.label+'.db')).resolve())if args.target=='sqlite'else'postgresql+psycopg2://d2c_test_app:integration-test-only@127.0.0.1:55432/d2c_test'
    effective_url=values['DATABASE_URL']
    if args.target!='staging':values['APP_ENV']=args.application_mode
    values.setdefault('SHOPIFY_API_VERSION','2026-07')
    os.environ.update(values);os.environ.pop('MIGRATION_DATABASE_URL',None)
    if args.target=='local':os.environ['DATABASE_URL']='sqlite:///:memory:'
    # Import all application modules before the benchmark. A baseline process keeps
    # its loaded code even while later source changes are developed independently.
    from sqlalchemy import select,text
    from db.session import SessionLocal,engine,init_db,ensure_schema
    from db import models as m
    if args.target=='local':
        from sqlalchemy import create_engine
        import db.session as session_module
        from db.session import build_database_engine
        with patch.dict(os.environ,{'APP_ENV':'development'}):engine=build_database_engine(effective_url)
        SessionLocal.configure(bind=engine);session_module.engine=engine;os.environ['DATABASE_URL']=effective_url
    if args.target=='sqlite':init_db()
    elif args.target=='staging':ensure_schema()
    from identity.accounts import signup
    from identity.security_sessions import issue
    from controlplane.tenant_context import use_tenant
    from controlplane.provenance import provenance_scope
    from identity.session import create_customer_session
    from memory.service import MemoryService
    from controlplane.knowledge import store_text
    from rag.managed import TenantRetriever
    from gateway.main import app,support_runtime
    from fastapi.testclient import TestClient
    from langchain_core.messages import AIMessage
    from security.browser import csrf
    from observability.runtime_profile import instrument,measure,span
    import identity.security_sessions as security_sessions,identity.session as identity_session,controlplane.http as principal_http
    import config.loaders as config_loaders,controlplane.quota as quota,controlplane.profile as profiles
    import controlplane.provenance as provenance,interactions.service as interactions
    import fastapi.routing as routing
    from starlette.responses import JSONResponse as ProfileJSONResponse
    run='p3a_profile4_'+uuid.uuid4().hex[:10]
    account=signup(run+'@example.invalid','synthetic-profile-password');tenant=account['tenant_id']
    with SessionLocal()as db:actor=db.scalar(select(m.OwnerAccountRow.id).where(m.OwnerAccountRow.tenant_id==tenant))
    owner=issue('owner',actor,tenant);proof={'Origin':values['PUBLIC_APP_URL'],'X-CSRF-Token':csrf(owner)}
    corpus='1. Return and refund policy: Returns are accepted in original packaging within thirty days.'
    with use_tenant(tenant):store_text(tenant,'Returns','returns',corpus)
    mem=MemoryService()
    def fixture_case(human=False):
        with use_tenant(tenant):
            auth=create_customer_session(tenant,run+'_'+uuid.uuid4().hex)
            session=mem.create_session(auth.customer_ref,tenant)
            case=mem.create_case(session.session_id,auth.customer_ref,tenant)
            if human:
                with SessionLocal()as db:
                    db.add(m.OperatorCaseRow(id=case.case_id,tenant_id=tenant,human_owned=True,assigned_to='synthetic_operator'))
                    db.commit()
            return auth,case
    existing,existing_case=fixture_case();policy,policy_case=fixture_case();follow,follow_case=fixture_case();human,human_case=fixture_case(True);handoff,handoff_case=fixture_case()
    for _ in range(args.population):
        _,pop_case=fixture_case()
        with use_tenant(tenant):
            pop_session=mem.get_session(pop_case.session_id)
            for j in range(8):mem.append_message(pop_session,'user' if j%2==0 else 'assistant','Synthetic history '+str(j))
    if args.history_messages:
        with use_tenant(tenant):
            for history_case in [existing_case,policy_case,follow_case]:
                history_session=mem.get_session(history_case.session_id)
                for j in range(args.history_messages):mem.append_message(history_session,'user'if j%2==0 else'assistant','Synthetic bounded history '+str(j))
    # Same minimum corpus/case workload on all three engines. Account and session
    # generation happen outside requests and are not mistaken for chat latency.
    fresh=[]
    with use_tenant(tenant):
        for i in range(args.samples+2):fresh.append(create_customer_session(tenant,run+'_new_'+str(i)))
    client=TestClient(app,base_url='https://resolv-staging.invalid',client=('198.18.'+str(int(uuid.uuid4().hex[:2],16))+'.'+str(int(uuid.uuid4().hex[:2],16)),50000));owner_headers={'Cookie':'d2c_owner='+owner}
    graph_pool=[]
    def graph(inputs):
        with span('ai.deterministic_graph'):
            assert 0<=args.simulated_model_wait<=1
            before=engine.pool.checkedout()
            if args.simulated_model_wait:
                with span('ai.simulated_wait'):time.sleep(args.simulated_model_wait)
            graph_pool.append({'checked_out_during_graph_boundary':before,'simulated_wait_seconds':args.simulated_model_wait})
            docs=TenantRetriever().retrieve('returns packaging',metadata_filter={'tenant_id':tenant})
            return {**inputs,'messages':list(inputs.get('messages')or[])+[AIMessage(content='Returns are accepted within thirty days in original packaging.')],'intent':'policy_query','intent_type':'knowledge','citations':[d.metadata['citation']for d in docs],'retrieved_docs':docs,'needs_escalation':False,'escalated':False}
    model_double_calls=[]
    def model_double(*call_args,**kwargs):
        prompt=call_args[1] if len(call_args)>1 else kwargs.get('input','')
        content=prompt.to_string() if hasattr(prompt,'to_string') else str(prompt)
        with span('model.deterministic_double'):
            if 'CLASSIFICATION RULES' in content:
                kind='supervisor';answer=json.dumps({'intent':'policy_query','intent_type':'knowledge','risk':'low','needs_escalation':False,'is_continuation':False,'affirmation_of':None,'confidence':0.95})
            elif 'retrieval reranker' in content:
                kind='reranker';answer='[0]'
            else:kind='qa';answer='Returns are accepted within thirty days in original packaging.'
            model_double_calls.append(kind)
            return AIMessage(content=answer)
    def forbidden(*a,**kw):raise RuntimeError('External model/provider/mail IO prohibited')
    chat_clients={}
    def chat(auth,message):
        # Independent synthetic shoppers have distinct peers; real rate limits
        # remain enabled, including the per-session twenty-turn window.
        if auth.id not in chat_clients:
            peer=hashlib.sha256(auth.id.encode()).digest()
            chat_clients[auth.id]=TestClient(app,base_url='https://resolv-staging.invalid',client=('198.18.'+str(peer[0])+'.'+str(peer[1]),50000))
        return chat_clients[auth.id].post('/v1/chat',headers={'Authorization':'Session '+auth.id},json={'message':message})
    def retrieve():
        with use_tenant(tenant):return TenantRetriever().retrieve('returns packaging',metadata_filter={'tenant_id':tenant})
    operations={
      'authentication':lambda i:client.get('/v1/auth/session',headers=owner_headers),
      'new_conversation':lambda i:chat(fresh[i],'What is the return policy?'),
      'existing_conversation':lambda i:chat(existing,'Tell me the return policy again.'),
      'policy_question':lambda i:chat(policy,'What is the return policy?'),
      'multi_turn_followup':lambda i:chat(follow,'Does original packaging matter?'),
      'human_owned':lambda i:chat(human,'Can a person help me?'),
      'handoff':lambda i:client.post('/v1/customer/cases/'+handoff_case.case_id+'/handoff',headers={'Authorization':'Session '+handoff.id},json={'email':'synthetic-contact@example.invalid'}),
      'merchant_test':None,
      'dashboard':lambda i:client.get('/v1/desk/dashboard',headers=owner_headers),
      'inbox':lambda i:client.get('/v1/desk/cases',headers=owner_headers),
      'knowledge_retrieval':lambda i:retrieve(),
    }
    selected=list(operations)if args.operations=='all'else args.operations.split(',')
    assert set(selected)<=set(operations)
    functions=[(security_sessions,'lookup','auth.session_lookup'),(identity_session,'load_customer_session','auth.customer_lookup'),(principal_http,'session_principal','auth.principal'),(config_loaders,'load_tenant_config','tenant.configuration'),(quota,'consume_chat','quota.consume'),(profiles,'profile','tenant.profile'),(profiles,'setup','tenant.setup'),(provenance,'assign_provenance','persistence.provenance'),(TenantRetriever,'retrieve','knowledge.retrieve'),(routing,'serialize_response','http.serialize'),(ProfileJSONResponse,'render','http.json_render')]
    if not baseline_loader:
        from runtime.turn import TurnExecution
        from runtime.admission import AdmissionController
        functions.extend([(TurnExecution,'hydrate','turn.context_hydration'),(TurnExecution,'fence','turn.fence'),(TurnExecution,'begin_finalization','turn.begin_finalization'),(TurnExecution,'finish','turn.persistence'),(TurnExecution,'close','turn.cleanup'),(AdmissionController,'acquire','turn.queue_wait')])
    for name in ['get_or_create_session','get_or_create_case','get_session','get_case','create_session','create_case','save_session','save_case','append_message','to_state_context','_load_messages','_case_from_row']:
        functions.append((MemoryService,name,'memory.'+name))
    report={'cold_connection_pool':args.cold_pool,'application_mode':values['APP_ENV'],'target':args.target,'label':args.label,'run_id':run,'synthetic':True,'project_ref':PROJECT if args.target=='staging'else None,'AI':('actual compiled graph with deterministic model-method responses' if args.actual_graph else 'deterministic graph double; real authorized SQL/retrieval/persistence'),'tools':'no actual provider/mail/model calls','pool_size':2 if args.target!='sqlite'else engine.pool.size(),'max_overflow':0 if args.target!='sqlite'else engine.pool._max_overflow,'samples':[],'summary':{},'population':args.population,'history_messages_per_measured_conversation':args.history_messages,'concurrency_repeats':args.concurrency_repeats,'corpus_sha256':hashlib.sha256(corpus.encode()).hexdigest(),'actual_compiled_graph':args.actual_graph,'model_double_calls':model_double_calls,'graph_pool_observations':graph_pool,'qualification_limits':['First-use is not empty server/OS/TLS cache; startup and fixture insertion precede requests','Warm samples share a process and use bounded growing history','Small sample P95 is descriptive order statistic only; no reliable P99','Process CPU/RSS includes profiler/ASGI and concurrent process work','Approximate interactions do not isolate network packets or server-only time']}
    if args.target!='sqlite':
        with engine.connect()as c:
            row=c.execute(text('SELECT current_user,current_database(),version()')).one();report['database']={'role':row[0],'name':row[1],'version':row[2].split(',')[0]}
    from subprocess import check_output
    report['git_head']=check_output(['git','rev-parse','HEAD'],text=True).strip()
    report['source_hashes']={n:hashlib.sha256(Path(n).read_bytes()).hexdigest()for n in ['gateway/main.py','memory/service.py','identity/security_sessions.py','identity/session.py','controlplane/http.py','rag/managed.py','controlplane/inbox.py','controlplane/inbox_projection.py','gateway/routers/desk.py','identity/request_auth.py','config/loaders.py','config/tenant_contract.py','interactions/service.py','db/session.py','runtime/chat_service.py','runtime/chat_command.py','runtime/turn.py','runtime/admission.py','runtime/support_runtime.py','orchestration/escalation_policy.py','orchestration/graph.py','common/llm.py','workflows/lease.py','workflows/engine.py','workflows/tools.py']}
    report['runtime_code_mode']='accepted-phase4a' if args.phase4a_code else 'accepted-checkpoint' if baseline_loader else 'optimized-working-tree'
    if baseline_loader:report['source_hashes'].update(baseline_loader.hashes)
    def save(): (OUT/'benchmark.json').write_text(json.dumps(report,indent=2)+'\n')
    def invoke(name,index,phase='warm',fn=None):
        with measure()as stats:
            try:
                value=(fn or operations[name])(index)
                status=getattr(value,'status_code',200)
                if status!=200:raise AssertionError('Unexpected HTTP status '+str(status))
                if isinstance(value,list):assert value
                if name=='human_owned':assert value.json().get('disposition')=='human_owned'
                if name in {'new_conversation','existing_conversation','policy_question','multi_turn_followup','merchant_test','concurrent_policy'}:
                    assert value.json().get('response')=='Returns are accepted within thirty days in original packaging.'
                    assert not value.json().get('error')
                stats['status']='PASS';stats['http_status']=status
            except Exception as exc:
                stats['status']='FAIL';stats['exception']=type(exc).__name__
                stats['http_status']=getattr(value,'status_code',None)if 'value'in locals()else None
        stats.update(operation=name,phase=phase,index=index,rss_max_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        return stats
    with ExitStack()as changes:
        if args.actual_graph:
            original_graph=support_runtime.graph_invoker
            def actual(inputs):
                with span('orchestration.compiled_graph'):return original_graph(inputs)
            changes.enter_context(patch.object(support_runtime,'graph_invoker',actual))
        else:changes.enter_context(patch.object(support_runtime,'graph_invoker',graph))
        for target in ['requests.sessions.Session.request','smtplib.SMTP','langchain_openai.ChatOpenAI.invoke','langchain_ollama.ChatOllama.invoke','langchain_openai.OpenAIEmbeddings.embed_query','langchain_openai.OpenAIEmbeddings.embed_documents']:changes.enter_context(patch(target,model_double if args.actual_graph and target in {'langchain_openai.ChatOpenAI.invoke','langchain_ollama.ChatOllama.invoke'} else forbidden))
        if 'merchant_test'in selected:
            response=client.post('/v1/desk/test/sessions',headers={**owner_headers,**proof});assert response.status_code==200;test_id=response.json()['session_id']
            operations['merchant_test']=lambda i:client.post('/v1/desk/test/sessions/'+test_id+'/messages',headers={**owner_headers,**proof},json={'message':'What is the return policy?'})
        # Enter listeners once; ContextVars scope each request even under concurrency.
        if args.cold_pool:engine.dispose()
        with instrument(engine,functions):
            for name in selected:
                for i in range(args.samples+1):
                    stats=invoke(name,i,'first_use'if i==0 else'warm');report['samples'].append(stats);save()
                    print(name,i,stats['status'],round(stats['wall_seconds'],3),stats['statements'],stats['transactions'],flush=True)
                    if stats['status']!='PASS':
                        report['status']='FAIL';save()
                        raise RuntimeError('Benchmark request failed; inspect sanitized sample metadata')
            conc=[int(n)for n in args.concurrency.split(',')if n]
            assert all(n in [1,2,4,8]for n in conc)
            if args.target=='staging':assert all(n<=2 for n in conc),'Staging concurrency limited to2'
            report['concurrency']=[]
            # Independent persisted conversations, same pool budget. This does not
            # characterize same-case races, which remain separate security tests.
            for n in conc:
                fixtures=[fixture_case()[0]for _ in range(n*args.concurrency_repeats)]
                start=time.perf_counter()
                def one(i):return invoke('concurrent_policy',i,'concurrent',lambda _:chat(fixtures[i],'What is the return policy?'))
                with ThreadPoolExecutor(max_workers=n)as pool:rows=list(pool.map(one,range(len(fixtures))))
                wall=time.perf_counter()-start;report['samples'].extend(rows);report['concurrency'].append({'concurrency':n,'requests':len(rows),'wall_seconds':wall,'successful_requests_per_second':sum(r['status']=='PASS'for r in rows)/wall,'errors':sum(r['status']!='PASS'for r in rows),'samples':rows});save();print('concurrency',n,'complete',flush=True)
    for name in selected:
        rows=[r for r in report['samples']if r['operation']==name and r['phase']=='warm'];times=sorted(r['wall_seconds']for r in rows)
        report['summary'][name]={'warm_samples':len(rows),'first_use_seconds':next(r['wall_seconds']for r in report['samples']if r['operation']==name and r['phase']=='first_use'),'p50_seconds':statistics.median(times),'p95_seconds':times[math.ceil(.95*len(times))-1],'max_seconds':max(times),'mean_seconds':statistics.mean(times),'error_rate':sum(r['status']!='PASS'for r in rows)/len(rows),'mean_sql_statements':statistics.mean(r['statements']for r in rows),'mean_transactions':statistics.mean(r['transactions']for r in rows),'mean_checkouts':statistics.mean(r['checkouts']for r in rows)}
    report['status']='PARTIAL' if any(row['status']!='PASS'for row in report['samples'])else'PASS';save();faulthandler.cancel_dump_traceback_later();trace.close();client.close();[c.close()for c in chat_clients.values()];engine.dispose();print('Benchmark matrix',report['status'],args.label,flush=True)
    if report['status']!='PASS':raise RuntimeError('Benchmark includes failed or overloaded requests; retained in evidence')


if __name__=='__main__':main()
