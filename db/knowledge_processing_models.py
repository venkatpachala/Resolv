"""007 sidecars. Existing 006 records gain no columns or fabricated ownership."""
from sqlalchemy import (Table, Column, String, Text, BigInteger, Integer, SmallInteger, DateTime, Boolean,
                        LargeBinary, CheckConstraint, ForeignKeyConstraint, UniqueConstraint, Index,
                        column, text)
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.functions import FunctionElement
from db.session import Base
from db.knowledge_types import SHA256Valid

REVISION = '007_knowledge_processing_ownership'


class ByteLength(FunctionElement):
    inherit_cache = True
    type = Integer()


@compiles(ByteLength, 'postgresql')
def _pg_length(element, compiler, **kw):
    return 'octet_length(%s)' % compiler.process(element.clauses, **kw)


@compiles(ByteLength, 'sqlite')
def _sqlite_length(element, compiler, **kw):
    return 'length(CAST(%s AS BLOB))' % compiler.process(element.clauses, **kw)


class UTCNow(FunctionElement):
    inherit_cache = True
    type = DateTime()


@compiles(UTCNow, 'postgresql')
def _pg_now(element, compiler, **kw):
    return "(clock_timestamp() AT TIME ZONE 'UTC')"


@compiles(UTCNow, 'sqlite')
def _sqlite_now(element, compiler, **kw):
    return 'CURRENT_TIMESTAMP'


class JSONObject(FunctionElement):
    inherit_cache = True
    type = Boolean()


@compiles(JSONObject, 'postgresql')
def _pg_object(element, compiler, **kw):
    return "(jsonb_typeof((%s)::jsonb)='object')" % compiler.process(element.clauses, **kw)


@compiles(JSONObject, 'sqlite')
def _sqlite_object(element, compiler, **kw):
    value=compiler.process(element.clauses, **kw)
    return "(json_valid(%s) AND json_type(%s)='object')" % (value,value)


def col(name, kind=String(64), *, null=False, default=None, pk=False):
    args = dict(nullable=null, primary_key=pk)
    if default is not None:
        args['server_default'] = default
    return Column(name, kind, **args)


def count(name, *, null=False):
    return col(name, BigInteger, null=null, default=None if null else '0')


def stamp(name, *, null=False, created=False):
    return col(name, DateTime, null=null, default=UTCNow() if created else None)


def uq(name, *fields):
    return UniqueConstraint(*fields, name=name)


def fk(name, fields, parent, targets):
    return ForeignKeyConstraint(fields, [parent+'.'+field for field in targets], name=name,
        ondelete='NO ACTION', onupdate='NO ACTION', deferrable=True, initially='DEFERRED', use_alter=True)


def check(name, sql):
    return CheckConstraint(sql, name=name)


def make(name, prefix, columns, constraints=(), *, digests=(), counters=(), caps=()):
    checks=[]
    for item in columns:
        if isinstance(item.type,String) and not isinstance(item.type,Text):
            checks.append(check('ck_'+prefix+'_'+item.name+'_width', column(item.name).is_(None) | text(f'length({item.name}) BETWEEN 1 AND {item.type.length}')))
        if item.name.endswith('_canonical'):
            checks.append(check('ck_'+prefix+'_'+item.name+'_object', column(item.name).is_(None) | JSONObject(column(item.name))))
    for field in digests:
        checks.append(check('ck_'+prefix+'_'+field, column(field).is_(None) | SHA256Valid(column(field))))
    for field in counters:
        checks.append(check('ck_'+prefix+'_'+field, f'{field} >= 0 AND {field} = CAST({field} AS BIGINT)'))
    for field, limit in caps:
        checks.append(check('ck_'+prefix+'_'+field+'_bytes', ByteLength(column(field)) <= limit))
    checks.append(check('ck_'+prefix+'_tenant', 'length(tenant_id) BETWEEN 1 AND 64'))
    return Table(name, Base.metadata, *columns, *constraints, *checks, info={'introduced_in': REVISION})


REQUESTS = 'knowledge_processing_requests'
STATES = 'knowledge_processing_job_state'
ATTEMPTS = 'knowledge_processing_attempts'
BUILDS = 'knowledge_index_run_builds'
ARTIFACTS = 'knowledge_embedding_artifacts'
RESERVATIONS = 'knowledge_processing_budget_reservations'
TABLE_NAMES = (REQUESTS, STATES, ATTEMPTS, BUILDS, ARTIFACTS, RESERVATIONS)

