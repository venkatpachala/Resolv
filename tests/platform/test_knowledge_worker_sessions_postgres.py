"""Prepared C2 N0-N7 gates. Never executes from normal collection/offline runs."""
import os

import pytest

pytestmark=pytest.mark.skipif(os.getenv('C2_NATIVE_ENABLE')!='1',
                            reason='New isolated C2 provisioning/native execution not authorized')


@pytest.fixture(autouse=True)
def native_stage(request):
    stage=os.environ.get('C2_NATIVE_STAGE')
    if stage not in tuple('N'+str(n) for n in range(8)):
        pytest.fail('Explicit C2_NATIVE_STAGE=N0..N7 required')
    if not request.node.originalname.lower().startswith('test_'+stage.lower()+'_'):
        pytest.skip('Different explicit C2 stage')
    from evaluation.c2_native_support import native_inputs
    native_inputs()


@pytest.fixture
def ctx():
    from evaluation.c2_native_support import native_inputs,load_private,profile_target,require,digest
    control,review=native_inputs()
    profiles=load_private(os.environ['C2_PROFILES_FILE'])
    require(profiles['receipt']==control and digest(profiles)==review['profiles_sha256'])
    targets=[profile_target(value,control) for value in profiles['targets']]
    require(len(targets)==8 and len({t.login_name for t in targets})==8)
    secrets=load_private(os.environ['C2_SECRETS_FILE'],maximum=16384)
    require(set(secrets)=={t.credential.reference_id for t in targets})
    return NativeContext(targets,secrets,review)


class Capability:
    def __init__(self,value): self._value=value
    def reveal_for_connection(self): return self._value
    def __repr__(self): return '<private C2 capability>'


class Authority:
    def __init__(self,target): self.target=target
    def reviewed_target(self): return self.target


class NativeContext:
    def __init__(self,targets,secrets,review):
        self.targets=targets;self._secrets=secrets;self.review=review
        self.backends=[];self.commits=0;self.rollbacks=0;self.opens=0;self.sqlstates=[];self.transaction_timeout_seen=False
    def resolve(self,ref): return Capability(self._secrets[ref.reference_id])
    def target(self,database,suffix='a1'):
        return next(t for t in self.targets if t.home_database==database and t.login_name.endswith('_'+suffix))
    def connect(self,target,wrong_password=False):
        import psycopg2
        password=self._secrets[target.credential.reference_id]
        if wrong_password: password+='-deliberately-invalid'
        return psycopg2.connect(host='127.0.0.1',hostaddr='127.0.0.1',port=55433,
            dbname=target.home_database,user=target.login_name,password=password,
            passfile='/dev/null',sslmode='disable',gssencmode='disable',require_auth='scram-sha-256',
            connect_timeout=1,application_name='c2-native-direct')
    def factory(self,target,fault=None):
        from db.knowledge_worker_session import WorkerSessionFactory
        import psycopg2
        def connect(**kwargs):
            self.opens+=1
            raw=psycopg2.connect(**kwargs); self.backends.append((target.home_database,raw.get_backend_pid()))
            return TrackedConnection(raw,self,fault)
        return WorkerSessionFactory(Authority(target),self,approved_profiles=(target.profile,),_connector=connect)


class TrackedConnection:
    def __init__(self,raw,ctx,fault):self.raw,self.ctx,self.fault=raw,ctx,fault
    def get_transaction_status(self):return self.raw.get_transaction_status()
    def set_session(self,**kwargs):return self.raw.set_session(**kwargs)
    def cursor(self,**kwargs):return FaultCursor(self.raw.cursor(**kwargs),self)
    def rollback(self):self.ctx.rollbacks+=1;return self.raw.rollback()
    def close(self):return self.raw.close()
    def commit(self):self.ctx.commits+=1;raise AssertionError('Adapter COMMIT attempt')


