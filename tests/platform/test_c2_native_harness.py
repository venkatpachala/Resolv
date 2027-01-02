"""Offline guards/inertness. No provisioning, sudo or native database execution."""
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from evaluation import c2_native_support as support
from evaluation.c2_operator import roles_sql,namespace_command
from controlplane.knowledge_processing.worker_security import WorkerContractError
from tests.platform.test_knowledge_worker_sessions import setup,target


def namespaced_target():
    t=target()
    p=replace(t.profile,transport='namespace-loopback-tcp-scram',port=55433,
              namespace_name='resolv_c2',namespace_device=4,namespace_inode=100,
              host_namespace_device=4,host_namespace_inode=99)
    return replace(t,profile=p)


def test_namespace_local_profile_is_explicit_not_a_changed_default():
    assert target().profile.port==55434
    assert namespaced_target().profile.port==55433
    for field,value in [('namespace_name','other'),('namespace_inode',None),
                        ('namespace_device',True),('host_namespace_inode',100)]:
        with pytest.raises(WorkerContractError):
            replace(namespaced_target().profile,**{field:value})


@pytest.mark.parametrize('current,named,uid,missing',[(99,100,0,False),(100,101,0,False),
    (100,100,1000,False),(100,100,0,True)])
def test_wrong_namespace_fails_before_secret_or_driver(current,named,uid,missing):
    factory,_,_,calls,resolver=setup(namespaced_target())
    def stat(path):
        if missing:raise FileNotFoundError
        return SimpleNamespace(st_dev=4,st_ino=current if path=='/proc/self/ns/net' else named,st_uid=uid)
    with patch('db.knowledge_worker_session.os.stat',stat):
        with pytest.raises(WorkerContractError):factory.read_metadata('knowledge_documents')
    assert calls==[] and resolver.calls==0


def test_namespace_local_double_uses_no_proxy_and_no_privileged_catalog():
    factory,db,_,calls,_=setup(namespaced_target())
    with patch('db.knowledge_worker_session.os.stat',lambda p:SimpleNamespace(st_dev=4,st_ino=100,st_uid=0)):
        assert factory.read_metadata('knowledge_documents').rows
    assert calls[0]['port']==55433
    assert all('pg_control' not in sql for sql,_ in db.commands)


def test_roles_start_disabled_and_do_not_install_role_setting_overrides():
    sql=';'.join(roles_sql())
    assert sql.count('CREATE ROLE resolv_m3')==18
    assert 'CREATE ROLE resolv_m3f_a1 NOLOGIN' in sql
    assert 'SET statement_timeout' not in sql and '2099' not in sql
    assert 'WITH INHERIT TRUE,SET FALSE,ADMIN FALSE' in sql
    command=namespace_command('venkat',['python','-m','evaluation.c2_native_client'])
    assert command[:4]==['/usr/sbin/ip','netns','exec','resolv_c2']
    assert 'venkat' in command and '55434' not in command


@pytest.mark.parametrize('text', ['{"x":1,"x":2}', '{"a":{"x":1,"\\u0078":2}}',
                                  '{"a":NaN}'])
def test_private_configuration_rejects_duplicate_and_nonfinite_json(tmp_path,text):
    p=tmp_path/'review.json';p.write_text(text);p.chmod(0o600)
    with pytest.raises(RuntimeError):support.load_private(p)


def test_private_files_reject_permissions_symlink_size_and_overwrite(tmp_path):
    p=tmp_path/'review.json';p.write_text('{}');p.chmod(0o644)
    with pytest.raises(RuntimeError):support.load_private(p)
    p.chmod(0o600)
    with pytest.raises(RuntimeError):support.load_private(p,maximum=1)
    alias=tmp_path/'alias';alias.symlink_to(p)
    with pytest.raises(OSError):support.load_private(alias)
    with pytest.raises(FileExistsError):support.write_private(p,{})


def test_native_gate_requires_all_explicit_evidence_before_receipt_io(monkeypatch):
    monkeypatch.delenv('C2_NATIVE_ENABLE',raising=False)
    monkeypatch.setattr(support,'receipt',lambda:pytest.fail('must not read namespace/receipt'))
    with pytest.raises(RuntimeError):support.native_inputs()
    monkeypatch.setenv('C2_NATIVE_ENABLE','1');monkeypatch.setenv('C2_NATIVE_ACK','wrong')
    with pytest.raises(RuntimeError):support.native_inputs()