# Candidate keys add indexes only. No old table row or column changes.
CANDIDATES = (
    ('uq_kv_document_scope', 'knowledge_versions', ('tenant_id','id','document_id')),
    ('uq_kpj_request_scope', 'knowledge_processing_jobs', ('tenant_id','id','source_version_id','job_type','idempotency_key')),
    ('uq_kpj_state_scope', 'knowledge_processing_jobs', ('tenant_id','id','state','attempt_count','fence_generation')),
    ('uq_kir_build_scope', 'knowledge_index_runs', ('tenant_id','id','source_version_id','configuration_fingerprint')),
    ('uq_kem_binary_scope', 'knowledge_embeddings', ('tenant_id','id','index_run_id','chunk_id','model_config_fingerprint','dimensions')),
)
def register_candidate_indexes():
    for name, parent, fields in CANDIDATES:
        table=Base.metadata.tables[parent]
        if not any(i.name==name for i in table.indexes):
            Index(name, *(table.c[field] for field in fields), unique=True)


class KnowledgeProcessingRequestRow(Base):
    __table__ = make(REQUESTS, 'kpr', [col('job_id', pk=True), col('tenant_id'), col('document_id'),
        col('source_version_id'), col('job_type', String(32)), col('idempotency_key', String(128)),
        col('dto_version', SmallInteger), col('canonicalization_version', String(32)),
        col('request_canonical', Text), col('request_fingerprint'), col('configuration_fingerprint'),
        col('source_material_fingerprint'), col('mode', String(16)),
        col('embedding_space_fingerprint', null=True), col('embedding_input_fingerprint', null=True),
        col('execution_policy_canonical', Text), col('execution_policy_fingerprint'), col('enqueue_fingerprint'),
        stamp('created_at', created=True)], [
        uq('uq_kpr_tenant_job','tenant_id','job_id'),
        uq('uq_kpr_key','tenant_id','job_type','idempotency_key'),
        uq('uq_kpr_attempt','tenant_id','job_id','source_version_id','configuration_fingerprint'),
        fk('fk_kpr_job', ['tenant_id','job_id','source_version_id','job_type','idempotency_key'],
           'knowledge_processing_jobs', ['tenant_id','id','source_version_id','job_type','idempotency_key']),
        fk('fk_kpr_source', ['tenant_id','source_version_id','document_id'], 'knowledge_versions', ['tenant_id','id','document_id']),
        check('ck_kpr_version', "dto_version=1 AND canonicalization_version='kp-json-v1' AND job_type='build_index'"),
        check('ck_kpr_mode', "(mode='sparse' AND embedding_space_fingerprint IS NULL AND embedding_input_fingerprint IS NULL) OR (mode='hybrid' AND embedding_space_fingerprint IS NOT NULL AND embedding_input_fingerprint IS NOT NULL)"),
    ], digests=('request_fingerprint','configuration_fingerprint','source_material_fingerprint',
                'embedding_space_fingerprint','embedding_input_fingerprint','execution_policy_fingerprint','enqueue_fingerprint'),
        caps=(('request_canonical',65536),('execution_policy_canonical',8192)))