class FaultCursor:
    def __init__(self,raw,parent):self.raw,self.parent=raw,parent
    @property
    def itersize(self):return self.raw.itersize
    @itersize.setter
    def itersize(self,value):self.raw.itersize=value
    def execute(self,sql,params):
        import time
        parent=self.parent
        if sql.lstrip().split()[0].upper() in ('COMMIT','END'):
            parent.ctx.commits+=1;raise AssertionError('Adapter SQL COMMIT attempt')
        if 'FROM public.' in sql and parent.fault:
            fault=parent.fault;parent.fault=None
            try:
                if fault=='statement':
                    with parent.raw.cursor() as c:c.execute('SELECT pg_sleep(3)')
                elif fault=='transaction':time.sleep(6)
                elif fault=='network':
                    import socket
                    fd=os.dup(parent.raw.fileno())
                    with socket.socket(fileno=fd) as sock:sock.shutdown(socket.SHUT_RDWR)
            except Exception as e:
                parent.ctx.sqlstates.append(getattr(e,'pgcode',None))
                parent.ctx.transaction_timeout_seen |= (getattr(e,'pgcode',None)=='25P04' or 'terminating connection due to transaction timeout' in str(e))
                raise
        try:return self.raw.execute(sql,params)
        except Exception as e:
            parent.ctx.sqlstates.append(getattr(e,'pgcode',None))
            parent.ctx.transaction_timeout_seen |= (getattr(e,'pgcode',None)=='25P04' or 'terminating connection due to transaction timeout' in str(e))
            raise
    def fetchmany(self,count):return self.raw.fetchmany(count)
    def fetchone(self):return self.raw.fetchone()
    def close(self):return self.raw.close()


DBS=('resolv_be02_m3_fresh','resolv_be02_m3_upgrade')
TABLES=('knowledge_documents','knowledge_versions','knowledge_snapshots','knowledge_contents',
        'knowledge_processing_jobs','knowledge_index_runs','knowledge_chunks','knowledge_embeddings',
        'knowledge_processing_requests','knowledge_processing_job_state','knowledge_processing_attempts',
        'knowledge_index_run_builds','knowledge_embedding_artifacts','knowledge_processing_budget_reservations')


@pytest.mark.parametrize('database',DBS,ids=['fresh','upgrade'])
def test_n0_prerequisites(ctx,database):
    from db.migrate import verify_schema
    from db.knowledge_worker_verification import verify_worker_security
    from evaluation.c2_native_support import owner_engine,inventory
    engine=owner_engine(database)
    try:
        verify_schema(engine,through_revision='008_knowledge_worker_security')
        with engine.connect() as conn:
            conn.exec_driver_sql('SET TRANSACTION READ ONLY')
            verify_worker_security(conn)
            assert inventory(conn)==ctx.review['inventories'][database]
            conn.rollback()
    finally:engine.dispose()


@pytest.mark.parametrize('database',DBS,ids=['fresh','upgrade'])
@pytest.mark.parametrize('suffix',['a1','b1'])
@pytest.mark.parametrize('table',TABLES)
def test_n1_projection(ctx,database,suffix,table):
    target=ctx.target(database,suffix); factory=ctx.factory(target)
    try:
        result=factory.read_metadata(table)
        assert result.rows and all(r[result.columns.index('tenant_id')]==target.tenant_id for r in result.rows)
        assert ctx.commits==0 and ctx.rollbacks==1
    finally:factory.close()


