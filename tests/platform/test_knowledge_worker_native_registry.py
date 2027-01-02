"""Offline exact native registry type and inventory regressions."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from db import knowledge_worker_verification as verifier


# Independent fixture from authoritative REGISTRY_SQL, using native type names.
# varchar(n) typmod is n+4; unconstrained base types have typmod -1.
COLUMNS = [
    (1, 'login_oid', 'pg_catalog', 'oid', 'b', -1, True, False),
    (2, 'login_name', 'pg_catalog', 'name', 'b', -1, True, False),
    (3, 'tenant_id', 'pg_catalog', 'varchar', 'b', 68, True, False),
    (4, 'binding_generation', 'pg_catalog', 'int8', 'b', -1, True, False),
    (5, 'predecessor_login_oid', 'pg_catalog', 'oid', 'b', -1, False, False),
    (6, 'issue_reason', 'pg_catalog', 'text', 'b', -1, True, False),
    (7, 'change_ref', 'pg_catalog', 'varchar', 'b', 132, True, False),
    (8, 'created_at', 'pg_catalog', 'timestamptz', 'b', -1, True, False),
    (9, 'created_by', 'pg_catalog', 'name', 'b', -1, True, False),
    (10, 'valid_until', 'pg_catalog', 'timestamptz', 'b', -1, True, False),
    (11, 'state', 'pg_catalog', 'text', 'b', -1, True, False),
    (12, 'revoked_at', 'pg_catalog', 'timestamptz', 'b', -1, False, False),
    (13, 'revoked_by', 'pg_catalog', 'name', 'b', -1, False, False),
    (14, 'revoke_reason', 'pg_catalog', 'text', 'b', -1, False, False),
]


def check_columns(rows):
    return verifier.verify_registry_columns(SimpleNamespace(execute=lambda *args: SimpleNamespace(all=lambda: rows)))


def test_exact_native_registry_types_accepted():
    check_columns(COLUMNS)


@pytest.mark.parametrize('column', range(14))
@pytest.mark.parametrize('field,value', [(2, 'public'), (3, 'text'), (4, 'd'),
                                        (5, 99), (6, None), (7, True)])
def test_each_native_attribute_drift_rejected(column, field, value):
    rows = [list(r) for r in COLUMNS]
    if field == 3 and rows[column][3] == value:
        value = 'varchar'
    if field == 6:
        value = not rows[column][6]
    rows[column][field] = value
    with pytest.raises(RuntimeError, match='columns/types/nullability'):
        check_columns(rows)


@pytest.mark.parametrize('column', [1, 8, 12])
@pytest.mark.parametrize('replacement', ['varchar', 'text', 'domain'])
def test_name_is_never_generic_string_or_domain(column, replacement):
    rows = [list(r) for r in COLUMNS]
    if replacement == 'domain':
        rows[column][2:5] = ['knowledge_security', 'name_domain', 'd']
    else:
        rows[column][3] = replacement
    with pytest.raises(RuntimeError):
        check_columns(rows)


@pytest.mark.parametrize('fault', ['missing', 'extra', 'order', 'gap', 'dropped_readded', 'absent_relation'])
def test_native_inventory_rejected(fault):
    rows = deepcopy(COLUMNS)
    if fault == 'missing':
        rows.pop(1)
    if fault == 'extra':
        rows.append((15, 'extra', 'pg_catalog', 'text', 'b', -1, False, False))
    if fault == 'order':
        rows[0], rows[1] = rows[1], rows[0]
    if fault == 'gap':
        rows[0] = (15, *rows[0][1:])
    if fault == 'dropped_readded':
        rows[1] = (2, '........pg.dropped.2........', None, None, None, -1, False, True)
        rows.append((15, *COLUMNS[1][1:]))
    if fault == 'absent_relation':
        rows = []
    with pytest.raises(RuntimeError):
        check_columns(rows)