def test_inventory_compares_every_definition_not_just_named_presence():
    a={'checks':[['ck',"CHECK (n>0)",True]],'indexes':[['idx','WHERE state=queued']]}
    b=json.loads(json.dumps(a));b['checks'][0][1]='CHECK (true)'
    assert support.digest(a)!=support.digest(b)
    b=json.loads(json.dumps(a));b['indexes'].append(['unexpected'])
    assert support.digest(a)!=support.digest(b)


@pytest.mark.parametrize('collision', ['namespace','paths'])
def test_provisioning_collision_aborts_before_any_mutating_command(monkeypatch,collision):
    from evaluation import c2_operator as operator
    monkeypatch.setattr(operator,'preflight',lambda:dict(tools={'ip':'/usr/sbin/ip'},
        vector_control_present=True,posix_acl_library='libacl.so.1',postgres_version='18.7',namespace_collision=collision=='namespace',
        path_collisions=['existing'] if collision=='paths' else []))
    monkeypatch.setattr(operator,'run',lambda *a,**kw:pytest.fail('mutation after collision'))
    with pytest.raises(RuntimeError):operator.create()


def test_worktree_is_not_a_privileged_operator_capsule():
    from evaluation.c2_operator import capsule_guard
    with pytest.raises(RuntimeError):capsule_guard()


@pytest.mark.parametrize('uid,effective,permitted,allowed',[(1000,0,0,True),
    (0,0,0,False),(1000,1,0,False),(1000,0,1,False)])
def test_clients_drop_root_and_namespace_capabilities(monkeypatch,uid,effective,permitted,allowed):
    monkeypatch.setattr(support.pwd,'getpwnam',lambda name:SimpleNamespace(pw_uid=1000))
    monkeypatch.setattr(support.os,'getuid',lambda:uid)
    monkeypatch.setattr(support.os,'geteuid',lambda:uid)
    monkeypatch.setattr(support.Path,'read_text',lambda self:f'CapEff:\t{effective:x}\nCapPrm:\t{permitted:x}\n')
    if allowed:support.require_client_identity()
    else:
        with pytest.raises(RuntimeError):support.require_client_identity()


def test_capsule_export_reads_committed_allowlist_and_declares_generated_init(tmp_path,monkeypatch):
    from evaluation import prepare_c2_native_capsule as exporter
    calls=[]
    def git(args,**kwargs):
        calls.append(args)
        return 'a'*40+'\n' if args[1]=='rev-parse' else b'# reviewed fixture\n'
    monkeypatch.setattr(exporter.subprocess,'check_output',git)
    path=tmp_path/'capsule'
    assert exporter.export('reviewed',path)=='a'*40
    manifest=json.loads((path/'capsule.json').read_text())
    assert set(manifest['files'])==set(exporter.FILES)|{'evaluation/__init__.py'}
    assert manifest['generated_files']==['evaluation/__init__.py']
    assert all(args[:2] in (['git','rev-parse'],['git','show']) for args in calls)
    with pytest.raises(FileExistsError):exporter.export('reviewed',path)


def test_imports_and_enabled_native_collection_have_no_external_effects():
    root=Path(__file__).resolve().parents[2]
    script=r'''
import sys,pytest
def audit(event,args):
    if event.startswith('socket.') or event in ('subprocess.Popen','os.system'):
        raise AssertionError('native/provisioning effect during import or collection')
sys.addaudithook(audit)
import evaluation.c2_operator,evaluation.c2_native_client,evaluation.prepare_c2_native_capsule
assert 'psycopg2' not in sys.modules and 'db.session' not in sys.modules
code=pytest.main(['--collect-only','-q','tests/platform/test_knowledge_worker_sessions_postgres.py'])
raise SystemExit(code)
'''
    result=subprocess.run([sys.executable,'-c',script],cwd=root,capture_output=True,text=True,
        env={'PATH':os.defpath,'HOME':str(Path.home()),'PYTHONDONTWRITEBYTECODE':'1',
             'C2_NATIVE_ENABLE':'1','C2_NATIVE_ACK':support.ACK},timeout=30)
    assert result.returncode==0,result.stderr+result.stdout
    assert 'tests collected' in result.stdout