class KnowledgeProcessingJobStateRow(Base):
    __table__ = make(STATES, 'kps', [col('job_id',pk=True),col('tenant_id'),col('state',String(16)),
        count('claim_count'),count('current_fence_generation'),col('current_attempt_id',null=True),
        col('successful_attempt_id',null=True),stamp('cancel_requested_at',null=True),col('cancel_reason',String(32),null=True),
        stamp('terminal_at',null=True),stamp('last_heartbeat_at',null=True),stamp('job_deadline_at'),
        col('max_attempts',SmallInteger), count('call_limit'),count('embedding_token_limit'),count('vector_byte_limit'),
        *[count(n) for n in ('calls_reserved','calls_consumed','embedding_tokens_reserved','embedding_tokens_consumed',
                           'vector_bytes_reserved','vector_bytes_consumed','observed_elapsed_ms')],
        stamp('created_at',created=True),stamp('updated_at',created=True)], [
        uq('uq_kps_scope','tenant_id','job_id'),
        fk('fk_kps_request',['tenant_id','job_id'],REQUESTS,['tenant_id','job_id']),
        fk('fk_kps_mirror',['tenant_id','job_id','state','claim_count','current_fence_generation'],
           'knowledge_processing_jobs',['tenant_id','id','state','attempt_count','fence_generation']),
        fk('fk_kps_current',['tenant_id','current_attempt_id','job_id','claim_count','current_fence_generation'],
           ATTEMPTS,['tenant_id','id','job_id','attempt_number','fence_generation']),
        fk('fk_kps_success',['tenant_id','successful_attempt_id','job_id'],ATTEMPTS,['tenant_id','id','job_id']),
        check('ck_kps_state', "state IN ('queued','running','succeeded','failed','cancelled')"),
        check('ck_kps_attempts','max_attempts BETWEEN 1 AND 10 AND claim_count <= max_attempts'),
        check('ck_kps_current', "(state='running' AND current_attempt_id IS NOT NULL AND claim_count>0 AND current_fence_generation>0) OR (state<>'running' AND current_attempt_id IS NULL)"),
        check('ck_kps_success', "(state='succeeded' AND successful_attempt_id IS NOT NULL) OR (state<>'succeeded' AND successful_attempt_id IS NULL)"),
        check('ck_kps_terminal', "(state IN ('succeeded','failed','cancelled') AND terminal_at IS NOT NULL) OR (state IN ('queued','running') AND terminal_at IS NULL)"),
        check('ck_kps_cancel', "(cancel_requested_at IS NULL AND cancel_reason IS NULL AND state<>'cancelled') OR (cancel_requested_at IS NOT NULL AND cancel_reason IS NOT NULL AND cancel_reason IN ('owner_cancelled','source_cancelled','document_deleted','tenant_purging'))"),
        check('ck_kps_times', 'updated_at>=created_at AND job_deadline_at>created_at AND (terminal_at IS NULL OR terminal_at>=created_at) AND (terminal_at IS NULL OR cancel_requested_at IS NULL OR terminal_at>=cancel_requested_at)'),
        *[check('ck_kps_'+stem+'_balance',f'{stem}_reserved+{stem}_consumed <= {cap}') for stem,cap in (
            ('calls','call_limit'),('embedding_tokens','embedding_token_limit'),('vector_bytes','vector_byte_limit'))],
    ], counters=('claim_count','current_fence_generation','call_limit','embedding_token_limit','vector_byte_limit',
                  'calls_reserved','calls_consumed','embedding_tokens_reserved','embedding_tokens_consumed',
                  'vector_bytes_reserved','vector_bytes_consumed','observed_elapsed_ms'))


