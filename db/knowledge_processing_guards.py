"""M2-C DML guards. No execution authority, dispatch or readiness opt-in."""
from sqlalchemy import text
from db.knowledge_processing_models import REQUESTS, STATES, ATTEMPTS, BUILDS, ARTIFACTS, RESERVATIONS

ROOTS=('knowledge_processing_jobs','knowledge_index_runs','knowledge_chunks','knowledge_embeddings')
SIDE=(REQUESTS,STATES,ATTEMPTS,BUILDS,ARTIFACTS,RESERVATIONS)
ALL=ROOTS+SIDE


def _json(dialect, expression, path):
    if dialect=='postgresql':
        return f"(({expression})::jsonb #>> '{{{','.join(path)}}}')"
    return f"json_extract({expression}, '$.{'.'.join(path)}')"


def guard_rules(table,operation,dialect):
    """Conditions returning true reject the DML. All identifiers are static metadata."""
    from db.session import Base
    rules=[]
    add=lambda condition,reason: rules.append((condition,reason))
    exists=lambda parent,where:f'EXISTS (SELECT 1 FROM {parent} p WHERE {where})'
    distinct=lambda a,b:f'({a} IS DISTINCT FROM {b})' if dialect=='postgresql' else f'({a} IS NOT {b})'
    if operation=='DELETE':
        add('1=1','M2 deletion is disabled; reviewed purge capability required')
        return rules
    if dialect=='postgresql':
        add(f"current_user <> (SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid='public.{table}'::regclass)",
            'M2 graph mutation requires controlled schema owner')
    else:
        add('(SELECT foreign_keys FROM pragma_foreign_keys)=0','M2 owned writes require native deferred foreign keys')
    owner_table = {ROOTS[0]:(REQUESTS,'job_id','id'), ROOTS[1]:(BUILDS,'index_run_id','id'),
                   ROOTS[2]:(BUILDS,'index_run_id','index_run_id'), ROOTS[3]:(BUILDS,'index_run_id','index_run_id')}
    if operation=='UPDATE':
        if table in (REQUESTS,ARTIFACTS,RESERVATIONS):
            add('1=1','M2 immutable evidence or accounting updates disabled')
            return rules
        if table in owner_table:
            parent,key,local=owner_table[table]
            add('NOT '+exists(parent,f'p.tenant_id=OLD.tenant_id AND p.{key}=OLD.{local}'),'unowned 006 records are immutable')
        mutable={ROOTS[0]:{'state','attempt_count','fence_generation','lease_owner','lease_expires_at','available_at','error_code','updated_at'},
            ROOTS[1]:{'state','ready_at','expected_chunk_count','expected_embedded_chunk_count'},
            STATES:{'state','claim_count','current_fence_generation','current_attempt_id','successful_attempt_id',
                    'cancel_requested_at','cancel_reason','terminal_at','updated_at'},
            ATTEMPTS:{'state','finished_at','error_code','failure_class','retry_not_before'},
            BUILDS:{'phase','normalized_text_sha256','normalized_artifact_identity_canonical','chunk_plan_canonical','chunk_manifest_sha256'},
        }.get(table,set())
        fields=[c.name for c in Base.metadata.tables[table].columns if c.name not in mutable]
        add(' OR '.join(distinct('NEW.'+field,'OLD.'+field) for field in fields),'M2 immutable ownership/configuration/evidence changed')
        if table==ATTEMPTS:
            add("OLD.state<>'running'",'terminal attempt immutable')
        if table==BUILDS:
            add("OLD.phase<>'allocated'",'planned manifest is immutable')
        if table==ROOTS[1]:
            add("OLD.state<>'building'",'closed run immutable')
    if table==REQUESTS:
        add(exists(ROOTS[0],'p.id=NEW.job_id'),'retrospective job ownership forbidden')
        body='NEW.request_canonical'
        for field,path in {'document_id':('source','document_id'),'source_version_id':('source','source_version_id'),
                           'job_type':('job_type',),'idempotency_key':('idempotency_key',),'mode':('config','mode')}.items():
            add(distinct('NEW.'+field,_json(dialect,body,path)),'request JSON/column mismatch')
        add('NOT '+exists('knowledge_versions','p.id=NEW.source_version_id AND p.tenant_id=NEW.tenant_id AND p.document_id=NEW.document_id'),
            'request source/tenant/document mismatch')
    elif table==STATES:
        add("NEW.state='succeeded'",'success disabled until qualified finalizer')
        if operation=='INSERT':
            add("NEW.state<>'queued' OR NEW.claim_count<>0 OR NEW.current_fence_generation<>0",'new account must be queued')
        for field in ('calls_reserved','calls_consumed','embedding_tokens_reserved','embedding_tokens_consumed',
                      'vector_bytes_reserved','vector_bytes_consumed','observed_elapsed_ms'):
            add(f'NEW.{field}<>0','execution accounting disabled')
        add('NEW.last_heartbeat_at IS NOT NULL','lease execution disabled')
        add('NOT '+exists(REQUESTS,'p.job_id=NEW.job_id AND p.tenant_id=NEW.tenant_id'),'account request missing')
        # Immutable snapshot caps are compared to the canonical request; SQL checks
        # do not certify canonicalization/fingerprint preimages (pure codec does).
        for field,path in {'call_limit':('config','limits','provider_calls'),
                           'embedding_token_limit':('config','limits','total_embedding_tokens'),
                           'vector_byte_limit':('config','limits','total_vector_bytes')}.items():
            expected=_json(dialect,'p.request_canonical',path)
            add('NOT '+exists(REQUESTS,f"p.job_id=NEW.job_id AND p.tenant_id=NEW.tenant_id AND NEW.{field}=CASE WHEN p.mode='sparse' THEN 0 ELSE CAST({expected} AS BIGINT) END"),'account budget snapshot mismatch')
        maximum=_json(dialect,'p.execution_policy_canonical',('max_attempts',))
        add('NOT '+exists(REQUESTS,f'p.job_id=NEW.job_id AND p.tenant_id=NEW.tenant_id AND NEW.max_attempts=CAST({maximum} AS INTEGER)'),
            'retry policy snapshot mismatch')
    elif table==ATTEMPTS:
        add("NEW.state='succeeded'",'attempt success disabled')
        if operation=='INSERT':
            add("NEW.state<>'running'",'attempt qualification starts running')
            add('NOT '+exists(STATES,'p.tenant_id=NEW.tenant_id AND p.job_id=NEW.job_id AND p.state=\'running\' AND p.current_attempt_id=NEW.id AND p.claim_count=NEW.attempt_number AND p.current_fence_generation=NEW.fence_generation'),
                'current attempt mirror mismatch')
            add('NOT '+exists(ROOTS[0],"p.tenant_id=NEW.tenant_id AND p.id=NEW.job_id AND p.state='running' AND p.lease_owner=NEW.worker_instance_id"),
                'claim owner mismatch')
        for field in ('observed_provider_calls','observed_embedding_tokens','observed_vector_bytes','observed_elapsed_ms'):
            add(f'NEW.{field}<>0','attempt execution accounting disabled')
    elif table==BUILDS:
        if operation=='INSERT':
            add(exists(ROOTS[1],'p.id=NEW.index_run_id'),'retrospective run ownership forbidden')
            add("NEW.phase<>'allocated'",'new build must be allocated')
        add("NEW.phase='complete' OR NEW.actual_chunk_count IS NOT NULL OR NEW.actual_embedded_count IS NOT NULL OR NEW.completed_at IS NOT NULL OR NEW.completion_verifier_version IS NOT NULL OR NEW.embedding_manifest_canonical IS NOT NULL OR NEW.embedding_manifest_sha256 IS NOT NULL",'completion disabled')
        add('NOT '+exists(REQUESTS,'p.tenant_id=NEW.tenant_id AND p.job_id=NEW.job_id AND p.mode=NEW.mode AND '+
            ('p.embedding_space_fingerprint IS NOT DISTINCT FROM NEW.embedding_space_fingerprint AND p.embedding_input_fingerprint IS NOT DISTINCT FROM NEW.embedding_input_fingerprint'
             if dialect=='postgresql' else 'p.embedding_space_fingerprint IS NEW.embedding_space_fingerprint AND p.embedding_input_fingerprint IS NEW.embedding_input_fingerprint')),'build embedding identity mismatch')
    elif table==ARTIFACTS:
        add(exists(ROOTS[3],'p.id=NEW.embedding_id'),'retrospective embedding evidence forbidden')
        add("NEW.readback_status<>'pending' OR NEW.pgvector_observed_sha256 IS NOT NULL OR NEW.readback_reader_version IS NOT NULL OR NEW.readback_verified_at IS NOT NULL",'readback verification transition disabled')
    elif table==RESERVATIONS:
        add("NEW.state<>'reserved' OR NEW.dispatched_at IS NOT NULL OR NEW.reconciled_at IS NOT NULL OR NEW.calls_charged IS NOT NULL OR NEW.embedding_tokens_charged IS NOT NULL OR NEW.vector_bytes_charged IS NOT NULL",'dispatch and accounting disabled')
        add('NOT '+exists(REQUESTS,"p.tenant_id=NEW.tenant_id AND p.job_id=NEW.job_id AND p.mode='hybrid'"),'sparse jobs cannot reserve embedding calls')
    elif table==ROOTS[0]:
        add("NEW.state='succeeded'",'job success disabled')
        if operation=='INSERT':
            add("NEW.state<>'queued' OR NEW.attempt_count<>0 OR NEW.fence_generation<>0",'new job must be queued')
            add('NOT '+exists(REQUESTS,'p.job_id=NEW.id AND p.tenant_id=NEW.tenant_id AND p.source_version_id=NEW.source_version_id AND p.job_type=NEW.job_type AND p.idempotency_key=NEW.idempotency_key'),
                'job requires preallocated request')
            add('NOT '+exists(STATES,"p.job_id=NEW.id AND p.tenant_id=NEW.tenant_id AND p.state='queued'"),'job requires state sidecar')
    elif table==ROOTS[1]:
        add("NEW.state='ready' OR NEW.ready_at IS NOT NULL",'ready index transition disabled')
        add('NOT '+exists(BUILDS,'p.tenant_id=NEW.tenant_id AND p.index_run_id=NEW.id AND p.source_version_id=NEW.source_version_id AND p.configuration_fingerprint=NEW.configuration_fingerprint'),
            'run requires owned build')
        if operation=='INSERT':
            add("NEW.state<>'building' OR NEW.expected_chunk_count<>0 OR NEW.expected_embedded_chunk_count<>0",'new run must be empty building state')
        for field,path in {'parser_version':('config','parser','identity','version'),
                           'chunker_version':('config','chunker','identity','version'),'mode':('config','mode')}.items():
            value=_json(dialect,'r.request_canonical',path)
            add(f'NOT EXISTS (SELECT 1 FROM {BUILDS} b JOIN {REQUESTS} r ON r.job_id=b.job_id AND r.tenant_id=b.tenant_id WHERE b.index_run_id=NEW.id AND b.tenant_id=NEW.tenant_id AND '+
                ('NEW.'+field+' IS NOT DISTINCT FROM '+value if dialect=='postgresql' else 'NEW.'+field+' IS '+value)+')',
                'run parser/chunker/mode config mismatch')
        for field,path,cast in [('embedding_provider',('provider_adapter',),False),('embedding_model',('model_identifier',),False),
                                ('embedding_dimensions',('dimensions',),True)]:
            value=_json(dialect,'r.request_canonical',('config','embedding','space')+path)
            if cast: value=f'CAST({value} AS INTEGER)'
            compare=('NEW.'+field+' IS NOT DISTINCT FROM '+value if dialect=='postgresql' else 'NEW.'+field+' IS '+value)
            add(f'NOT EXISTS (SELECT 1 FROM {BUILDS} b JOIN {REQUESTS} r ON r.job_id=b.job_id AND r.tenant_id=b.tenant_id WHERE b.index_run_id=NEW.id AND b.tenant_id=NEW.tenant_id AND ({compare}))',
                'run model configuration mismatch')
        add('NOT '+exists(BUILDS,'p.index_run_id=NEW.id AND p.tenant_id=NEW.tenant_id AND '+
            ('p.embedding_input_fingerprint IS NOT DISTINCT FROM NEW.embedding_config_fingerprint' if dialect=='postgresql' else 'p.embedding_input_fingerprint IS NEW.embedding_config_fingerprint')),
            'run input config mismatch')
    elif table in ROOTS[2:]:
        add('NOT '+exists(BUILDS,'p.tenant_id=NEW.tenant_id AND p.index_run_id=NEW.index_run_id'),'artifact requires owned run')
        add('NOT '+exists(ROOTS[1],"p.tenant_id=NEW.tenant_id AND p.id=NEW.index_run_id AND p.state='building'"),'artifact parent is closed')
        if table==ROOTS[3]:
            add('NOT '+exists(ARTIFACTS,'p.embedding_id=NEW.id AND p.tenant_id=NEW.tenant_id AND p.index_run_id=NEW.index_run_id AND p.chunk_id=NEW.chunk_id AND p.dimensions=NEW.dimensions AND p.model_config_fingerprint=NEW.model_config_fingerprint'),
                'embedding requires binary evidence')
    return rules


