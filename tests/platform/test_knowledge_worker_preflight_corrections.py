"""Owner-review regressions: SQL inventory, pinned test transport and time budgets.

No server SQL, subprocess, sudo or PostgreSQL connection is executed here.
"""
import ast
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from db import knowledge_worker_security as spec
from db import knowledge_worker_verification as verification
from tests import knowledge_worker_pg_preflight as preflight


def test_binding_owner_uses_policy_with_check_and_only_nine_table_constraints():
    table_sql, policies = spec.REGISTRY_SQL.split('CREATE INDEX ix_worker_bindings_tenant_state',1)
    actual = set(re.findall(r'CONSTRAINT\s+(ck_kwb_\d+)\s+CHECK',table_sql))
    assert actual == spec.REGISTRY_CHECK_NAMES == {'ck_kwb_'+str(n) for n in range(1,10)}
    assert 'FOR ALL TO resolv_knowledge_security_owner USING (true) WITH CHECK (true);' in policies
    for sql in (spec.REGISTRY_SQL,spec.POLICY_SQL):
        assert not re.search(r'WITH\s+CONSTRAINT',sql,re.I)
    assert 'ck_kwb_10' not in spec.REGISTRY_SQL
    assert not re.search(r'\bCONSTRAINT\b',policies,re.I)


def test_alternate_large_object_creation_is_revoked_and_verified():
    assert 'lo_creat' in spec.BLOCKED_CATALOG_ROUTINES
    runbook = Path('docs/backend-integration/be-02/003-m3b-provisioning.md').read_text()
    assert "'lo_create','lo_creat','lo_from_bytea'" in runbook
    source = Path('tests/platform/test_knowledge_worker_security_postgres.py').read_text()
    assert "'SELECT pg_catalog.lo_creat(-1)'" in source


def test_native_check_inventory_is_independent_from_policy_text(monkeypatch):
    monkeypatch.setattr(verification,'REGISTRY_SQL',spec.REGISTRY_SQL+'\n-- CONSTRAINT ck_kwb_10 CHECK (true) is not a table constraint')
    verification.verify_registry_check_inventory(spec.REGISTRY_CHECK_NAMES)
    with pytest.raises(RuntimeError,match='CHECK inventory'):
        verification.verify_registry_check_inventory(spec.REGISTRY_CHECK_NAMES | {'ck_kwb_10'})
    with pytest.raises(RuntimeError,match='CHECK inventory'):
        verification.verify_registry_check_inventory(spec.REGISTRY_CHECK_NAMES - {'ck_kwb_9'})


def policies():
    return [dict(policyname='binding_owner',roles=[spec.OWNER],cmd='ALL',qual='true',with_check='true',permissive='PERMISSIVE'),
            dict(policyname='binding_self',roles=[spec.HELPER_OWNER],cmd='SELECT',
                 qual="state='active' AND login_name=SESSION_USER AND login_oid=(SELECT r.oid FROM pg_catalog.pg_roles AS r WHERE r.rolname=SESSION_USER)",
                 with_check=None,permissive='PERMISSIVE')]


def test_registry_policy_inventory_separate_from_table_constraints():
    rows=policies();verification.verify_registry_policies(rows)
    rows[0]['with_check']='false'
    with pytest.raises(RuntimeError,match='policy definition'):
        verification.verify_registry_policies(rows)
    with pytest.raises(RuntimeError,match='policy inventory'):
        verification.verify_registry_policies(policies()[:1])


def test_each_operator_call_has_same_session_cluster_pin_and_bounded_profile(monkeypatch):
    monkeypatch.setenv('M3B_OPERATOR_ACK','1');monkeypatch.setenv('M3B_CLUSTER_ID','123456789')
    monkeypatch.setattr(preflight,'load_attestation',lambda: {})
    called=[]
    def run(command,**kwargs):
        called.append((command,kwargs))
        return SimpleNamespace(returncode=0,stdout='t\n')
    monkeypatch.setattr(preflight.subprocess,'run',run)
    assert preflight.operator_sql('SELECT true')=='t'
    command,options=called[0]
    assert command[command.index('-h')+1]=='/var/run/postgresql'
    assert command[command.index('-p')+1]=='55433'
    assert command[command.index('-d')+1]=='postgres'
    assert command.count('-c')==3
    sql=[command[n+1] for n,value in enumerate(command) if value=='-c']
    assert sql[0]==preflight.OPERATOR_SETTINGS
    assert "pg_catalog.pg_control_system()" in sql[1] and "<>'123456789'" in sql[1]
    assert "current_setting('port')<>'55433'" in sql[1]
    assert sql[2]=='SELECT true'
    assert options['timeout']==150
    assert command[command.index('-v')+1]=='ON_ERROR_STOP=1'


@pytest.mark.parametrize('pin',['',"1';SELECT 1;--",'wrong-cluster'])
def test_invalid_live_pin_prevents_operator_process(monkeypatch,pin):
    monkeypatch.setenv('M3B_OPERATOR_ACK','1');monkeypatch.setenv('M3B_CLUSTER_ID',pin)
    monkeypatch.setattr(preflight,'load_attestation',lambda: {})
    process=MagicMock();monkeypatch.setattr(preflight.subprocess,'run',process)
    with pytest.raises(RuntimeError):preflight.operator_sql('SELECT true')
    process.assert_not_called()


