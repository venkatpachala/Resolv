"""Actual NullPool + offline DBAPI doubles; never native PostgreSQL evidence."""
from dataclasses import FrozenInstanceError, replace
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Event, Thread

import pytest
from sqlalchemy.pool import NullPool

from controlplane.knowledge_processing.worker_security import (
    CredentialReference, ReviewedLocalWorkerProfile, TrustedWorkerTarget,
    WorkerResourceBounds, WorkerContractError, WorkerErrorCode,
)
from db.knowledge_worker_security import WORKER_COLUMNS
from db.knowledge_worker_session import WorkerSessionFactory, _IDENTITY, _SCOPE


IDS = tuple(f'00000000-0000-4000-8000-{n:012d}' for n in range(1, 5))


def target():
    ref = CredentialReference(IDS[0], IDS[1])
    profile = ReviewedLocalWorkerProfile(IDS[2], IDS[3], '7000000000000000001',
        'resolv_be02_m3_fresh', 'tenant-b', 'resolv_m3f_b1', 12345, 1, ref)
    return TrustedWorkerTarget(IDS[3], 'tenant-b', 'resolv_m3f_b1',
        profile.home_database, 12345, 1, ref,
        WorkerResourceBounds(10, 65536, 4096, 25, 5000, 2000, 250), profile)


class Authority:
    def __init__(self, value): self.value = value
    def reviewed_target(self): return self.value


class Resolver:
    calls = 0

    def resolve(self, reference):
        self.calls += 1
        self.reference = reference
        return self

    def reveal_for_connection(self): return 'sensitive-sentinel'


class Clock:
    now = 1_000_000_000
    def __call__(self): return self.now


class Cursor:
    def __init__(self, db, name):
        self.db, self.name, self.closed, self.index = db, name, False, 0
        self.itersize = None

    def execute(self, sql, params):
        self.sql = sql
        self.db.commands.append((sql, params))
        if self.db.execute_fault and self.db.execute_fault in sql:
            raise RuntimeError('sensitive-sentinel')
        if sql == _IDENTITY: self.data = self.db.identity
        elif sql == _SCOPE: self.data = self.db.scope
        elif sql.startswith('SELECT set_config'): self.data = [('tenant-b', '2000', '250', '5000')]
        else: self.data = self.db.rows
        if self.db.on_execute: self.db.on_execute(self)

    def fetchmany(self, count):
        assert count == 2
        return self.data[:count]

    def fetchone(self):
        self.db.fetch_count += 1
        if self.db.on_fetch: self.db.on_fetch(self)
        if self.index == len(self.data): return None
        value = self.data[self.index]
        self.index += 1
        return value

    def fetchall(self): raise AssertionError('unbounded materialization is forbidden')

    def close(self):
        self.closed = True
        if self.db.cursor_close_fault: raise RuntimeError('sensitive-sentinel')


class Connection:
    def __init__(self, t, rows=None):
        self.identity = [(t.login_name, t.login_name, t.home_database, 55433,
            'on', 'read committed', 'on', t.expected_role_oid,
            True, True, False, False, False, False, False, 2)]
        self.scope = [(t.tenant_id, t.expected_role_oid, t.binding_generation)]
        self.rows = rows if rows is not None else [wire('knowledge_documents')]
        self.commands, self.cursors = [], []
        self.fetch_count = self.rollbacks = self.closes = self.commits = 0
        self.execute_fault = self.on_execute = self.on_fetch = None
        self.cursor_close_fault = self.rollback_fault = self.close_fault = False
        self.status = 0

    def get_transaction_status(self): return self.status
    def set_session(self, **kwargs):
        assert kwargs == dict(isolation_level='READ COMMITTED', readonly=True, autocommit=False)
    def cursor(self, name=None):
        cur = Cursor(self, name); self.cursors.append(cur); return cur
    def rollback(self):
        self.rollbacks += 1
        if self.rollback_fault: raise RuntimeError('sensitive-sentinel')
    def close(self):
        self.closes += 1
        if self.close_fault: raise RuntimeError('sensitive-sentinel')
    def commit(self):
        self.commits += 1
        raise AssertionError('commit is forbidden')


def wire(table, *, tenant='tenant-b', value='value'):
    return (json.dumps([tenant if c == 'tenant_id' else value for c in WORKER_COLUMNS[table]]),)