@pytest.mark.parametrize('database',DBS,ids=['fresh','upgrade'])
def test_n2_authentication_scope_and_raw_permissions(ctx,database):
    import psycopg2
    from controlplane.knowledge_processing.worker_security import WorkerContractError
    target=ctx.target(database)
    with pytest.raises(psycopg2.OperationalError) as denied:ctx.connect(target,wrong_password=True)
    assert denied.value.pgcode in (None,'28P01')
    assert 'password authentication failed for user "'+target.login_name+'"' in str(denied.value)
    from evaluation.c2_native_support import SOCKET
    with pytest.raises(psycopg2.OperationalError) as denied:
        psycopg2.connect(host=SOCKET,port=55433,dbname=database,user=target.login_name,
            password=ctx._secrets[target.credential.reference_id],sslmode='disable',connect_timeout=1)
    assert 'pg_hba.conf rejects connection' in str(denied.value)
    assert 'user "'+target.login_name+'"' in str(denied.value)
    assert 'database "'+database+'"' in str(denied.value)
    from dataclasses import replace
    for field,value in [('expected_role_oid',target.expected_role_oid+1),
                        ('binding_generation',2),('tenant_id','c2-tenant-b')]:
        t=replace(target,profile=replace(target.profile,**{field:value}),**{field:value})
        factory=ctx.factory(t)
        try:
            with pytest.raises(WorkerContractError):factory.read_metadata('knowledge_documents')
        finally:factory.close()
    unbound=ctx.factory(ctx.target(database,'unbound'))
    try:
        with pytest.raises(WorkerContractError):unbound.read_metadata('knowledge_documents')
    finally:unbound.close()
    raw=ctx.connect(target)
    try:
        with raw.cursor() as c:
            c.execute('SELECT current_user,session_user');assert c.fetchone()==(target.login_name,)*2
            c.execute("SELECT current_setting('statement_timeout'),current_setting('lock_timeout'),current_setting('transaction_timeout')")
            assert c.fetchone()==('2s','250ms','5s')
            c.execute("SELECT set_config('app.tenant_id','c2-tenant-b',true)")
            c.execute('SELECT id FROM knowledge_documents');assert c.fetchall()==[]
        raw.rollback()
        for sql in ('SELECT chunks_json FROM knowledge_contents','SELECT embedding FROM knowledge_embeddings',
                    'SELECT request_canonical FROM knowledge_processing_requests',
                    "INSERT INTO knowledge_documents (tenant_id) VALUES ('c2-tenant-a')",
                    'CREATE TABLE public.forbidden_c2(id integer)','SELECT lo_creat(-1)'):
            with pytest.raises(psycopg2.Error) as denied:
                with raw.cursor() as c:c.execute(sql)
            assert denied.value.pgcode=='42501'
            raw.rollback()
    finally:
        raw.rollback();raw.close()
    # This direct permission probe is qualification code, not an adapter commit.
    assert ctx.commits==0


@pytest.mark.parametrize('database',DBS,ids=['fresh','upgrade'])
def test_n3_actual_retrieval_bounds(ctx,database):
    from dataclasses import replace
    from controlplane.knowledge_processing.worker_security import WorkerContractError,WorkerErrorCode
    target=ctx.target(database)
    for changes,expected in [({'max_records':1},WorkerErrorCode.INCOMPLETE_RESULT),
        ({'max_row_bytes':10},WorkerErrorCode.OVERSIZED_RESULT)]:
        t=replace(target,bounds=replace(target.bounds,**changes));factory=ctx.factory(t)
        try:
            with pytest.raises(WorkerContractError) as e:factory.read_metadata('knowledge_documents')
            assert e.value.code is expected
        finally:factory.close()
    factory=ctx.factory(replace(target,bounds=replace(target.bounds,max_records=2)))
    try:
        normal=factory.read_metadata('knowledge_documents')
        assert len(normal.rows)==2 and any('ñ' in r[0] and '\"' in r[0] for r in normal.rows)
    finally:factory.close()
    ceiling=normal.encoded_bytes-1
    factory=ctx.factory(replace(target,bounds=replace(target.bounds,
        max_result_bytes=ceiling,max_row_bytes=min(ceiling,target.bounds.max_row_bytes))))
    try:
        with pytest.raises(WorkerContractError) as denied:factory.read_metadata('knowledge_documents')
        assert denied.value.code is WorkerErrorCode.OVERSIZED_RESULT
    finally:factory.close()
    assert ctx.commits==0


@pytest.mark.parametrize('database',DBS,ids=['fresh','upgrade'])
@pytest.mark.parametrize('fault',['statement','transaction','network'])
def test_n4_server_and_transport_failures(ctx,database,fault):
    from controlplane.knowledge_processing.worker_security import WorkerContractError
    factory=ctx.factory(ctx.target(database),fault)
    try:
        with pytest.raises(WorkerContractError):factory.read_metadata('knowledge_documents')
        if fault=='statement':assert '57014' in ctx.sqlstates
        if fault=='transaction':assert ctx.transaction_timeout_seen
        assert ctx.opens==1 and ctx.commits==0
    finally:factory.close()


