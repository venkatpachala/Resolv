"""Offline native-catalog fixtures captured by the reviewed rollback diagnostic.

These exercise comparisons, not a live PostgreSQL qualification claim.
"""
from types import SimpleNamespace

import pytest

from db import knowledge_worker_verification as verifier
from db.knowledge_worker_security import READER, WORKER_COLUMNS

A = "((current_setting('app.tenant_id'::text, true) <> ''::text) AND ((tenant_id)::text = current_setting('app.tenant_id'::text, true)))"
B = "((tenant_id)::text = current_setting('app.tenant_id'::text, true))"
BOUND = """(((tenant_id)::text = (( SELECT s.tenant_id
   FROM knowledge_security.worker_scope_v1() s(tenant_id, login_oid, binding_generation)))::text) AND ((tenant_id)::text = NULLIF(current_setting('app.tenant_id'::text, true), ''::text)))"""
LEGACY = ('knowledge_documents', 'knowledge_versions', 'knowledge_snapshots', 'knowledge_contents')
NEW = ('knowledge_processing_jobs', 'knowledge_index_runs', 'knowledge_chunks',
       'knowledge_embeddings', 'knowledge_processing_requests', 'knowledge_processing_job_state',
       'knowledge_processing_attempts', 'knowledge_processing_budget_reservations',
       'knowledge_index_run_builds', 'knowledge_embedding_artifacts')


class Result:
    def __init__(self, rows=(), flags=(True, True)):
        self.rows, self.flags = rows, flags

    def one(self):
        return self.flags

    def mappings(self):
        return self

    def all(self):
        return self.rows


def policies(table):
    return [dict(policyname='d2c_tenant_' + table, roles=['public'], cmd='ALL',
                 permissive='PERMISSIVE', qual=A, with_check=B if table in LEGACY else A),
            dict(policyname='knowledge_worker_bound_v1', roles=[READER], cmd='ALL',
                 permissive='RESTRICTIVE', qual=BOUND, with_check=BOUND)]


def test_closed_manifest_matches_all_protected_relations():
    assert set(verifier.ORIGINAL_POLICY_MANIFEST) == set(LEGACY + NEW) == set(WORKER_COLUMNS)
    with pytest.raises(RuntimeError, match='unreviewed'):
        verifier.verify_policies(None, 'knowledge_unreviewed')


@pytest.mark.parametrize('table', LEGACY + NEW)
@pytest.mark.parametrize('fault', [None, 'family', 'using', 'check', 'missing', 'additional',
                                  'name', 'roles', 'mode', 'command', 'enable', 'force',
                                  'worker_using', 'worker_check', 'worker_roles',
                                  'worker_mode', 'worker_command'])
def test_native_policies(table, fault):
    rows = policies(table)
    flags = (fault != 'enable', fault != 'force')
    if fault == 'family':
        rows[0]['with_check'] = A if table in LEGACY else B
    if fault in ('using', 'check'):
        rows[0]['qual' if fault == 'using' else 'with_check'] = 'true'
    if fault == 'missing':
        rows.pop()
    if fault == 'additional':
        rows.append(dict(rows[0], policyname='extra'))
    if fault == 'name':
        rows[0]['policyname'] = 'renamed'
    for prefix, row in (('', rows[0]), ('worker_', rows[-1])):
        if fault == prefix + 'roles':
            row['roles'] = ['unexpected_role']
        if fault == prefix + 'mode':
            row['permissive'] = 'RESTRICTIVE' if not prefix else 'PERMISSIVE'
        if fault == prefix + 'command':
            row['cmd'] = 'SELECT'
    if fault in ('worker_using', 'worker_check'):
        rows[1]['qual' if fault == 'worker_using' else 'with_check'] = A
    conn = SimpleNamespace(execute=lambda *args, **kwargs: Result(rows, flags))
    if fault is None:
        verifier.verify_policies(conn, table)
    else:
        with pytest.raises(RuntimeError):
            verifier.verify_policies(conn, table)


