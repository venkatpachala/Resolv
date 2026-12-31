"""Controlled owner-only schema graphs. These helpers are not execution services."""
from datetime import datetime, timedelta
from uuid import uuid4
from sqlalchemy import update

from db import models
from controlplane.knowledge_processing import persistence_codec as codec
from controlplane.knowledge_processing.canonical import text_sha256
from tests.knowledge_processing_fixtures import request
from tests.platform.test_knowledge_processing_persistence_codec import policy

R=models.KnowledgeProcessingRequestRow.__table__
S=models.KnowledgeProcessingJobStateRow.__table__
A=models.KnowledgeProcessingAttemptRow.__table__
B=models.KnowledgeIndexRunBuildRow.__table__
E=models.KnowledgeEmbeddingArtifactRow.__table__
Q=models.KnowledgeProcessingBudgetReservationRow.__table__
J=models.KnowledgeProcessingJobRow.__table__
I=models.KnowledgeIndexRunRow.__table__
C=models.KnowledgeChunkRow.__table__
V=models.KnowledgeEmbeddingRow.__table__


def context(conn,tenant):
    if conn.dialect.name=='postgresql':
        from sqlalchemy import text
        conn.execute(text("SELECT set_config('app.tenant_id',:tenant,true)"),{'tenant':tenant})


def source(conn, tenant='tenant-a'):
    context(conn,tenant)
    sid,did=uuid4().hex,uuid4().hex
    text='Returns within 30 days.'
    digest=text_sha256(text)
    conn.execute(models.KnowledgeSnapshotRow.__table__.insert().values(id=sid,tenant_id=tenant,filename='Policy',status='ingested'))
    conn.execute(models.KnowledgeContentRow.__table__.insert().values(id=sid,tenant_id=tenant,pdf=b'',
        chunks_json=[{'source_text':text,'page_content':text}],sha256=digest))
    conn.execute(models.KnowledgeDocumentRow.__table__.insert().values(id=did,tenant_id=tenant,title='Policy',active_version_id=None))
    conn.execute(models.KnowledgeVersionRow.__table__.insert().values(id=sid,tenant_id=tenant,document_id=did,source_type='text',content_digest=digest))
    conn.execute(models.KnowledgeDocumentRow.__table__.update().where(models.KnowledgeDocumentRow.id==did).values(active_version_id=sid))
    return sid,did


def owned_job(conn, tenant='tenant-a', identities=None):
    sid,did=identities or source(conn,tenant)
    context(conn,tenant)
    job=uuid4().hex
    dto=request().model_copy(update={'source':request().source.model_copy(update={'document_id':did,'source_version_id':sid}),
                                     'idempotency_key':job})
    record=codec.reconstruct_request(codec.encode_dto(dto,codec.REQUEST_BYTES),codec.encode_dto(policy(),codec.POLICY_BYTES),trusted_tenant_id=tenant)
    values={key:getattr(record,key) for key in ('request_canonical','execution_policy_canonical','request_fingerprint',
        'configuration_fingerprint','source_material_fingerprint','execution_policy_fingerprint','enqueue_fingerprint',
        'embedding_space_fingerprint','embedding_input_fingerprint')}
    values.update(job_id=job,tenant_id=tenant,document_id=did,source_version_id=sid,job_type='build_index',idempotency_key=job,
                  dto_version=1,canonicalization_version='kp-json-v1',mode='hybrid')
    conn.execute(R.insert().values(**values))
    now=datetime.utcnow()
    conn.execute(S.insert().values(job_id=job,tenant_id=tenant,state='queued',job_deadline_at=now+timedelta(seconds=10),
        max_attempts=3,call_limit=dto.config.limits.provider_calls,embedding_token_limit=dto.config.limits.total_embedding_tokens,
        vector_byte_limit=dto.config.limits.total_vector_bytes,created_at=now,updated_at=now))
    conn.execute(J.insert().values(id=job,tenant_id=tenant,source_version_id=sid,job_type='build_index',idempotency_key=job))
    return {'job':job,'tenant':tenant,'source':sid,'document':did,'record':record}


def attempt_graph(conn, graph, *, include_run=True):
    job,tenant,sid,record=graph['job'],graph['tenant'],graph['source'],graph['record']
    attempt,run=uuid4().hex,uuid4().hex
    now=datetime.utcnow()
    conn.execute(J.update().where(J.c.id==job).values(state='running',attempt_count=1,fence_generation=1,
                  lease_owner='fixture-worker',lease_expires_at=now+timedelta(seconds=1)))
    conn.execute(S.update().where(S.c.job_id==job).values(state='running',claim_count=1,current_fence_generation=1,
                  current_attempt_id=attempt,updated_at=now))
    conn.execute(A.insert().values(id=attempt,tenant_id=tenant,job_id=job,source_version_id=sid,
        configuration_fingerprint=record.configuration_fingerprint,index_run_id=run,attempt_number=1,fence_generation=1,
        worker_login='venkat',worker_instance_id='fixture-worker',state='running',started_at=now,
        lease_expires_at_at_claim=now+timedelta(seconds=1)))
    conn.execute(B.insert().values(index_run_id=run,tenant_id=tenant,attempt_id=attempt,job_id=job,source_version_id=sid,
        configuration_fingerprint=record.configuration_fingerprint,mode='hybrid',
        embedding_space_fingerprint=record.embedding_space_fingerprint,embedding_input_fingerprint=record.embedding_input_fingerprint,
        storage_policy='binary-authoritative-f32-v1',phase='allocated',pgvector_comparison_policy='f32-exact-or-signed-zero-v1'))
    if include_run:
        config=record.request.config
        conn.execute(I.insert().values(id=run,tenant_id=tenant,source_version_id=sid,
            parser_version=config.parser.identity.version,chunker_version=config.chunker.identity.version,
            mode='hybrid',embedding_provider=config.embedding.space.provider_adapter,
            embedding_model=config.embedding.space.model_identifier,embedding_dimensions=config.embedding.space.dimensions,
            embedding_config_fingerprint=record.embedding_input_fingerprint,configuration_fingerprint=record.configuration_fingerprint))
    return {**graph,'attempt':attempt,'run':run}


def embedding_graph(conn, graph, vector=(-0.,1.,2.,3.)):
    cid,eid=uuid4().hex,uuid4().hex
    digest=text_sha256('Returns within 30 days.')
    conn.execute(C.insert().values(id=cid,tenant_id=graph['tenant'],source_version_id=graph['source'],index_run_id=graph['run'],
        ordinal=0,text_content='Returns within 30 days.',content_sha256=digest,token_count=22))
    binary=codec.float32_bytes(vector)
    record=graph['record']
    conn.execute(E.insert().values(embedding_id=eid,tenant_id=graph['tenant'],index_run_id=graph['run'],chunk_id=cid,
        model_config_fingerprint=record.embedding_input_fingerprint,embedding_space_fingerprint=record.embedding_space_fingerprint,
        dimensions=len(vector),input_sha256=digest,float32_le=binary,stored_float32_sha256=codec.stored_float32_hash(binary),
        readback_status='pending'))
    conn.execute(V.insert().values(id=eid,tenant_id=graph['tenant'],index_run_id=graph['run'],chunk_id=cid,
        model_config_fingerprint=record.embedding_input_fingerprint,dimensions=len(vector),embedding=list(vector)))
    return {**graph,'chunk':cid,'embedding':eid,'binary':binary}