def setup(t=None, connection=None, connector=None):
    t = t or target()
    db = connection or Connection(t)
    resolver, clock, calls = Resolver(), Clock(), []
    def connect(**kwargs):
        calls.append(kwargs)
        return connector(**kwargs) if connector else db
    factory = WorkerSessionFactory(Authority(t), resolver, approved_profiles=(t.profile,),
                                   _connector=connect, _clock=clock)
    assert calls == [] and resolver.calls == 0  # Bootstrap is inert.
    return factory, db, clock, calls, resolver


def assert_closed(db):
    assert db.rollbacks == 1 and db.closes == 1 and db.commits == 0
    assert all(c.closed for c in db.cursors)


def test_reference_uses_nullpool_scram_and_exact_target_without_secret_retention():
    factory, db, _, calls, resolver = setup()
    assert isinstance(factory._pool, NullPool)
    result = factory.read_metadata('knowledge_documents')
    assert result.columns == WORKER_COLUMNS[result.table] and len(result.rows) == 1
    assert result.rows[0][1] == 'tenant-b' and resolver.calls == 1
    assert calls[0]['host'] == calls[0]['hostaddr'] == '127.0.0.1'
    assert calls[0]['port'] == 55434 and calls[0]['require_auth'] == 'scram-sha-256'
    assert calls[0]['passfile'] == '/dev/null' and calls[0]['sslmode'] == 'disable'
    assert 'sensitive-sentinel' not in repr(factory) + repr(result) + repr(factory._pool)
    with pytest.raises(FrozenInstanceError): result.rows = ()
    assert_closed(db)


@pytest.mark.parametrize('table', tuple(WORKER_COLUMNS))
def test_only_existing_manifest_is_projected_and_queries_are_parameterized(table):
    db = Connection(target(), [wire(table)])
    factory, _, _, _, _ = setup(connection=db)
    result = factory.read_metadata(table)
    sql, params = db.commands[-1]
    assert f'FROM public."{table}" WHERE tenant_id=%s' in sql
    assert 'tenant-b' not in sql and params[-2:] == ('tenant-b', 11)
    assert 'octet_length' in sql and 'THEN NULL' in sql
    assert db.cursors[-1].itersize == 1 and db.cursors[-1].name
    assert result.columns == WORKER_COLUMNS[table]
    assert_closed(db)


@pytest.mark.parametrize('table', ['knowledge_security.worker_bindings', 'tenants',
    'knowledge_documents; DROP TABLE tenants', 'chunks_json', '', None])
def test_unknown_queries_denied_before_secret_resolution(table):
    factory, _, _, calls, resolver = setup()
    with pytest.raises(WorkerContractError): factory.read_metadata(table)
    assert calls == [] and resolver.calls == 0


@pytest.mark.parametrize('index,value', [(0,'venkat'), (1,'venkat'), (2,'postgres'),
    (3,55432), (4,'off'), (5,'repeatable read'), (6,'off'), (7,12346),
    (8,False), (9,False), (10,True), (11,True), (12,True), (13,True),
    (14,True), (15,-1)])
def test_authenticated_identity_modes_and_role_flags_fail_closed(index,value):
    factory, db, *_ = setup()
    row = list(db.identity[0]); row[index] = value; db.identity = [tuple(row)]
    with pytest.raises(WorkerContractError): factory.read_metadata('knowledge_documents')
    assert not any(sql == _SCOPE for sql,_ in db.commands)
    assert_closed(db)


@pytest.mark.parametrize('scope', [[], [('other',12345,1)], [('tenant-b',12346,1)],
    [('tenant-b',12345,2)], [('tenant-b',12345,1)]*2, [(None,None,None)]])
def test_fresh_scope_denial_never_reaches_metadata(scope):
    factory, db, *_ = setup(); db.scope = scope
    with pytest.raises(WorkerContractError): factory.read_metadata('knowledge_documents')
    assert not any('FROM public.' in sql for sql,_ in db.commands)
    assert_closed(db)


def test_new_physical_login_and_scope_on_every_read_no_cached_admission():
    t = target(); dbs = [Connection(t), Connection(t)]
    dbs[1].scope = []
    factory, _, _, calls, resolver = setup(connector=lambda **kw: dbs[len(calls)-1])
    factory.read_metadata('knowledge_documents')
    with pytest.raises(WorkerContractError): factory.read_metadata('knowledge_documents')
    assert len(calls) == resolver.calls == 2
    for db in dbs: assert_closed(db)