def test_operator_failure_is_not_ignored(monkeypatch):
    monkeypatch.setenv('M3B_OPERATOR_ACK','1');monkeypatch.setenv('M3B_CLUSTER_ID','123')
    monkeypatch.setattr(preflight,'load_attestation',lambda: {})
    monkeypatch.setattr(preflight.subprocess,'run',lambda *a,**k:SimpleNamespace(returncode=1,stdout=''))
    with pytest.raises(RuntimeError,match='Pinned operator command failed'):
        preflight.operator_sql('SELECT true')


def test_actual_backend_certification_matches_nonce_and_rolls_back_before_admin(monkeypatch):
    nonce='m3q_'+'a'*32
    connection=MagicMock()
    connection.cursor.return_value.__enter__.return_value.fetchone.return_value=(
        'resolv_m3f_b1','resolv_m3f_b1',spec.DATABASES[0],'55433',123,nonce)
    def proof(sql):
        connection.rollback.assert_called_once()
        assert 'pid=123' in sql and nonce in sql
        assert "datname='resolv_be02_m3_fresh'" in sql
        assert "usename='resolv_m3f_b1'" in sql
        return 't'
    monkeypatch.setattr(preflight,'operator_sql',proof)
    preflight.certify_backend(connection,login='resolv_m3f_b1',database=spec.DATABASES[0],nonce=nonce)


def test_wrong_cluster_backend_fails_without_granting_admin_privileges(monkeypatch):
    nonce='m3q_'+'a'*32
    connection=MagicMock()
    connection.cursor.return_value.__enter__.return_value.fetchone.return_value=(
        'venkat','venkat',spec.DATABASES[0],'55433',123,nonce)
    monkeypatch.setattr(preflight,'operator_sql',lambda _: 'f')
    with pytest.raises(RuntimeError,match='not on the pinned'):
        preflight.certify_backend(connection,login='venkat',database=spec.DATABASES[0],nonce=nonce)
    query=connection.cursor.return_value.__enter__.return_value.execute.call_args.args[0]
    assert 'pg_control_system' not in query and 'pg_stat_activity' not in query
    assert 'GRANT' not in query


def test_long_profiles_bound_migration_and_coordination_without_changing_worker_defaults():
    assert '-c transaction_timeout=180000' in preflight.MIGRATION_OPTIONS
    assert '-c lock_timeout=45000' in preflight.MIGRATION_OPTIONS
    assert '-c idle_in_transaction_session_timeout=30000' in preflight.MIGRATION_OPTIONS
    assert '-c transaction_timeout=90000' in preflight.COORDINATION_OPTIONS
    assert '-c idle_in_transaction_session_timeout=30000' in preflight.COORDINATION_OPTIONS
    source=Path('tests/platform/test_knowledge_worker_security_postgres.py').read_text()
    assert "authenticate('resolv_m3f_a3',coordinated=True)" in source
    assert "authenticate('resolv_m3f_a4',coordinated=True)" in source
    assert "('2s','250ms','5s')" in source
    assert 'options=COORDINATION_OPTIONS' not in source


def test_all_prepared_gates_have_an_explicit_stage():
    source=ast.parse(Path('tests/platform/test_knowledge_worker_security_postgres.py').read_text())
    for node in source.body:
        if isinstance(node,ast.FunctionDef) and node.name.startswith('test_'):
            assert preflight.stage_for(node.name) in {'common',*preflight.STAGE_TESTS}
    with pytest.raises(RuntimeError):preflight.stage_for('test_new_unclassified_mutator')


def test_collector_rejects_wrong_pinned_identity_before_hba_collection():
    from db.knowledge_worker_attestation import collect_attestation
    connection=MagicMock()
    connection.execute.side_effect=[SimpleNamespace(one=lambda:('postgres','postgres','postgres','55433','127.0.0.1',True)),
                                    SimpleNamespace(scalar_one=lambda:123)]
    with pytest.raises(RuntimeError,match='pinned dedicated cluster'):
        collect_attestation(connection,expected_system_identifier='456')
    assert connection.execute.call_count==2



def test_termination_requires_exact_reader_identity_and_connection_marker():
    nonce='m3q_'+'b'*32
    sql=preflight.termination_statement(pid=123,login='resolv_m3f_a4',database=spec.DATABASES[0],nonce=nonce)
    assert 'pg_catalog.pg_stat_activity' in sql and 'a.pid=123' in sql
    assert "a.usename='resolv_m3f_a4'" in sql and "a.datname='resolv_be02_m3_fresh'" in sql
    assert nonce in sql
    with pytest.raises(RuntimeError):
        preflight.termination_statement(pid=123,login='venkat',database=spec.DATABASES[0],nonce=nonce)
    with pytest.raises(RuntimeError):
        preflight.termination_statement(pid=123,login='resolv_m3f_a4',database=spec.DATABASES[0],nonce="' OR true --")