class KnowledgeProcessingAttemptRow(Base):
    __table__ = make(ATTEMPTS, 'kpa', [col('id',pk=True),col('tenant_id'),col('job_id'),col('source_version_id'),
        col('configuration_fingerprint'),col('index_run_id'),col('attempt_number',Integer),col('fence_generation',BigInteger),
        col('worker_login',String(128)),col('worker_instance_id'),col('state',String(16)),
        stamp('started_at'),stamp('lease_expires_at_at_claim'),stamp('finished_at',null=True),
        col('error_code',String(64),null=True),col('failure_class',String(32),null=True),stamp('retry_not_before',null=True),
        *[count(n) for n in ('observed_provider_calls','observed_embedding_tokens','observed_vector_bytes','observed_elapsed_ms')],
        stamp('created_at',created=True)], [
        fk('fk_kpa_request',['tenant_id','job_id','source_version_id','configuration_fingerprint'],REQUESTS,
           ['tenant_id','job_id','source_version_id','configuration_fingerprint']),
        fk('fk_kpa_build',['tenant_id','index_run_id','id','job_id','source_version_id','configuration_fingerprint'],BUILDS,
           ['tenant_id','index_run_id','attempt_id','job_id','source_version_id','configuration_fingerprint']),
        uq('uq_kpa_number','tenant_id','job_id','attempt_number'),uq('uq_kpa_fence','tenant_id','job_id','fence_generation'),
        uq('uq_kpa_run','tenant_id','index_run_id'),
        uq('uq_kpa_build','tenant_id','id','job_id','source_version_id','configuration_fingerprint'),
        uq('uq_kpa_current','tenant_id','id','job_id','attempt_number','fence_generation'),
        uq('uq_kpa_job','tenant_id','id','job_id'),uq('uq_kpa_budget','tenant_id','id','job_id','fence_generation'),
        check('ck_kpa_counter','attempt_number BETWEEN 1 AND 10 AND fence_generation>0'),
        check('ck_kpa_state', "state IN ('running','succeeded','failed','cancelled','lease_expired')"),
        check('ck_kpa_finish', "(state='running' AND finished_at IS NULL AND error_code IS NULL AND failure_class IS NULL AND retry_not_before IS NULL) OR (state<>'running' AND finished_at IS NOT NULL AND finished_at>=started_at)"),
        check('ck_kpa_error', "error_code IS NULL OR error_code IN ('source_invalid','parser_failed','chunker_failed','embedding_failed','configuration_invalid','lease_expired','internal_error')"),
        check('ck_kpa_class', "(state='running') OR (state='succeeded' AND error_code IS NULL AND failure_class IS NULL AND retry_not_before IS NULL) OR (state='failed' AND error_code IS NOT NULL AND failure_class IS NOT NULL AND failure_class IN ('transient','permanent')) OR (state='cancelled' AND failure_class IS NOT NULL AND failure_class='cancelled' AND retry_not_before IS NULL) OR (state='lease_expired' AND error_code IS NOT NULL AND error_code='lease_expired' AND failure_class IS NOT NULL AND failure_class='lease_expired')"),
        check('ck_kpa_retry', "retry_not_before IS NULL OR (state IN ('failed','lease_expired') AND failure_class IN ('transient','lease_expired') AND retry_not_before>=finished_at)"),
        check('ck_kpa_lease','lease_expires_at_at_claim>started_at'),
    ], digests=('configuration_fingerprint',), counters=('attempt_number','fence_generation',
        'observed_provider_calls','observed_embedding_tokens','observed_vector_bytes','observed_elapsed_ms'))


class KnowledgeIndexRunBuildRow(Base):
    __table__ = make(BUILDS,'kib',[col('index_run_id',pk=True),col('tenant_id'),col('attempt_id'),col('job_id'),
        col('source_version_id'),col('configuration_fingerprint'),col('mode',String(16)),
        col('embedding_space_fingerprint',null=True),col('embedding_input_fingerprint',null=True),
        col('storage_policy',String(48)),col('phase',String(16)),col('normalized_text_sha256',null=True),
        col('normalized_artifact_identity_canonical',Text,null=True),col('chunk_plan_canonical',Text,null=True),
        col('chunk_manifest_sha256',null=True),col('embedding_manifest_canonical',Text,null=True),
        col('embedding_manifest_sha256',null=True),count('actual_chunk_count',null=True),count('actual_embedded_count',null=True),
        stamp('completed_at',null=True),col('completion_verifier_version',String(128),null=True),
        col('pgvector_comparison_policy',String(48)),stamp('created_at',created=True)],[
        fk('fk_kib_attempt',['tenant_id','attempt_id','job_id','source_version_id','configuration_fingerprint'],ATTEMPTS,
           ['tenant_id','id','job_id','source_version_id','configuration_fingerprint']),
        fk('fk_kib_request',['tenant_id','job_id','source_version_id','configuration_fingerprint'],REQUESTS,
           ['tenant_id','job_id','source_version_id','configuration_fingerprint']),
        fk('fk_kib_run',['tenant_id','index_run_id','source_version_id','configuration_fingerprint'],'knowledge_index_runs',
           ['tenant_id','id','source_version_id','configuration_fingerprint']),
        uq('uq_kib_attempt','tenant_id','attempt_id'),uq('uq_kib_scope','tenant_id','index_run_id'),
        uq('uq_kib_reverse','tenant_id','index_run_id','attempt_id','job_id','source_version_id','configuration_fingerprint'),
        uq('uq_kib_artifact','tenant_id','index_run_id','embedding_space_fingerprint','embedding_input_fingerprint'),
        check('ck_kib_policies', "storage_policy='binary-authoritative-f32-v1' AND pgvector_comparison_policy='f32-exact-or-signed-zero-v1'"),
        check('ck_kib_mode', "(mode='sparse' AND embedding_space_fingerprint IS NULL AND embedding_input_fingerprint IS NULL) OR (mode='hybrid' AND embedding_space_fingerprint IS NOT NULL AND embedding_input_fingerprint IS NOT NULL)"),
        check('ck_kib_phase', "phase IN ('allocated','planned','complete')"),
        check('ck_kib_plan', "(phase='allocated' AND normalized_text_sha256 IS NULL AND normalized_artifact_identity_canonical IS NULL AND chunk_plan_canonical IS NULL AND chunk_manifest_sha256 IS NULL) OR (phase IN ('planned','complete') AND normalized_text_sha256 IS NOT NULL AND normalized_artifact_identity_canonical IS NOT NULL AND chunk_plan_canonical IS NOT NULL AND chunk_manifest_sha256 IS NOT NULL)"),
        check('ck_kib_complete', "(phase<>'complete' AND actual_chunk_count IS NULL AND actual_embedded_count IS NULL AND completed_at IS NULL AND completion_verifier_version IS NULL AND embedding_manifest_canonical IS NULL AND embedding_manifest_sha256 IS NULL) OR (phase='complete' AND actual_chunk_count IS NOT NULL AND actual_chunk_count>0 AND actual_embedded_count IS NOT NULL AND completed_at IS NOT NULL AND completed_at>=created_at AND completion_verifier_version IS NOT NULL AND actual_embedded_count<=actual_chunk_count AND ((mode='sparse' AND actual_embedded_count=0 AND embedding_manifest_canonical IS NULL AND embedding_manifest_sha256 IS NULL) OR (mode='hybrid' AND actual_embedded_count=actual_chunk_count AND embedding_manifest_canonical IS NOT NULL AND embedding_manifest_sha256 IS NOT NULL)))"),
        check('ck_kib_counts','(actual_chunk_count IS NULL OR actual_chunk_count BETWEEN 0 AND 5000) AND (actual_embedded_count IS NULL OR actual_embedded_count BETWEEN 0 AND 5000)'),
    ], digests=('configuration_fingerprint','embedding_space_fingerprint','embedding_input_fingerprint',
                'normalized_text_sha256','chunk_manifest_sha256','embedding_manifest_sha256'),
        counters=('actual_chunk_count','actual_embedded_count'),caps=(('normalized_artifact_identity_canonical',16384),
            ('chunk_plan_canonical',64*1024*1024),('embedding_manifest_canonical',4*1024*1024)))