@pytest.mark.parametrize('database',DBS,ids=['fresh','upgrade'])
def test_n4_lock_timeout(ctx,database):
    from evaluation.c2_native_support import owner_engine
    from controlplane.knowledge_processing.worker_security import WorkerContractError
    engine=owner_engine(database);factory=ctx.factory(ctx.target(database))
    try:
        with engine.connect() as owner:
            tx=owner.begin()
            try:
                owner.exec_driver_sql('LOCK TABLE knowledge_documents IN ACCESS EXCLUSIVE MODE')
                with pytest.raises(WorkerContractError):factory.read_metadata('knowledge_documents')
                assert '55P03' in ctx.sqlstates
            finally:tx.rollback()
    finally:factory.close();engine.dispose()


@pytest.mark.parametrize('database',DBS,ids=['fresh','upgrade'])
def test_n5_single_admission_and_fresh_logins(ctx,database):
    from threading import Event,Thread
    from controlplane.knowledge_processing.worker_security import WorkerContractError
    target=ctx.target(database);factory=ctx.factory(target);entered,release=Event(),Event()
    original=factory._connector
    def connect(**kwargs):
        raw=original(**kwargs);entered.set();assert release.wait(3);return raw
    factory._connector=connect;results=[]
    thread=Thread(target=lambda:results.append(factory.read_metadata('knowledge_documents')))
    thread.start()
    try:
        assert entered.wait(3)
        with pytest.raises(WorkerContractError):factory.read_metadata('knowledge_documents')
    finally:release.set();thread.join(4)
    assert not thread.is_alive() and len(results)==1
    factory._connector=original
    factory.read_metadata('knowledge_documents')
    assert ctx.opens==2 and ctx.backends[0][1]!=ctx.backends[1][1] and ctx.commits==0
    factory.close()


@pytest.mark.parametrize('database',DBS,ids=['fresh','upgrade'])
def test_n6_revocation_next_transaction(ctx,database):
    from sqlalchemy import text
    from evaluation.c2_native_support import owner_engine
    from controlplane.knowledge_processing.worker_security import WorkerContractError
    target=ctx.target(database,'a3');factory=ctx.factory(target);engine=owner_engine(database)
    try:
        assert factory.read_metadata('knowledge_documents').rows
        with engine.connect().execution_options(isolation_level='SERIALIZABLE') as owner:
            with owner.begin():
                owner.exec_driver_sql('SET LOCAL ROLE resolv_knowledge_security_owner')
                changed=owner.execute(text("UPDATE knowledge_security.worker_bindings SET state='revoked',"
                    "revoked_at=statement_timestamp(),revoked_by=SESSION_USER,revoke_reason='qualification_cleanup' "
                    "WHERE login_name=:login AND state='active'"),{'login':target.login_name})
                assert changed.rowcount==1,'One-shot new C2 revocation, never reactivates a tombstone'
        with pytest.raises(WorkerContractError):factory.read_metadata('knowledge_documents')
        assert ctx.commits==0
    finally:factory.close();engine.dispose()


@pytest.mark.parametrize('database',DBS,ids=['fresh','upgrade'])
def test_n7_backends_closed_and_inventory_preserved(ctx,database):
    import time
    from sqlalchemy import text
    from evaluation.c2_native_support import owner_engine,inventory
    factory=ctx.factory(ctx.target(database));factory.read_metadata('knowledge_documents');factory.close()
    engine=owner_engine(database)
    try:
        with engine.connect() as owner:
            owner.exec_driver_sql('SET TRANSACTION READ ONLY')
            assert inventory(owner)==ctx.review['inventories'][database]
            for _,pid in ctx.backends:
                for attempt in range(40):
                    owner.exec_driver_sql('SELECT pg_stat_clear_snapshot()')
                    count=owner.execute(text('SELECT count(*) FROM pg_stat_activity WHERE pid=:pid'),{'pid':pid}).scalar_one()
                    if count==0:break
                    time.sleep(.05)
                assert count==0
            owner.exec_driver_sql('SELECT pg_stat_clear_snapshot()')
            assert owner.execute(text("SELECT count(*) FROM pg_stat_activity WHERE usename LIKE 'resolv_m3%' AND datname=:db"),{'db':database}).scalar_one()==0
            owner.rollback()
        assert ctx.commits==0 and ctx.rollbacks==1
    finally:engine.dispose()