@pytest.mark.parametrize('rows,code', [
    ([(None,)], WorkerErrorCode.OVERSIZED_RESULT),
    ([('x'*4097,)], WorkerErrorCode.OVERSIZED_RESULT),
    ([('é'*3000,)], WorkerErrorCode.OVERSIZED_RESULT),
    ([wire('knowledge_documents',tenant='other')], WorkerErrorCode.AUTHORITY_MISMATCH),
    ([('[1,2,3]',)], WorkerErrorCode.INVALID_CONFIGURATION),
    ([wire('knowledge_documents')]*11, WorkerErrorCode.INCOMPLETE_RESULT),
])
def test_streaming_invalid_or_excess_rows_abort_without_partial_results(rows,code):
    factory, db, *_ = setup(connection=Connection(target(),rows))
    with pytest.raises(WorkerContractError) as exc: factory.read_metadata('knowledge_documents')
    assert exc.value.code is code and db.fetch_count <= 11
    assert_closed(db)


def test_result_byte_budget_stops_during_retrieval_and_empty_result_is_complete():
    t = target(); t = replace(t, bounds=replace(t.bounds,max_result_bytes=250,max_row_bytes=128))
    db = Connection(t,[wire('knowledge_documents')]*10)
    factory, _, *_ = setup(t,db)
    with pytest.raises(WorkerContractError) as exc: factory.read_metadata('knowledge_documents')
    assert exc.value.code is WorkerErrorCode.OVERSIZED_RESULT and db.fetch_count < 10
    assert_closed(db)
    f, db, *_ = setup(connection=Connection(target(),[]))
    assert f.read_metadata('knowledge_documents').rows == ()
    assert_closed(db)


@pytest.mark.parametrize('phase', [_IDENTITY,_SCOPE,'SELECT set_config','FROM public.'])
def test_query_failures_drop_driver_details_and_always_close(phase):
    factory, db, *_ = setup(); db.execute_fault = phase
    with pytest.raises(WorkerContractError) as exc: factory.read_metadata('knowledge_documents')
    assert 'sensitive-sentinel' not in str(exc.value) + repr(exc.value)
    assert exc.value.__context__ is None
    assert_closed(db)


@pytest.mark.parametrize('fault', ['cursor_close_fault','rollback_fault','close_fault'])
def test_cleanup_failure_never_returns_a_result_or_reuses_the_connection(fault):
    factory, db, _, calls, _ = setup(); setattr(db,fault,True)
    with pytest.raises(WorkerContractError) as exc: factory.read_metadata('knowledge_documents')
    assert exc.value.code is WorkerErrorCode.CONNECTION_UNUSABLE
    assert_closed(db)
    with pytest.raises(WorkerContractError): factory.read_metadata('knowledge_documents')
    assert len(calls) == 1


def test_deadline_after_fetch_and_close_during_operation_never_release_late_results():
    factory, db, clock, *_ = setup()
    db.on_fetch = lambda cur: setattr(clock,'now',clock.now+6_000_000_000)
    with pytest.raises(WorkerContractError) as exc: factory.read_metadata('knowledge_documents')
    assert exc.value.code is WorkerErrorCode.DEADLINE_EXCEEDED
    assert_closed(db)
    factory, db, *_ = setup()
    db.on_fetch = lambda cur: factory.close()
    with pytest.raises(WorkerContractError): factory.read_metadata('knowledge_documents')
    assert_closed(db)


def test_single_admission_has_no_overflow_connection_or_hidden_retry():
    factory, db, _, calls, _ = setup()
    started, release = Event(), Event()
    def hold(cursor):
        if cursor.sql == _IDENTITY:
            started.set(); assert release.wait(3)
    db.on_execute = hold
    outcomes = []
    thread = Thread(target=lambda: outcomes.append(factory.read_metadata('knowledge_documents')))
    thread.start()
    try:
        assert started.wait(3)
        with pytest.raises(WorkerContractError) as exc: factory.read_metadata('knowledge_documents')
        assert exc.value.code is WorkerErrorCode.ADMISSION_EXHAUSTED and len(calls)==1
    finally:
        release.set(); thread.join(3)
    assert not thread.is_alive() and len(outcomes)==1
    assert_closed(db)


