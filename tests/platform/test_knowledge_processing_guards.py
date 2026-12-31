"""M2-C disabled execution, immutable ownership and legacy preservation."""
from datetime import datetime
import pytest
from sqlalchemy import create_engine,event,select
from sqlalchemy.exc import DBAPIError
from db.session import Base
import db.models
from db.knowledge_processing_guards import install_guards
from tests.knowledge_processing_schema_fixtures import owned_job,attempt_graph,embedding_graph,source,R,S,A,B,E,Q,J,I,C,V


@pytest.fixture
def schema(tmp_path):
    engine=create_engine('sqlite:///'+str(tmp_path/'guards.db'))
    @event.listens_for(engine,'connect')
    def fks(conn,_): conn.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    with engine.begin() as conn: install_guards(conn)
    yield engine
    engine.dispose()


def test_owner_qualification_graph(schema):
    with schema.begin() as conn:
        graph=embedding_graph(conn,attempt_graph(conn,owned_job(conn)))
        assert conn.execute(select(E.c.float32_le)).scalar_one()==graph['binary']


@pytest.mark.parametrize('table,changes', [(J,{'state':'succeeded','lease_owner':None,'lease_expires_at':None}),
    (I,{'state':'ready','ready_at':datetime(2030,1,1),'expected_chunk_count':1,'expected_embedded_chunk_count':1}),
    (A,{'state':'succeeded','finished_at':datetime(2030,1,1)}),
    (B,{'phase':'complete','actual_chunk_count':1,'actual_embedded_count':1,'completed_at':datetime(2030,1,1)}),
    (E,{'readback_status':'exact','pgvector_observed_sha256':'a'*64,'readback_reader_version':'fake','readback_verified_at':datetime(2030,1,1)}),
    (S,{'calls_consumed':1}),(S,{'last_heartbeat_at':datetime(2030,1,1)}),
    (A,{'observed_provider_calls':1}),(B,{'attempt_id':'forged'}),(C,{'text_content':'overwritten'}),
    (R,{'request_fingerprint':'b'*64})])
def test_disabled_and_immutable_paths(schema,table,changes):
    with schema.begin() as conn:
        embedding_graph(conn,attempt_graph(conn,owned_job(conn)))
        with pytest.raises(DBAPIError),conn.begin_nested():
            conn.execute(table.update().values(**changes))


@pytest.mark.parametrize('table',[R,S,A,B,E,J,I,C,V])
def test_deletion_cannot_downgrade_ownership(schema,table):
    with schema.begin() as conn:
        embedding_graph(conn,attempt_graph(conn,owned_job(conn)))
        with pytest.raises(DBAPIError),conn.begin_nested():
            conn.execute(table.delete())


def test_dispatch_and_accounting_disabled(schema):
    with schema.begin() as conn:
        graph=attempt_graph(conn,owned_job(conn))
        values=dict(id='reservation',tenant_id=graph['tenant'],job_id=graph['job'],attempt_id=graph['attempt'],
            fence_generation=1,operation_kind='embedding.batch-v1',operation_key='batch-1',operation_fingerprint='a'*64,
            state='reserved',calls_ceiling=1,embedding_tokens_ceiling=22,vector_bytes_ceiling=16,reserved_at=datetime.utcnow())
        conn.execute(Q.insert().values(**values))
        with pytest.raises(DBAPIError),conn.begin_nested():
            conn.execute(Q.update().values(dispatched_at=datetime.utcnow()))
        with pytest.raises(DBAPIError),conn.begin_nested():
            conn.execute(Q.insert().values(**{**values,'id':'other','operation_key':'other','dispatched_at':datetime.utcnow()}))


def test_ownerless_creation_and_fk_off_rejected(schema):
    with schema.begin() as conn:
        sid,did=source(conn)
        with pytest.raises(DBAPIError),conn.begin_nested():
            conn.execute(J.insert().values(id='orphan',tenant_id='tenant-a',source_version_id=sid,job_type='build_index',idempotency_key='orphan'))
    with schema.connect() as conn:
        conn.exec_driver_sql('PRAGMA foreign_keys=OFF')
        conn.commit()
        with pytest.raises(DBAPIError):
            owned_job(conn)
        conn.rollback()


def test_legacy_rows_remain_unchanged_and_cannot_be_adopted(tmp_path):
    engine=create_engine('sqlite:///'+str(tmp_path/'legacy.db'))
    @event.listens_for(engine,'connect')
    def fks(conn,_):conn.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        sid,did=source(conn)
        conn.execute(J.insert().values(id='old-job',tenant_id='tenant-a',source_version_id=sid,job_type='build_index',idempotency_key='old-job'))
        before=dict(conn.execute(select(J)).mappings().one())
        install_guards(conn)
        assert dict(conn.execute(select(J)).mappings().one())==before
        with pytest.raises(DBAPIError),conn.begin_nested():
            conn.execute(J.update().where(J.c.id=='old-job').values(state='cancelled'))
        graph=owned_job(conn,identities=(sid,did))
        row=dict(conn.execute(select(R).where(R.c.job_id==graph['job'])).mappings().one())
        with pytest.raises(DBAPIError),conn.begin_nested():
            conn.execute(R.insert().values(**{**row,'job_id':'old-job','idempotency_key':'old-job'}))
    engine.dispose()
