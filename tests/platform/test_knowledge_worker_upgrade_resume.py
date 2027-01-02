"""Offline upgrade admission regressions. No PostgreSQL or sudo execution."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
import ast
import json

import pytest
from sqlalchemy import String
from sqlalchemy.dialects.postgresql import dialect, DOUBLE_PRECISION

from db import migrate
from tests import knowledge_worker_upgrade as upgrade
from tests import knowledge_worker_pg_preflight as preflight
from tests.platform.test_knowledge_worker_native_policies import A, B


def evidence():
    names=set(upgrade.expected_tables())
    return dict(database=upgrade.UPGRADE_DATABASE,port='55433',system_identifier=upgrade.CLUSTER_ID,
        read_only='on',backend_proof=True,migration_lock=True,ledger=list(migrate.VERSIONS[:6]),
        schemas=['public'],security_objects=[],counts=dict.fromkeys(names,0),catalog=[],
        relations=[['public',name,'r'] for name in sorted(names|{'schema_migrations'})],
        locked_tables=sorted(names|{'schema_migrations'}))


def test_admits_only_expected_empty006_inventory():
    assert len(upgrade.expected_tables())==49
    upgrade.validate_resume_evidence(evidence())


@pytest.mark.parametrize('fault', ['missing-field','fresh-db','old-port','wrong-cluster','read-write',
    'backend','advisory-lock','table-lock','unknown-revision','007','008','missing-revision','reordered-ledger',
    'tenant-a-row','tenant-b-row','unscoped-row','bool-count','missing-count','extra-count',
    'private-schema','other-schema','worker-function','worker-policy','007-sidecar','008-registry',
    'extra-table','missing-table','view'])
def test_admin_evidence_refuses_unsafe_resume(fault):
    report=evidence()
    if fault=='missing-field':report.pop('catalog')
    if fault=='fresh-db':report['database']='resolv_be02_m3_fresh'
    if fault=='old-port':report['port']='55432'
    if fault=='wrong-cluster':report['system_identifier']='123'
    if fault=='read-write':report['read_only']='off'
    if fault=='backend':report['backend_proof']=False
    if fault=='advisory-lock':report['migration_lock']=False
    if fault=='table-lock':report['locked_tables'].remove('knowledge_versions')
    if fault=='unknown-revision':report['ledger'][-1]='006_other'
    if fault in ('007','008'):report['ledger']=list(migrate.VERSIONS[:int(fault)])
    if fault=='missing-revision':report['ledger'].pop(2)
    if fault=='reordered-ledger':report['ledger'].reverse()
    if fault in ('tenant-a-row','tenant-b-row','unscoped-row'):report['counts']['knowledge_documents']=1
    if fault=='bool-count':report['counts']['knowledge_documents']=False
    if fault=='missing-count':report['counts'].pop('knowledge_documents')
    if fault=='extra-count':report['counts']['unexpected']=0
    if fault=='private-schema':report['schemas'].append('knowledge_security')
    if fault=='other-schema':report['schemas'].append('unexpected')
    if fault in ('worker-function','worker-policy'):report['security_objects']=[fault]
    if fault in ('007-sidecar','008-registry','extra-table'):
        report['relations'].append(['public',{'007-sidecar':'knowledge_processing_attempts',
            '008-registry':'worker_bindings','extra-table':'unexpected'}[fault],'r'])
    if fault=='missing-table':report['relations'].pop()
    if fault=='view':report['relations'].append(['public','unexpected','v'])
    with pytest.raises(RuntimeError):upgrade.validate_resume_evidence(report)


@pytest.mark.parametrize('position,value', [(0,'postgres'),(1,'postgres'),(2,'resolv_be02_m3_fresh'),
    (3,'55432'),(4,True),(5,True),(6,'repeatable read')])
def test_wrong_authenticated_migration_identity_refused(position,value):
    identity=['venkat','venkat',upgrade.UPGRADE_DATABASE,'55433',False,False,'read committed']
    identity[position]=value
    with pytest.raises(RuntimeError,match='identity'):upgrade.validate_identity(identity)


@pytest.mark.parametrize('stage', ['upgrade-resume','upgrade-fixture'])
@pytest.mark.parametrize('fault', [None,'live-flag','ack','stage','pin','opt-in','expired','apply'])
def test_resume_needs_explicit_stage_and_fresh_attestation(monkeypatch,stage,fault):
    values={'BE02_M3B_PG':'1','BE02_M3B_APPLY':'1','M3B_OPERATOR_ACK':'1','M3B_STAGE':stage,
        'M3B_CLUSTER_ID':upgrade.CLUSTER_ID,'M3B_UPGRADE_RESUME':'1','M3B_UPGRADE_FIXTURE_REGRESSIONS':'1'}
    for key,value in values.items():monkeypatch.setenv(key,value)
    def load():
        if fault=='expired':raise RuntimeError('expired administrative evidence')
        return {}
    monkeypatch.setattr(preflight,'load_attestation',load)
    if fault=='live-flag':monkeypatch.setenv('BE02_M3B_PG','0')
    if fault=='ack':monkeypatch.setenv('M3B_OPERATOR_ACK','0')
    if fault=='stage':monkeypatch.setenv('M3B_STAGE','migration')
    if fault=='pin':monkeypatch.setenv('M3B_CLUSTER_ID','123')
    if fault=='opt-in':monkeypatch.delenv('M3B_UPGRADE_RESUME' if stage=='upgrade-resume' else 'M3B_UPGRADE_FIXTURE_REGRESSIONS')
    if fault=='apply':monkeypatch.setenv('BE02_M3B_APPLY','0')
    if fault is None or (fault=='apply' and stage=='upgrade-fixture'):upgrade.require_upgrade_authorization(stage)
    else:
        with pytest.raises(RuntimeError):upgrade.require_upgrade_authorization(stage)


def fake_schema(monkeypatch, fault=None):
    conn=MagicMock();conn.dialect=dialect()
    models=upgrade.expected_tables()
    inspector=MagicMock()
    inspector.get_table_names.return_value=sorted(set(models)|{'schema_migrations'})
    inspector.get_view_names.return_value=[]
    inspector.get_materialized_view_names.return_value=[]
    def columns(name,**kwargs):
        rows=[dict(name=c.name,type=c.type,nullable=c.nullable) for c in models[name].columns]
        if name=='interactions':
            for row in rows:
                if str(row['type'])=='FLOAT':row['type']=DOUBLE_PRECISION()
        if name=='knowledge_documents':
            if fault=='missing-column':rows.pop()
            if fault=='extra-column':rows.append(dict(name='unexpected',type=String(),nullable=True))
            if fault=='reordered-columns':rows.reverse()
            if fault=='type':rows[0]['type']=String(128)
            if fault=='nullable':rows[0]['nullable']=True
        return rows
    inspector.get_columns.side_effect=columns
    inspector.get_pk_constraint.side_effect=lambda name,**k:dict(constrained_columns=([] if fault=='pk' and name=='knowledge_documents'
        else list(models[name].primary_key.columns.keys())))
    def fks(name,**kwargs):
        result=[]
        for fk in models[name].foreign_key_constraints:
            elements=list(fk.elements)
            result.append(dict(constrained_columns=list(fk.column_keys),referred_schema=elements[0].column.table.schema,
                referred_table=elements[0].column.table.name,referred_columns=[e.column.name for e in elements],
                options={key:getattr(fk,key) for key in ('onupdate','ondelete','match','deferrable','initially')}))
        if fault=='fk' and name=='knowledge_versions':result.pop()
        return result
    inspector.get_foreign_keys.side_effect=fks
    if fault=='table':inspector.get_table_names.return_value.append('knowledge_processing_attempts')
    if fault=='view':inspector.get_view_names.return_value=['unexpected']
    function=[upgrade._document_function_body(),False,None,'venkat','plpgsql']
    if fault=='function-body':function[0]+=' RETURN NULL;'
    if fault=='definer':function[1]=True
    if fault=='function-setting':function[2]=['row_security=off']
    if fault=='function-owner':function[3]='postgres'
    triggers=[(name,21,'O',True,True,True,0,True) for name in ('knowledge_documents','knowledge_versions')]
    if fault=='trigger':triggers.pop()
    conn.exec_driver_sql.side_effect=[SimpleNamespace(one=lambda:tuple(function)),SimpleNamespace(all=lambda:triggers)]
    def execute(statement,params):
        if 'relrowsecurity' in str(statement):
            return SimpleNamespace(one=lambda:(fault!='enable',fault!='force','venkat'))
        return SimpleNamespace(all=lambda:[('d2c_tenant_'+params['name'],'PERMISSIVE',['public'],'ALL',
            'true' if fault=='policy' else A,B)])
    conn.execute.side_effect=execute
    monkeypatch.setattr(upgrade,'inspect',lambda _:inspector)
    verification=MagicMock()
    monkeypatch.setattr(migrate,'verify_schema',verification)
    return conn,verification


@pytest.mark.parametrize('fault', [None,'table','view','missing-column','extra-column','reordered-columns',
    'type','nullable','pk','fk','function-body','definer','function-setting','function-owner','trigger','enable','force','policy'])
def test_006_schema_and_historical_security_drift_fail_closed(monkeypatch,fault):
    conn,verify=fake_schema(monkeypatch,fault)
    if fault is None:upgrade.verify_revision006_schema(conn)
    else:
        with pytest.raises(RuntimeError):upgrade.verify_revision006_schema(conn)
    assert verify.call_args.kwargs=={'through_revision':upgrade.REVISION}


def test_lock_precedes_schema_verification_and_admin_counts(monkeypatch):
    order=[]
    conn=SimpleNamespace(exec_driver_sql=lambda sql:order.append(('lock',sql)))
    monkeypatch.setattr(upgrade,'verify_revision006_schema',lambda _:order.append(('verify',None)))
    def snapshot(_):
        order.append(('admin',None))
        return evidence()
    monkeypatch.setattr(upgrade,'administrative_snapshot',snapshot)
    assert upgrade.admit_empty006(conn)==evidence()
    assert [kind for kind,_ in order]==['lock','verify','admin','verify']
    assert 'SHARE ROW EXCLUSIVE MODE' in order[0][1]
    assert 'public."schema_migrations"' in order[0][1]


def test_administrative_counts_are_pinned_read_only_and_unscoped(monkeypatch):
    monkeypatch.setenv('M3B_STAGE','upgrade-resume')
    monkeypatch.setattr(upgrade,'require_upgrade_authorization',lambda _:None)
    conn=MagicMock();conn.exec_driver_sql.return_value.one.return_value=(123,'m3q_'+'a'*32)
    commands=[]
    def run(command,**kwargs):
        commands.append((command,kwargs))
        return SimpleNamespace(returncode=0,stdout=json.dumps(evidence()))
    monkeypatch.setattr(upgrade.subprocess,'run',run)
    upgrade.administrative_snapshot(conn)
    command,kwargs=commands[0]
    assert command[command.index('-d')+1]==upgrade.UPGRADE_DATABASE
    assert command[command.index('-p')+1]=='55433'
    sql=command[-1]
    assert 'BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY' in sql
    assert sql.rstrip().endswith('ROLLBACK;') and 'COMMIT' not in sql
    assert upgrade.CLUSTER_ID in sql and 'pg_catalog.pg_control_system()' in sql
    assert 'app.tenant_id' not in sql and "current_user<>'postgres'" in sql
    assert 'ShareRowExclusiveLock' in sql and 'objid=20261224' in sql
    assert all('count(*) AS n FROM public."'+name+'"' in sql for name in upgrade.expected_tables())
    assert kwargs['timeout']==45


def test_serialization_uses_same_backend_and_releases_on_exception(monkeypatch):
    monkeypatch.setattr(upgrade,'require_upgrade_authorization',lambda _:None)
    calls=[]
    conn=MagicMock()
    def execute(sql):
        calls.append(sql)
        if 'current_user' in sql:
            return SimpleNamespace(one=lambda:('venkat','venkat',upgrade.UPGRADE_DATABASE,'55433',False,False,'read committed'))
        return SimpleNamespace(scalar_one=lambda:True)
    conn.exec_driver_sql.side_effect=execute
    engine=MagicMock();engine.connect.return_value.__enter__.return_value=conn
    with pytest.raises(ValueError,match='fixture failure'):
        with upgrade.serialized_upgrade(engine,'upgrade-resume') as locked:
            assert locked.conn is conn
            with locked.connect() as same:assert same is conn
            raise ValueError('fixture failure')
    assert 'pg_advisory_lock(20261224)' in calls[1]
    assert 'pg_advisory_unlock(20261224)' in calls[-1]
    conn.commit.assert_called_once()  # lock-only transaction
    assert conn.rollback.call_count>=3


def test_private_evidence_requires_external_owner_only_destination(monkeypatch,tmp_path):
    directory=tmp_path/'evidence'
    monkeypatch.setenv('M3B_UPGRADE_EVIDENCE_DIR',str(directory))
    path=upgrade.save_evidence('offline',test=True)
    assert path.stat().st_mode & 0o777==0o600
    assert directory.stat().st_mode & 0o777==0o700
    directory.chmod(0o755)
    with pytest.raises(RuntimeError,match='owner-only'):upgrade.save_evidence('offline')
    monkeypatch.setenv('M3B_UPGRADE_EVIDENCE_DIR',str(Path(upgrade.__file__).resolve().parents[1]))
    with pytest.raises(RuntimeError,match='outside Git'):upgrade.save_evidence('offline')


@pytest.mark.parametrize('commit_kind', ['sqlalchemy','raw','end','prepare'])
def test_rollback_envelope_blocks_commits(commit_kind):
    from sqlalchemy import create_engine
    engine=create_engine('sqlite:///:memory:')
    try:
        with engine.connect() as conn:
            tx=conn.begin()
            with upgrade.forbid_commit(conn) as attempts:
                try:
                    with pytest.raises(RuntimeError,match='prohibits COMMIT'):
                        if commit_kind=='sqlalchemy':conn.commit()
                        else:conn.exec_driver_sql({'raw':'COMMIT','end':'END','prepare':"PREPARE TRANSACTION 'forbidden'"}[commit_kind])
                finally:tx.rollback()
                assert attempts==['commit']
    finally:engine.dispose()


def test_resume_admission_failure_prevents_seeding_or_migration(monkeypatch):
    from tests.platform import test_knowledge_worker_security_postgres as gates
    from tests.platform import test_knowledge_processing_migration as fixtures
    engine=MagicMock()
    def deny(_):raise RuntimeError('admission refused')
    monkeypatch.setattr(upgrade,'admit_empty006',deny)
    seed=MagicMock();migration=MagicMock()
    monkeypatch.setattr(fixtures,'seed_legacy',seed)
    monkeypatch.setattr(migrate,'apply_migrations',migration)
    with pytest.raises(RuntimeError,match='admission refused'):
        gates.qualify_populated_upgrade(engine,monkeypatch,resume=True)
    seed.assert_not_called()
    migration.assert_not_called()


def test_normal_gate_and_fresh_gate_remain_separate_from_resume():
    from tests.platform import test_knowledge_worker_security_postgres as gates
    # The baseline fresh gate is byte-for-byte preserved; only the shared
    # populated flow gets an explicit keyword-only resume parameter.
    import inspect
    tree=ast.parse(inspect.getsource(gates.test_02_populated_007_upgrade_preservation_and_rollback))
    call=next(n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)
              and n.func.id=='qualify_populated_upgrade')
    assert not call.keywords
    assert preflight.stage_for('test_02_populated_007_upgrade_preservation_and_rollback')=='migration'
    assert preflight.stage_for('test_03_resume_empty_006_populated_upgrade')=='upgrade-resume'
    assert preflight.stage_for('test_04_rollback_only_upgrade_fixture_integrity')=='upgrade-fixture'


def test_fixture_flushes_while_each_tenant_context_is_active(monkeypatch):
    from tests.platform import test_knowledge_worker_security_postgres as gates
    from tests.platform import test_knowledge_processing_migration as fixtures
    from tests.platform import test_knowledge_processing_postgres as snapshots
    operations=[]
    conn=MagicMock()
    conn.exec_driver_sql.side_effect=lambda sql:operations.append(sql)
    conn.execute.return_value.scalar_one.return_value=7
    engine=MagicMock()
    engine.begin.return_value.__enter__.return_value=conn
    engine.connect.return_value.__enter__.return_value=conn
    monkeypatch.setattr(fixtures,'seed_legacy',lambda c,t:operations.append(t))
    monkeypatch.setattr(snapshots,'legacy_snapshot',lambda c,t:{'tenant':t})
    monkeypatch.setattr(gates,'legacy_runtime_permissions',lambda _:('preserved',))
    monkeypatch.setattr(gates,'assert_migration_authority_removed',lambda _:None)
    monkeypatch.setattr(gates,'inspect',lambda _:SimpleNamespace(get_table_names=lambda:[]))
    monkeypatch.setattr(migrate,'verify_schema',lambda *a,**k:None)
    normal=migrate.migration_steps()
    def apply(*args,**kwargs):
        if migrate.migration_steps()!=normal:raise RuntimeError('008 upgrade rollback')
    monkeypatch.setattr(migrate,'apply_migrations',apply)
    gates.qualify_populated_upgrade(engine,monkeypatch)
    assert operations==['m3-tenant-a','SET CONSTRAINTS ALL IMMEDIATE','SET CONSTRAINTS ALL DEFERRED',
                        'm3-tenant-b','SET CONSTRAINTS ALL IMMEDIATE','SET CONSTRAINTS ALL DEFERRED']
