"""Reviewed native PG18 retention FK fixtures; no live connections."""
from copy import deepcopy
from types import SimpleNamespace

import pytest
from sqlalchemy.dialects.postgresql.base import PGDialect
from sqlalchemy.engine.reflection import ObjectKind, ObjectScope

from db.knowledge_worker_verification import verify_registry_foreign_keys

# Synthetic relation OIDs, with metadata from the accepted native diagnostic.
REGISTRY, TENANTS = 71001, 71002
FIELDS = ('name', 'source_oid', 'source_schema', 'source_relation', 'source_kind',
          'target_oid', 'target_schema', 'target_relation', 'target_kind',
          'source_columns', 'target_columns', 'update', 'delete', 'match',
          'deferrable', 'deferred', 'validated', 'enforced', 'local',
          'inheritance_count', 'no_inherit', 'parent_constraint_oid')
ROWS = [
    ('worker_bindings_tenant_id_fkey', REGISTRY, 'knowledge_security', 'worker_bindings', 'r',
     TENANTS, 'public', 'tenants', 'r', ['tenant_id'], ['id'],
     'a', 'a', 's', False, False, True, True, True, 0, True, 0),
    ('worker_bindings_tenant_id_predecessor_login_oid_fkey', REGISTRY,
     'knowledge_security', 'worker_bindings', 'r', REGISTRY, 'knowledge_security',
     'worker_bindings', 'r', ['tenant_id', 'predecessor_login_oid'], ['tenant_id', 'login_oid'],
     'a', 'a', 's', False, False, True, True, True, 0, True, 0),
]


def check(rows=ROWS, identities=(REGISTRY, TENANTS)):
    calls = []

    def execute(statement, params=None):
        calls.append((str(statement), params))
        if len(calls) == 1:
            return SimpleNamespace(one=lambda: identities)
        assert params == {'registry_oid': REGISTRY}
        return SimpleNamespace(all=lambda: rows)

    verify_registry_foreign_keys(SimpleNamespace(execute=execute))
    return calls


def test_correct_native_cross_schema_and_composite_self_reference():
    calls = check()
    assert len(calls) == 2
    # Catalog identity is resolved directly, without relation-name resolution
    # through regclass/search_path or SQLAlchemy's constraint deparser.
    assert 'pg_get_constraintdef' not in calls[1][0]
    assert 'to_regclass' not in calls[0][0]


@pytest.mark.parametrize('identities', [(None, TENANTS), (REGISTRY, None), (REGISTRY, REGISTRY)])
def test_missing_or_substituted_relation_identity_fails_closed(identities):
    with pytest.raises(RuntimeError, match='retention FK relation identity'):
        check(identities=identities)


@pytest.mark.parametrize('row', [0, 1], ids=['tenant', 'predecessor'])
@pytest.mark.parametrize('field,value', [
    ('name', 'substituted_fk'),
    ('source_oid', 99999), ('source_schema', 'substituted'),
    ('source_relation', 'substituted'), ('source_kind', 'p'),
    ('target_oid', 99999), ('target_schema', 'substituted'),
    ('target_relation', 'substituted'), ('target_kind', 'v'),
    ('source_columns', ['unexpected']), ('target_columns', ['unexpected']),
    ('update', 'c'), ('update', 'r'), ('update', 'n'), ('update', 'd'),
    ('delete', 'c'), ('delete', 'r'), ('delete', 'n'), ('delete', 'd'),
    ('match', 'f'), ('match', 'p'),
    ('deferrable', True), ('deferred', True),
    ('validated', False), ('enforced', False), ('local', False),
    ('inheritance_count', 1), ('no_inherit', False), ('parent_constraint_oid', 99999),
])
def test_native_fk_semantic_or_identity_substitution_rejected(row, field, value):
    rows = [list(r) for r in deepcopy(ROWS)]
    rows[row][FIELDS.index(field)] = value
    with pytest.raises(RuntimeError, match='retention FK mismatch'):
        check(rows)


@pytest.mark.parametrize('field', ['source_columns', 'target_columns'])
@pytest.mark.parametrize('fault', ['reordered', 'missing', 'additional', 'dropped'])
def test_exact_composite_attribute_order_and_inventory(field, fault):
    rows = [list(r) for r in deepcopy(ROWS)]
    columns = rows[1][FIELDS.index(field)]
    if fault == 'reordered':
        columns.reverse()
    elif fault == 'missing':
        columns.pop()
    elif fault == 'additional':
        columns.append('unexpected')
    else:
        columns[0] = None  # LEFT JOIN retains absent/dropped attributes as NULL.
    with pytest.raises(RuntimeError):
        check(rows)


@pytest.mark.parametrize('fault', ['empty', 'missing_tenant', 'missing_self', 'additional',
                                  'duplicate_tenant', 'duplicate_self', 'substituted_duplicate'])
def test_exact_fk_inventory_and_multiplicity(fault):
    rows = deepcopy(ROWS)
    if fault == 'empty':
        rows = []
    elif fault == 'missing_tenant':
        rows.pop(0)
    elif fault == 'missing_self':
        rows.pop(1)
    elif fault == 'additional':
        rows.append(('extra_fk', *rows[1][1:]))
    elif fault == 'duplicate_tenant':
        rows.append(deepcopy(rows[0]))
    elif fault == 'duplicate_self':
        rows.append(deepcopy(rows[1]))
    else:
        rows[1] = deepcopy(rows[0])
    with pytest.raises(RuntimeError):
        check(rows)


def test_installed_reflection_mislabels_public_target_with_private_source_schema():
    """Exercise the installed dialect offline, not a pretend native DB result."""
    dialect = PGDialect()
    dialect.default_schema_name = 'public'
    reflected_input = [
        ('worker_bindings', 'worker_bindings_tenant_id_fkey',
         'FOREIGN KEY (tenant_id) REFERENCES tenants(id)', 'public', None),
        ('worker_bindings', 'worker_bindings_tenant_id_predecessor_login_oid_fkey',
         'FOREIGN KEY (tenant_id, predecessor_login_oid) REFERENCES '
         'knowledge_security.worker_bindings(tenant_id, login_oid)', 'knowledge_security', None),
    ]
    conn = SimpleNamespace(execute=lambda *args: reflected_input)
    result = dict(dialect.get_multi_foreign_keys(
        conn, 'knowledge_security', ['worker_bindings'], ObjectScope.DEFAULT,
        ObjectKind.TABLE, postgresql_ignore_search_path=True))
    tenant, predecessor = result[('knowledge_security', 'worker_bindings')]
    assert tenant['referred_schema'] == 'knowledge_security'
    assert tenant['referred_table'] == 'tenants'
    assert tenant['referred_schema'] != ROWS[0][FIELDS.index('target_schema')]
    assert predecessor['referred_schema'] == 'knowledge_security'
    assert predecessor['referred_columns'] == ['tenant_id', 'login_oid']
    check()  # Correct native identity is accepted without that reflection data.
