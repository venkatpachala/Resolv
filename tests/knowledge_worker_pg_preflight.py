"""Qualification-only preflight. No connection/process is opened during import.

This is not a worker/session implementation. Operator privileges stay in a
separate peer-authenticated psql process; migration/reader connections gain none.
"""
import json
import os
import re
import subprocess
from pathlib import Path
from uuid import uuid4
from sqlalchemy import event
from db.knowledge_worker_attestation import validate_attestation
from db.knowledge_worker_security import DATABASES, pilot_logins

MIGRATION_OPTIONS = ('-c statement_timeout=60000 -c lock_timeout=45000 '
                     '-c idle_in_transaction_session_timeout=30000 -c transaction_timeout=180000')
COORDINATION_OPTIONS = ('-c statement_timeout=15000 -c lock_timeout=5000 '
                        '-c idle_in_transaction_session_timeout=30000 -c transaction_timeout=90000')
OPERATOR_SETTINGS = ("SET statement_timeout='30s'; SET lock_timeout='10s'; "
                     "SET idle_in_transaction_session_timeout='30s'; SET transaction_timeout='120s';")


def cluster_pin():
    value = os.environ.get('M3B_CLUSTER_ID', '')
    if not re.fullmatch(r'[0-9]{1,20}', value):
        raise RuntimeError('An explicit numeric dedicated-cluster system identifier is required')
    return value


def load_attestation():
    path = Path(os.environ['M3B_CLUSTER_ATTESTATION'])
    if path.stat().st_size > 262144:
        raise RuntimeError('Administrative evidence exceeds its size bound')
    report = json.loads(path.read_text())
    validate_attestation(report, expected_system_identifier=cluster_pin())
    return report


def operator_sql(sql):
    """All lifecycle/read/termination calls validate the pin on the SAME session."""
    if os.getenv('M3B_OPERATOR_ACK') != '1':
        raise RuntimeError('Operator qualification actions are not authorized')
    load_attestation()
    pin = cluster_pin()
    guard = """DO $m3_cluster_guard$ BEGIN
 IF current_user<>'postgres' OR session_user<>'postgres'
 OR current_database()<>'postgres' OR current_setting('port')<>'55433'
 OR (SELECT system_identifier::text FROM pg_catalog.pg_control_system())<>'""" + pin + """'
 THEN RAISE EXCEPTION 'Dedicated cluster identity mismatch'; END IF;
 END; $m3_cluster_guard$;"""
    result = subprocess.run(['sudo','-n','-u','postgres','psql','-X','-q','-v','ON_ERROR_STOP=1',
        '-h','/var/run/postgresql','-p','55433','-U','postgres','-d','postgres','-t','-A',
        '-c',OPERATOR_SETTINGS,'-c',guard,'-c',sql],capture_output=True,text=True,timeout=150)
    if result.returncode:
        raise RuntimeError('Pinned operator command failed; no identity or privilege fallback')
    return result.stdout.strip()


def qualification_nonce():
    return 'm3q_' + uuid4().hex


def certify_backend(dbapi_connection, *, login, database, nonce):
    """Match a reader/owner backend to the administrator's pinned server.

    No pg_control_system or pg_stat_activity administrative privilege is granted
    to the reader. A unique connection nonce defeats cross-cluster PID reuse.
    """
    if database not in DATABASES or login not in ('venkat', *pilot_logins(database)):
        raise RuntimeError('Qualification connection is outside the pilot manifest')
    if not re.fullmatch(r'm3q_[0-9a-f]{32}', nonce):
        raise RuntimeError('Invalid qualification connection nonce')
    with dbapi_connection.cursor() as cursor:
        cursor.execute("SELECT current_user,session_user,current_database(),current_setting('port'),"
                       "pg_backend_pid(),current_setting('application_name')")
        row = cursor.fetchone()
    # End the short preflight transaction BEFORE waiting for an operator process.
    dbapi_connection.rollback()
    if row[:4] != (login,login,database,'55433') or row[5] != nonce or type(row[4]) is not int or row[4] <= 0:
        raise RuntimeError('Unexpected qualification backend identity')
    proof = ("SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_stat_activity WHERE pid=" + str(row[4]) +
             " AND usename='" + login + "' AND datname='" + database +
             "' AND application_name='" + nonce + "')")
    if operator_sql(proof) != 't':
        raise RuntimeError('Qualification backend is not on the pinned dedicated cluster')


def attach_qualification_identity(engine, *, login, database, nonce):
    @event.listens_for(engine, 'checkout')
    def certify(connection, record, proxy):
        certify_backend(connection, login=login, database=database, nonce=nonce)


STAGE_TESTS = {
    'upgrade-resume': {'test_03_resume_empty_006_populated_upgrade'},
    'upgrade-fixture': {'test_04_rollback_only_upgrade_fixture_integrity'},
    'migration': {'test_01_fresh_rollback_replay_serialized_migration',
                  'test_02_populated_007_upgrade_preservation_and_rollback'},
    'bindings': {'test_10_controlled_initial_bindings_and_owned_metadata'},
    'read-only': {'test_21_unbound_login_has_no_scope',
                  'test_23_database_local_verification_does_not_replace_admin_evidence',
                  'test_24_hba_rejects_other_databases_independent_of_client_admission',
                  'test_26_default_worker_timeouts_remain_short'},
    'negative': {'test_20_independent_authenticated_forged_context_denial',
                 'test_22_worker_dml_and_maintenance_denied',
                 'test_25_large_object_catalog_calls_denied',
                 'test_30_registry_tombstones_immutability_and_purge_fk'},
    'tamper': {'test_60_real_catalog_tamper_rejected_in_rolled_back_transaction',
               'test_61_native_registry_attribute_tamper_rollback',
               'test_62_native_registry_fk_tamper_rollback'},
    'lifecycle': {'test_40_concurrent_generation_two_and_third_active_denial',
                  'test_41_rejected_stale_isolation_generation_reuse_and_revocation_race',
                  'test_42_generation_four_preserves_revoked_tombstones',
                  'test_50_prepared_statement_rechecks_binding_on_new_snapshot',
                  'test_51_snapshot_soft_revocation_and_operator_termination_barrier'},
}


def stage_for(test_name):
    if test_name == 'test_00_operator_attestation_required_before_any_migration':
        return 'common'
    stages = [stage for stage, names in STAGE_TESTS.items() if test_name in names]
    if len(stages) != 1:
        raise RuntimeError('PostgreSQL gate has no explicit qualification-stage classification')
    return stages[0]


def termination_statement(*, pid, login, database, nonce):
    """Do not terminate a reused PID belonging to a different pilot backend."""
    if database not in DATABASES or login not in pilot_logins(database):
        raise RuntimeError('Termination is limited to a synthetic pilot reader')
    if type(pid) is not int or pid <= 0 or not re.fullmatch(r'm3q_[0-9a-f]{32}',nonce):
        raise RuntimeError('Invalid termination target')
    return ('SELECT pg_catalog.pg_terminate_backend(a.pid) FROM pg_catalog.pg_stat_activity a WHERE a.pid='+str(pid)+
            " AND a.usename='"+login+"' AND a.datname='"+database+"' AND a.application_name='"+nonce+"'")
