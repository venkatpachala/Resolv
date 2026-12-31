"""M2-B SQLAlchemy relational qualification before migration/guard integration."""
from datetime import timedelta,datetime

import pytest
from sqlalchemy import create_engine,event,inspect,select
from sqlalchemy.exc import DBAPIError
from db.session import Base
from db import models
from db.knowledge_processing_models import TABLE_NAMES
from tests.knowledge_processing_schema_fixtures import owned_job,attempt_graph,embedding_graph,R,S,A,B,E,J,I


@pytest.fixture
def schema(tmp_path):
    engine=create_engine('sqlite:///'+str(tmp_path/'models.db'))
    @event.listens_for(engine,'connect')
    def fks(conn,_): conn.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def test_complete_graph_and_deferred_cycle(schema):
    with schema.begin() as conn:
        graph=embedding_graph(conn,attempt_graph(conn,owned_job(conn)))
        assert conn.execute(select(E.c.float32_le)).scalar_one()==graph['binary']
    with schema.connect() as conn:
        assert all(name in inspect(conn).get_table_names() for name in TABLE_NAMES)
        assert len(conn.execute(select(A)).all())==1
        for name in TABLE_NAMES:
            assert all(fk['options'].get('deferrable') for fk in inspect(conn).get_foreign_keys(name))


def test_missing_run_fails_at_commit_and_rolls_back(schema):
    with pytest.raises(DBAPIError):
        with schema.begin() as conn:
            attempt_graph(conn,owned_job(conn),include_run=False)
    with schema.connect() as conn:
        assert conn.execute(select(A)).all()==[]
        assert conn.execute(select(J)).all()==[]


def test_wrong_tenant_parent_fails_at_commit(schema):
    with pytest.raises(DBAPIError):
        with schema.begin() as conn:
            graph=attempt_graph(conn,owned_job(conn))
            conn.execute(B.update().where(B.c.index_run_id==graph['run']).values(tenant_id='tenant-b'))


@pytest.mark.parametrize('table,changes',[(A,{'attempt_number':0}),(A,{'fence_generation':-1}),
    (A,{'state':'failed','finished_at':datetime(2030,1,1),'error_code':'embedding_failed','failure_class':None}),
    (S,{'calls_reserved':11}),(S,{'state':'cancelled','cancel_requested_at':datetime(2030,1,1),'cancel_reason':None}),
    (B,{'actual_chunk_count':-1}),(E,{'dimensions':0})])
def test_local_checks(schema,table,changes):
    with schema.begin() as conn:
        embedding_graph(conn,attempt_graph(conn,owned_job(conn)))
        with pytest.raises(DBAPIError),conn.begin_nested():
            conn.execute(table.update().values(**changes))


def test_one_run_per_attempt(schema):
    with schema.begin() as conn:
        graph=attempt_graph(conn,owned_job(conn))
        row=dict(conn.execute(select(B)).mappings().one())
        row['index_run_id']='another-run'
        with pytest.raises(DBAPIError),conn.begin_nested():
            conn.execute(B.insert().values(**row))


def test_history_not_bound_to_mutable_job_generation(schema):
    with schema.begin() as conn:
        graph=attempt_graph(conn,owned_job(conn))
        now=datetime.utcnow()
        conn.execute(A.update().where(A.c.id==graph['attempt']).values(state='lease_expired',finished_at=now,
            error_code='lease_expired',failure_class='lease_expired'))
        conn.execute(J.update().where(J.c.id==graph['job']).values(state='queued',fence_generation=2,lease_owner=None,lease_expires_at=None))
        conn.execute(S.update().where(S.c.job_id==graph['job']).values(state='queued',current_fence_generation=2,current_attempt_id=None,updated_at=now))
    with schema.connect() as conn:
        assert conn.execute(select(A.c.fence_generation)).scalar_one()==1