def test_bootstrap_approval_secret_and_connect_failure_are_inert_and_redacted(monkeypatch):
    t = target()
    with pytest.raises(WorkerContractError):
        WorkerSessionFactory(Authority(t), Resolver(), approved_profiles=())
    other = replace(t.profile, expected_role_oid=12346)
    with pytest.raises(WorkerContractError):
        WorkerSessionFactory(Authority(t), Resolver(), approved_profiles=(other,))
    def bad(**kwargs): raise RuntimeError('sensitive-sentinel')
    factory, _, _, calls, _ = setup(connector=bad)
    with pytest.raises(WorkerContractError) as exc: factory.read_metadata('knowledge_documents')
    assert len(calls)==1 and 'sensitive-sentinel' not in repr(exc.value)
    assert exc.value.__context__ is None
    factory, _, _, calls, _ = setup()
    monkeypatch.setenv('PGSERVICE','sensitive-sentinel')
    with pytest.raises(WorkerContractError): factory.read_metadata('knowledge_documents')
    assert calls == []


@pytest.mark.parametrize('value', ['', None, b'not-text', 'bad\0value', 'x'*1025],
                         ids=['empty','none','bytes','nul','over-limit'])
def test_invalid_secret_never_reaches_driver(value):
    factory, _, _, calls, resolver = setup()
    resolver.reveal_for_connection = lambda: value
    with pytest.raises(WorkerContractError) as exc:
        factory.read_metadata('knowledge_documents')
    assert exc.value.code is WorkerErrorCode.SECRET_UNAVAILABLE and calls == []


def test_resolver_and_authority_exceptions_are_not_logged_or_chained(caplog):
    def bad(*args): raise RuntimeError('sensitive-sentinel')
    authority = Authority(target()); authority.reviewed_target = bad
    with pytest.raises(WorkerContractError) as exc:
        WorkerSessionFactory(authority,Resolver(),approved_profiles=(target().profile,))
    assert exc.value.__context__ is None
    factory, _, _, calls, resolver = setup(); resolver.resolve = bad
    with pytest.raises(WorkerContractError) as exc:
        factory.read_metadata('knowledge_documents')
    assert calls == [] and exc.value.code is WorkerErrorCode.SECRET_UNAVAILABLE
    assert exc.value.__context__ is None and 'sensitive-sentinel' not in caplog.text


def test_closed_factory_nonidle_connection_and_late_connect_are_denied():
    factory, _, _, calls, _ = setup(); factory.close()
    with pytest.raises(WorkerContractError): factory.read_metadata('knowledge_documents')
    assert calls == []
    factory, db, *_ = setup(); db.status = 2
    with pytest.raises(WorkerContractError): factory.read_metadata('knowledge_documents')
    assert db.commands == []
    assert_closed(db)
    clock = Clock(); t = target(); db = Connection(t)
    def late(**kwargs): clock.now += 6_000_000_000; return db
    factory = WorkerSessionFactory(Authority(t),Resolver(),approved_profiles=(t.profile,),
                                   _connector=late,_clock=clock)
    with pytest.raises(WorkerContractError) as exc: factory.read_metadata('knowledge_documents')
    assert exc.value.code is WorkerErrorCode.DEADLINE_EXCEEDED
    assert_closed(db)


def test_adapter_import_never_loads_application_engine_or_opens_a_socket():
    root=Path(__file__).resolve().parents[2]
    script=r'''
import sys
def audit(event,args):
    if event.startswith('socket.') or event in ('subprocess.Popen','os.system'):
        raise AssertionError('external operation')
sys.addaudithook(audit)
from db.knowledge_worker_session import WorkerSessionFactory
assert 'db.session' not in sys.modules and 'db.models' not in sys.modules
assert 'psycopg2' not in sys.modules
print('inert adapter import')
'''
    result=subprocess.run([sys.executable,'-c',script],cwd=root,
        env={'PATH':os.defpath,'PYTHONPATH':str(root),'PYTHONDONTWRITEBYTECODE':'1'},
        capture_output=True,text=True,timeout=20)
    assert result.returncode==0,result.stderr
    assert result.stdout.strip()=='inert adapter import'
