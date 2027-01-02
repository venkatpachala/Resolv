"""Offline registration and actual SQLite reflection; no native pass is claimed."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


# -I starts without pytest's imports/PYTHONPATH. The test supplies only the
# repository location; connection/DDL methods are forbidden in this process.
INITIALIZATION = r'''
import importlib, json, sys
from sqlalchemy.engine import Engine
from sqlalchemy.schema import MetaData
sys.path.insert(0, sys.argv[1])
def forbidden(*args, **kwargs):
    raise AssertionError('Initialization must not connect or execute migrations/DDL')
Engine.connect = forbidden
MetaData.create_all = forbidden
orders = {
    'verifier': ('db.knowledge_worker_verification',),
    '006-first': ('db.knowledge_models', 'db.knowledge_worker_verification'),
    '007-first': ('db.knowledge_processing_models', 'db.knowledge_worker_verification'),
    'migration-module-first': ('db.migrate', 'db.knowledge_worker_verification'),
    'canonical-first': ('db.models', 'db.knowledge_worker_verification'),
}
for name in orders[sys.argv[2]]:
    importlib.import_module(name)
from db import knowledge_worker_verification as verifier
from db.session import Base
if 'db.migrate' in sys.modules:
    sys.modules['db.migrate'].apply_migrations = forbidden
assert ('db.models' in sys.modules) == (sys.argv[2] == 'canonical-first')
before = len(Base.metadata.tables)
class AtDatabaseBoundary(Exception):
    pass
calls = []
def initialized_before_first_query(conn):
    assert 'db.models' in sys.modules
    constraints = elements = 0
    for name in (*verifier.TABLES, *verifier.TABLE_NAMES):
        for fk in Base.metadata.tables[name].foreign_key_constraints:
            constraints += 1
            for element in fk.elements:
                target = element.column
                assert target.table is Base.metadata.tables[target.table.name]
                assert element.target_fullname == target.table.name + '.' + target.name
                elements += 1
    for name, parent, fields in verifier.CANDIDATES:
        indexes = [index for index in Base.metadata.tables[parent].indexes if index.name == name]
        assert len(indexes) == 1
        assert tuple(indexes[0].columns.keys()) == fields and indexes[0].unique
    calls.append((constraints, elements, len(Base.metadata.tables), len(verifier.CANDIDATES)))
    raise AtDatabaseBoundary
# This boundary probe supplies no catalog rows and makes no native claim. The
# actual standalone entry point and its 006 branch run through registration.
verifier.require_pgvector = initialized_before_first_query
from types import SimpleNamespace
connection = SimpleNamespace(dialect=SimpleNamespace(name='postgresql'))
for _ in range(2):
    try:
        verifier.verify_worker_security(connection)
    except AtDatabaseBoundary:
        pass
    else:
        raise AssertionError('Expected explicit stop before the first database query')
assert calls[0] == calls[1] == (20, 76, 55, 5)
print(json.dumps({'before': before, 'resolved': calls[0], 'calls': len(calls)}))
'''


@pytest.mark.parametrize('order', ['verifier','006-first','007-first','migration-module-first','canonical-first'])
def test_standalone_initialization_in_clean_process(order):
    repo=Path(__file__).resolve().parents[2]
    env=dict(os.environ, DATABASE_URL='sqlite:///:memory:', BE02_M3B_PG='0', BE02_M3B_APPLY='0',
             BE02_M2_PG='0', BE02_PG_LAB='0', BE02_PG_SCHEMA='0', M3B_OPERATOR_ACK='0')
    result=subprocess.run([sys.executable,'-I','-c',INITIALIZATION,str(repo),order],
        env=env,capture_output=True,text=True,timeout=20)
    assert result.returncode==0,result.stderr
    report=json.loads(result.stdout)
    assert report=={'before':55 if order=='canonical-first' else 10,'resolved':[20,76,55,5],'calls':2}


@pytest.mark.parametrize('revision,fault', [
    (revision,fault) for revision in ('006','007')
    for fault in (None,'missing','wrong-parent','wrong-columns','ondelete','onupdate')
] + [('007','deferrable'),('007','initially')])
def test_actual_sqlite_fk_reflection_still_rejects_drift(revision,fault):
    """Real in-memory DDL/reflection, not invented PostgreSQL catalog fixtures.

    Build a separate metadata copy, leaving canonical expected constraints
    untouched. No ordered migration execution or existing database is used.
    Positive controls prove rejection is due to the substituted FK definition.
    """
    import db.models
    from sqlalchemy import ForeignKeyConstraint, MetaData, create_engine
    from db.session import Base
    from db import knowledge_worker_verification as verifier
    from db.migrations_v6 import _sqlite_integrity
    from db.knowledge_processing_guards import install_guards

    actual=MetaData()
    for table in Base.metadata.sorted_tables:
        table.to_metadata(actual)
    # Table.to_metadata does not retain conditional DDL rules. Restore the
    # original PG-only vector constraint's adapter boundary on this copy.
    next(c for c in actual.tables['knowledge_embeddings'].constraints
         if c.name=='ck_kem_vector_nonzero').ddl_if(dialect='postgresql')
    next(c for c in actual.tables['knowledge_embeddings'].constraints
         if c.name=='ck_kem_json_array').ddl_if(dialect='sqlite')
    name,constraint_name=(('knowledge_processing_jobs','fk_kpj_source') if revision=='006'
                          else ('knowledge_processing_requests','fk_kpr_source'))
    table=actual.tables[name]
    constraint=next(fk for fk in table.foreign_key_constraints if fk.name==constraint_name)
    if fault is not None:
        fields=list(constraint.column_keys)
        targets=[element.target_fullname for element in constraint.elements]
        options={key:getattr(constraint,key) for key in ('ondelete','onupdate','deferrable','initially','use_alter')}
        table.constraints.remove(constraint)
        for element in constraint.elements:
            table.foreign_keys.remove(element)
            element.parent.foreign_keys.remove(element)
        if fault=='wrong-parent':
            # All these attributes exist; the target is still a different relation.
            targets=['knowledge_documents.'+field for field in
                     (['tenant_id','id'] if revision=='006' else ['tenant_id','id','id'])]
        if fault=='wrong-columns':targets.reverse()
        if fault=='ondelete':options['ondelete']='CASCADE'
        if fault=='onupdate':options['onupdate']='CASCADE'
        if fault=='deferrable':options['deferrable']=False;options['initially']=None
        if fault=='initially':options['initially']='IMMEDIATE'
        if fault!='missing':
            table.append_constraint(ForeignKeyConstraint(fields,targets,name=constraint_name,**options))
    engine=create_engine('sqlite:///:memory:')
    try:
        with engine.begin() as conn:
            actual.create_all(conn)
            _sqlite_integrity(conn,[actual.tables[name] for name in verifier.TABLES])
            install_guards(conn)
        check=verifier.verify_legacy_006 if revision=='006' else verifier.verify_legacy_007
        with engine.connect() as conn:
            if fault is None:
                check(conn)
            else:
                message='foreign key missing or incompatible' if revision=='006' else 'deferred foreign key missing'
                with pytest.raises(RuntimeError,match=message):
                    check(conn)
    finally:
        engine.dispose()