def install_guards(conn):
    dialect=conn.dialect.name
    for table in ALL:
        for operation in ('INSERT','UPDATE','DELETE'):
            name='m2_'+table.removeprefix('knowledge_')[:33]+'_'+operation.lower()
            rules=guard_rules(table,operation,dialect)
            if dialect=='sqlite':
                body=' '.join("SELECT RAISE(ABORT,'"+reason.replace("'","''")+"') WHERE "+condition+';' for condition,reason in rules)
                conn.exec_driver_sql(f'CREATE TRIGGER {name} BEFORE {operation} ON {table} BEGIN {body} END')
            else:
                fn=name+'_fn'
                body=' '.join("IF "+condition+" THEN RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='"+reason.replace("'","''")+"'; END IF;" for condition,reason in rules)
                conn.exec_driver_sql(f"CREATE FUNCTION public.{fn}() RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog,public AS $$ BEGIN {body} RETURN NEW; END $$")
                conn.exec_driver_sql(f'CREATE TRIGGER {name} BEFORE {operation} ON public.{table} FOR EACH ROW EXECUTE FUNCTION public.{fn}()')


def guard_names():
    return tuple('m2_'+table.removeprefix('knowledge_')[:33]+'_'+op for table in ALL for op in ('insert','update','delete'))