class KnowledgeEmbeddingArtifactRow(Base):
    __table__ = make(ARTIFACTS,'kea',[col('embedding_id',pk=True),col('tenant_id'),col('index_run_id'),col('chunk_id'),
        col('model_config_fingerprint'),col('embedding_space_fingerprint'),col('dimensions',Integer),col('input_sha256'),
        col('float32_le',LargeBinary),col('stored_float32_sha256'),col('pgvector_observed_sha256',null=True),
        col('readback_status',String(32)),col('readback_reader_version',String(128),null=True),
        stamp('readback_verified_at',null=True),stamp('created_at',created=True)],[
        fk('fk_kea_embedding',['tenant_id','embedding_id','index_run_id','chunk_id','model_config_fingerprint','dimensions'],
           'knowledge_embeddings',['tenant_id','id','index_run_id','chunk_id','model_config_fingerprint','dimensions']),
        fk('fk_kea_build',['tenant_id','index_run_id','embedding_space_fingerprint','model_config_fingerprint'],BUILDS,
           ['tenant_id','index_run_id','embedding_space_fingerprint','embedding_input_fingerprint']),
        uq('uq_kea_scope','tenant_id','embedding_id'),uq('uq_kea_chunk','tenant_id','index_run_id','chunk_id','model_config_fingerprint'),
        check('ck_kea_dimensions','dimensions BETWEEN 1 AND 16000 AND dimensions=CAST(dimensions AS INTEGER)'),
        check('ck_kea_length',ByteLength(column('float32_le')) == column('dimensions')*4),
        check('ck_kea_verified', "(readback_status='pending' AND pgvector_observed_sha256 IS NULL AND readback_reader_version IS NULL AND readback_verified_at IS NULL) OR (readback_status IN ('exact','signed_zero_equivalent') AND pgvector_observed_sha256 IS NOT NULL AND readback_reader_version IS NOT NULL AND readback_verified_at IS NOT NULL AND readback_verified_at>=created_at AND ((readback_status='exact' AND pgvector_observed_sha256=stored_float32_sha256) OR (readback_status='signed_zero_equivalent' AND pgvector_observed_sha256<>stored_float32_sha256)))"),
    ],digests=('model_config_fingerprint','embedding_space_fingerprint','input_sha256','stored_float32_sha256','pgvector_observed_sha256'))


class KnowledgeProcessingBudgetReservationRow(Base):
    __table__ = make(RESERVATIONS,'kbr',[col('id',pk=True),col('tenant_id'),col('job_id'),col('attempt_id'),
        col('fence_generation',BigInteger),col('operation_kind',String(32)),col('operation_key',String(128)),
        col('operation_fingerprint'),col('state',String(16)),col('calls_ceiling',Integer),
        count('embedding_tokens_ceiling'),count('vector_bytes_ceiling'),count('calls_charged',null=True),
        count('embedding_tokens_charged',null=True),count('vector_bytes_charged',null=True),
        stamp('reserved_at'),stamp('dispatched_at',null=True),stamp('reconciled_at',null=True),
        col('safe_outcome_code',String(32),null=True)],[
        fk('fk_kbr_attempt',['tenant_id','attempt_id','job_id','fence_generation'],ATTEMPTS,['tenant_id','id','job_id','fence_generation']),
        fk('fk_kbr_account',['tenant_id','job_id'],STATES,['tenant_id','job_id']),
        uq('uq_kbr_operation','tenant_id','attempt_id','operation_key'),
        check('ck_kbr_caps', "fence_generation>0 AND calls_ceiling=1 AND embedding_tokens_ceiling>0 AND vector_bytes_ceiling>0 AND operation_kind='embedding.batch-v1'"),
        check('ck_kbr_state', "state IN ('reserved','settled','unknown','released')"),
        check('ck_kbr_charge', '(calls_charged IS NULL OR calls_charged<=calls_ceiling) AND (embedding_tokens_charged IS NULL OR embedding_tokens_charged<=embedding_tokens_ceiling) AND (vector_bytes_charged IS NULL OR vector_bytes_charged<=vector_bytes_ceiling)'),
        check('ck_kbr_shape', "(state='reserved' AND calls_charged IS NULL AND embedding_tokens_charged IS NULL AND vector_bytes_charged IS NULL AND reconciled_at IS NULL AND safe_outcome_code IS NULL) OR (state<>'reserved' AND calls_charged IS NOT NULL AND embedding_tokens_charged IS NOT NULL AND vector_bytes_charged IS NOT NULL AND reconciled_at IS NOT NULL AND reconciled_at>=reserved_at AND ((state='released' AND dispatched_at IS NULL AND calls_charged=0 AND embedding_tokens_charged=0 AND vector_bytes_charged=0 AND safe_outcome_code IS NOT NULL AND safe_outcome_code='not_dispatched') OR (state='unknown' AND dispatched_at IS NOT NULL AND calls_charged=calls_ceiling AND embedding_tokens_charged=embedding_tokens_ceiling AND vector_bytes_charged=vector_bytes_ceiling AND safe_outcome_code IS NOT NULL AND safe_outcome_code IN ('timeout_unknown','provider_error_unknown')) OR (state='settled' AND dispatched_at IS NOT NULL AND calls_charged=1 AND safe_outcome_code IS NOT NULL AND safe_outcome_code='success')))"),
    ],digests=('operation_fingerprint',),counters=('fence_generation','embedding_tokens_ceiling','vector_bytes_ceiling',
                                                'calls_charged','embedding_tokens_charged','vector_bytes_charged'))

for table_name in TABLE_NAMES:
    table=Base.metadata.tables[table_name]
    Index('ix_'+table_name.removeprefix('knowledge_')[:34]+'_tenant',table.c.tenant_id)
Index('uq_kpa_running',KnowledgeProcessingAttemptRow.__table__.c.tenant_id,KnowledgeProcessingAttemptRow.__table__.c.job_id,
      unique=True,postgresql_where=text("state='running'"),sqlite_where=text("state='running'"))
Index('uq_kpa_succeeded',KnowledgeProcessingAttemptRow.__table__.c.tenant_id,KnowledgeProcessingAttemptRow.__table__.c.job_id,
      unique=True,postgresql_where=text("state='succeeded'"),sqlite_where=text("state='succeeded'"))
