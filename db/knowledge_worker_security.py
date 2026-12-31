"""008 immutable security definitions. No connections, credentials or worker execution."""
from types import MappingProxyType

REVISION = '008_knowledge_worker_security'
READER = 'resolv_knowledge_reader'
OWNER = 'resolv_knowledge_security_owner'
HELPER_OWNER = 'resolv_knowledge_binding_reader'
SCHEMA = 'knowledge_security'
DATABASES = ('resolv_be02_m3_fresh', 'resolv_be02_m3_upgrade')
ROLES = (READER, OWNER, HELPER_OWNER)
WORKER_COLUMNS = MappingProxyType({'knowledge_documents': ('id',
                         'tenant_id',
                         'active_version_id',
                         'revision',
                         'deleted',
                         'created_at'),
 'knowledge_versions': ('id',
                        'tenant_id',
                        'document_id',
                        'source_type',
                        'content_digest',
                        'created_at'),
 'knowledge_snapshots': ('id', 'tenant_id', 'page_count', 'status', 'created_at'),
 'knowledge_contents': ('id', 'tenant_id', 'sha256', 'created_at'),
 'knowledge_processing_jobs': ('id',
                               'tenant_id',
                               'source_version_id',
                               'job_type',
                               'state',
                               'attempt_count',
                               'available_at',
                               'lease_expires_at',
                               'fence_generation',
                               'error_code',
                               'created_at',
                               'updated_at'),
 'knowledge_index_runs': ('id',
                          'tenant_id',
                          'source_version_id',
                          'parser_version',
                          'chunker_version',
                          'mode',
                          'embedding_provider',
                          'embedding_model',
                          'embedding_dimensions',
                          'embedding_config_fingerprint',
                          'configuration_fingerprint',
                          'expected_chunk_count',
                          'expected_embedded_chunk_count',
                          'state',
                          'created_at',
                          'ready_at'),
 'knowledge_chunks': ('id',
                      'tenant_id',
                      'source_version_id',
                      'index_run_id',
                      'ordinal',
                      'content_sha256',
                      'token_count',
                      'page_start',
                      'page_end',
                      'offset_start',
                      'offset_end',
                      'offset_basis'),
 'knowledge_embeddings': ('id',
                          'tenant_id',
                          'index_run_id',
                          'chunk_id',
                          'model_config_fingerprint',
                          'dimensions',
                          'created_at'),
 'knowledge_processing_requests': ('job_id',
                                   'tenant_id',
                                   'document_id',
                                   'source_version_id',
                                   'job_type',
                                   'dto_version',
                                   'canonicalization_version',
                                   'request_fingerprint',
                                   'configuration_fingerprint',
                                   'source_material_fingerprint',
                                   'mode',
                                   'embedding_space_fingerprint',
                                   'embedding_input_fingerprint',
                                   'execution_policy_fingerprint',
                                   'enqueue_fingerprint',
                                   'created_at'),
 'knowledge_processing_job_state': ('job_id',
                                    'tenant_id',
                                    'state',
                                    'claim_count',
                                    'current_fence_generation',
                                    'current_attempt_id',
                                    'successful_attempt_id',
                                    'cancel_requested_at',
                                    'cancel_reason',
                                    'terminal_at',
                                    'job_deadline_at',
                                    'max_attempts',
                                    'created_at',
                                    'updated_at'),
 'knowledge_processing_attempts': ('id',
                                   'tenant_id',
                                   'job_id',
                                   'source_version_id',
                                   'configuration_fingerprint',
                                   'index_run_id',
                                   'attempt_number',
                                   'fence_generation',
                                   'state',
                                   'started_at',
                                   'lease_expires_at_at_claim',
                                   'finished_at',
                                   'error_code',
                                   'failure_class',
                                   'retry_not_before',
                                   'created_at'),
 'knowledge_index_run_builds': ('index_run_id',
                                'tenant_id',
                                'attempt_id',
                                'job_id',
                                'source_version_id',
                                'configuration_fingerprint',
                                'mode',
                                'embedding_space_fingerprint',
                                'embedding_input_fingerprint',
                                'storage_policy',
                                'phase',
                                'normalized_text_sha256',
                                'chunk_manifest_sha256',
                                'embedding_manifest_sha256',
                                'actual_chunk_count',
                                'actual_embedded_count',
                                'completed_at',
                                'completion_verifier_version',
                                'pgvector_comparison_policy',
                                'created_at'),
 'knowledge_embedding_artifacts': ('embedding_id',
                                   'tenant_id',
                                   'index_run_id',
                                   'chunk_id',
                                   'model_config_fingerprint',
                                   'embedding_space_fingerprint',
                                   'dimensions',
                                   'input_sha256',
                                   'stored_float32_sha256',
                                   'pgvector_observed_sha256',
                                   'readback_status',
                                   'readback_reader_version',
                                   'readback_verified_at',
                                   'created_at'),
 'knowledge_processing_budget_reservations': ('id',
                                              'tenant_id',
                                              'job_id',
                                              'attempt_id',
                                              'fence_generation',
                                              'operation_kind',
                                              'operation_fingerprint',
                                              'state',
                                              'reserved_at',
                                              'dispatched_at',
                                              'reconciled_at',
                                              'safe_outcome_code')})
TABLES = tuple(WORKER_COLUMNS)
POLICY_NAME = 'knowledge_worker_bound_v1'
REGISTRY_CHECK_NAMES = frozenset('ck_kwb_' + str(n) for n in range(1, 10))
# PostgreSQL PUBLIC defaults can otherwise permit large-object mutation through SELECT.
BLOCKED_CATALOG_ROUTINES = ('lo_create','lo_creat','lo_from_bytea','lo_put','lo_get','lo_open','loread','lowrite',
    'lo_close','lo_lseek','lo_lseek64','lo_tell','lo_tell64','lo_truncate','lo_truncate64',
    'lo_unlink','lo_import','lo_export')

def require_postgresql(conn):
    if conn.dialect.name != 'postgresql':
        raise RuntimeError('Authenticated knowledge worker security is unsupported on this adapter')

def pilot_logins(database):
    if database not in DATABASES:
        raise ValueError('Not an owner-provisioned M3 pilot database')
    prefix = 'resolv_m3f_' if database == DATABASES[0] else 'resolv_m3u_'
    return tuple(prefix + suffix for suffix in ('a1','a2','a3','a4','b1','b2','b3','b4','unbound'))

ALLOWLIST_SQL = r"""GRANT SELECT (id,tenant_id,active_version_id,revision,deleted,created_at)
 ON public.knowledge_documents TO resolv_knowledge_reader;
GRANT SELECT (id,tenant_id,document_id,source_type,content_digest,created_at)
 ON public.knowledge_versions TO resolv_knowledge_reader;
GRANT SELECT (id,tenant_id,page_count,status,created_at)
 ON public.knowledge_snapshots TO resolv_knowledge_reader;
GRANT SELECT (id,tenant_id,sha256,created_at)
 ON public.knowledge_contents TO resolv_knowledge_reader;
GRANT SELECT (id,tenant_id,source_version_id,job_type,state,attempt_count,
 available_at,lease_expires_at,fence_generation,error_code,created_at,updated_at)
 ON public.knowledge_processing_jobs TO resolv_knowledge_reader;
GRANT SELECT (id,tenant_id,source_version_id,parser_version,chunker_version,mode,
 embedding_provider,embedding_model,embedding_dimensions,embedding_config_fingerprint,
 configuration_fingerprint,expected_chunk_count,expected_embedded_chunk_count,state,created_at,ready_at)
 ON public.knowledge_index_runs TO resolv_knowledge_reader;
GRANT SELECT (id,tenant_id,source_version_id,index_run_id,ordinal,content_sha256,
 token_count,page_start,page_end,offset_start,offset_end,offset_basis)
 ON public.knowledge_chunks TO resolv_knowledge_reader;
GRANT SELECT (id,tenant_id,index_run_id,chunk_id,model_config_fingerprint,dimensions,created_at)
 ON public.knowledge_embeddings TO resolv_knowledge_reader;
GRANT SELECT (job_id,tenant_id,document_id,source_version_id,job_type,dto_version,
 canonicalization_version,request_fingerprint,configuration_fingerprint,source_material_fingerprint,
 mode,embedding_space_fingerprint,embedding_input_fingerprint,execution_policy_fingerprint,
 enqueue_fingerprint,created_at)
 ON public.knowledge_processing_requests TO resolv_knowledge_reader;
GRANT SELECT (job_id,tenant_id,state,claim_count,current_fence_generation,current_attempt_id,
 successful_attempt_id,cancel_requested_at,cancel_reason,terminal_at,job_deadline_at,max_attempts,
 created_at,updated_at)
 ON public.knowledge_processing_job_state TO resolv_knowledge_reader;
GRANT SELECT (id,tenant_id,job_id,source_version_id,configuration_fingerprint,index_run_id,
 attempt_number,fence_generation,state,started_at,lease_expires_at_at_claim,finished_at,
 error_code,failure_class,retry_not_before,created_at)
 ON public.knowledge_processing_attempts TO resolv_knowledge_reader;
GRANT SELECT (index_run_id,tenant_id,attempt_id,job_id,source_version_id,
 configuration_fingerprint,mode,embedding_space_fingerprint,embedding_input_fingerprint,
 storage_policy,phase,normalized_text_sha256,chunk_manifest_sha256,embedding_manifest_sha256,
 actual_chunk_count,actual_embedded_count,completed_at,completion_verifier_version,
 pgvector_comparison_policy,created_at)
 ON public.knowledge_index_run_builds TO resolv_knowledge_reader;
GRANT SELECT (embedding_id,tenant_id,index_run_id,chunk_id,model_config_fingerprint,
 embedding_space_fingerprint,dimensions,input_sha256,stored_float32_sha256,
 pgvector_observed_sha256,readback_status,readback_reader_version,readback_verified_at,created_at)
 ON public.knowledge_embedding_artifacts TO resolv_knowledge_reader;
GRANT SELECT (id,tenant_id,job_id,attempt_id,fence_generation,operation_kind,
 operation_fingerprint,state,reserved_at,dispatched_at,reconciled_at,safe_outcome_code)
 ON public.knowledge_processing_budget_reservations TO resolv_knowledge_reader;"""

REGISTRY_SQL = r"""CREATE TABLE knowledge_security.worker_bindings (
 login_oid oid PRIMARY KEY,
 login_name name NOT NULL UNIQUE,
 tenant_id varchar(64) NOT NULL REFERENCES public.tenants(id) ON UPDATE NO ACTION ON DELETE NO ACTION,
 binding_generation bigint NOT NULL CONSTRAINT ck_kwb_1 CHECK (binding_generation>0),
 predecessor_login_oid oid,
 issue_reason text NOT NULL CONSTRAINT ck_kwb_2 CHECK (issue_reason IN ('initial','rotation')),
 change_ref varchar(128) NOT NULL CONSTRAINT ck_kwb_3 CHECK (change_ref ~ '^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$'),
 created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
 created_by name NOT NULL DEFAULT SESSION_USER,
 valid_until timestamptz NOT NULL,
 state text NOT NULL DEFAULT 'active' CONSTRAINT ck_kwb_4 CHECK (state IN ('active','revoked')),
 revoked_at timestamptz,
 revoked_by name,
 revoke_reason text,
 UNIQUE (tenant_id,login_oid),
 UNIQUE (tenant_id,binding_generation),
 FOREIGN KEY (tenant_id,predecessor_login_oid)
  REFERENCES knowledge_security.worker_bindings(tenant_id,login_oid)
  ON UPDATE NO ACTION ON DELETE NO ACTION,
 CONSTRAINT ck_kwb_5 CHECK (tenant_id ~ '^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$'),
 CONSTRAINT ck_kwb_6 CHECK (login_name::text ~ '^resolv_m3[fu]_([ab][1-9][0-9]{0,2}|unbound)$'),
 CONSTRAINT ck_kwb_7 CHECK (valid_until>created_at AND valid_until<=created_at+interval '24 hours'),
 CONSTRAINT ck_kwb_8 CHECK ((issue_reason='initial' AND predecessor_login_oid IS NULL)
     OR (issue_reason='rotation' AND predecessor_login_oid IS NOT NULL AND predecessor_login_oid<>login_oid)),
 CONSTRAINT ck_kwb_9 CHECK ((state='active' AND revoked_at IS NULL AND revoked_by IS NULL AND revoke_reason IS NULL)
     OR (state='revoked' AND revoked_at IS NOT NULL AND revoked_by IS NOT NULL AND revoked_at>=created_at AND revoke_reason IS NOT NULL
         AND revoke_reason IN ('rotation_complete','owner_revoked','credential_expired',
                              'tenant_paused','tenant_purging','qualification_cleanup')))
);
CREATE INDEX ix_worker_bindings_tenant_state
 ON knowledge_security.worker_bindings(tenant_id,state);
REVOKE ALL ON knowledge_security.worker_bindings FROM PUBLIC,resolv_knowledge_reader;
GRANT SELECT ON knowledge_security.worker_bindings TO resolv_knowledge_binding_reader;
ALTER TABLE knowledge_security.worker_bindings ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_security.worker_bindings FORCE ROW LEVEL SECURITY;
CREATE POLICY binding_owner ON knowledge_security.worker_bindings
 FOR ALL TO resolv_knowledge_security_owner USING (true) WITH CHECK (true);
CREATE POLICY binding_self ON knowledge_security.worker_bindings
 FOR SELECT TO resolv_knowledge_binding_reader
 USING (state='active' AND login_name=SESSION_USER
   AND login_oid=(SELECT r.oid FROM pg_catalog.pg_roles r WHERE r.rolname=SESSION_USER));"""

GUARD_SQL = r"""CREATE FUNCTION knowledge_security.guard_worker_binding_v1() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER
SET search_path=pg_catalog,pg_temp AS $guard$
DECLARE
 last_generation bigint;
 last_oid oid;
 active_count bigint;
 valid_login boolean;
BEGIN
 IF current_setting('transaction_isolation') <> 'serializable' THEN
  RAISE EXCEPTION USING ERRCODE='25001',MESSAGE='binding provisioning requires SERIALIZABLE';
 END IF;
 IF TG_OP IN ('DELETE','TRUNCATE') THEN
  RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='binding deletion disabled';
 END IF;
 IF CURRENT_USER <> 'resolv_knowledge_security_owner' THEN
  RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='binding administration denied';
 END IF;
 IF TG_OP='UPDATE' THEN
  IF OLD.state<>'active' OR NEW.state<>'revoked'
    OR NEW.revoked_at IS DISTINCT FROM statement_timestamp()
    OR NEW.revoked_by IS DISTINCT FROM SESSION_USER
    OR ROW(NEW.login_oid,NEW.login_name,NEW.tenant_id,NEW.binding_generation,
           NEW.predecessor_login_oid,NEW.issue_reason,NEW.change_ref,NEW.created_at,NEW.created_by,NEW.valid_until)
       IS DISTINCT FROM
       ROW(OLD.login_oid,OLD.login_name,OLD.tenant_id,OLD.binding_generation,
           OLD.predecessor_login_oid,OLD.issue_reason,OLD.change_ref,OLD.created_at,OLD.created_by,OLD.valid_until) THEN
   RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='binding is immutable or terminal';
  END IF;
  RETURN NEW;
 END IF;
 IF NEW.state<>'active' OR NEW.revoked_at IS NOT NULL OR NEW.revoked_by IS NOT NULL OR NEW.revoke_reason IS NOT NULL
    OR NEW.created_by IS DISTINCT FROM SESSION_USER
    OR NEW.created_at IS DISTINCT FROM statement_timestamp() THEN
  RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='invalid initial binding';
 END IF;
 PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(NEW.tenant_id,18503));
 SELECT b.binding_generation,b.login_oid INTO last_generation,last_oid
 FROM knowledge_security.worker_bindings b WHERE b.tenant_id=NEW.tenant_id
 ORDER BY b.binding_generation DESC LIMIT 1;
 SELECT count(*) INTO active_count FROM knowledge_security.worker_bindings b
 WHERE b.tenant_id=NEW.tenant_id AND b.state='active';
 IF active_count>=2 OR NEW.binding_generation<>coalesce(last_generation,0)+1
    OR (last_generation IS NULL AND NEW.issue_reason<>'initial')
    OR (last_generation IS NOT NULL AND
       (NEW.issue_reason<>'rotation' OR NEW.predecessor_login_oid IS DISTINCT FROM last_oid)) THEN
  RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='binding generation or overlap denied';
 END IF;
 SELECT EXISTS (
  SELECT 1 FROM pg_catalog.pg_roles r JOIN pg_catalog.pg_roles g
    ON g.rolname='resolv_knowledge_reader'
  WHERE r.oid=NEW.login_oid AND r.rolname=NEW.login_name
    AND r.rolcanlogin=false AND r.rolinherit AND NOT r.rolsuper AND NOT r.rolbypassrls
    AND NOT r.rolcreaterole AND NOT r.rolcreatedb AND NOT r.rolreplication
    AND r.rolconnlimit=2 AND r.rolvaliduntil=NEW.valid_until
    AND ((current_database()='resolv_be02_m3_fresh' AND r.rolname::text ~ '^resolv_m3f_')
      OR (current_database()='resolv_be02_m3_upgrade' AND r.rolname::text ~ '^resolv_m3u_'))
    AND (SELECT count(*) FROM pg_catalog.pg_auth_members m WHERE m.member=r.oid)=1
    AND EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member=r.oid
      AND m.roleid=g.oid AND m.inherit_option AND NOT m.set_option AND NOT m.admin_option)
    AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member=g.oid OR m.roleid=r.oid)
    AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_db_role_setting s WHERE s.setrole=r.oid)
 ) INTO valid_login;
 IF NOT valid_login OR NOT EXISTS (
  SELECT 1 FROM public.tenants t WHERE t.id=NEW.tenant_id
   AND t.killed_at IS NULL AND t.purge_requested_at IS NULL) THEN
  RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='principal or tenant not eligible';
 END IF;
 RETURN NEW;
END;
$guard$;
REVOKE ALL ON FUNCTION knowledge_security.guard_worker_binding_v1() FROM PUBLIC;
CREATE TRIGGER binding_row_guard BEFORE INSERT OR UPDATE OR DELETE
 ON knowledge_security.worker_bindings FOR EACH ROW
 EXECUTE FUNCTION knowledge_security.guard_worker_binding_v1();
CREATE TRIGGER binding_truncate_guard BEFORE TRUNCATE
 ON knowledge_security.worker_bindings FOR EACH STATEMENT
 EXECUTE FUNCTION knowledge_security.guard_worker_binding_v1();"""

SCOPE_SQL = r"""CREATE FUNCTION knowledge_security.worker_scope_v1()
 RETURNS TABLE (tenant_id varchar(64),login_oid oid,binding_generation bigint)
LANGUAGE sql STABLE SECURITY DEFINER PARALLEL UNSAFE
SET search_path=pg_catalog,pg_temp AS $scope$
 SELECT b.tenant_id,b.login_oid,b.binding_generation
 FROM knowledge_security.worker_bindings b
 JOIN pg_catalog.pg_roles r ON r.oid=b.login_oid AND r.rolname=b.login_name
 JOIN pg_catalog.pg_roles g ON g.rolname='resolv_knowledge_reader'
 JOIN public.tenants t ON t.id=b.tenant_id
 WHERE b.login_name=SESSION_USER AND b.state='active'
  AND r.rolcanlogin AND r.rolinherit AND NOT r.rolsuper AND NOT r.rolbypassrls
  AND NOT r.rolcreaterole AND NOT r.rolcreatedb AND NOT r.rolreplication
  AND r.rolconnlimit=2 AND r.rolvaliduntil=b.valid_until
  AND statement_timestamp()<b.valid_until
  AND t.killed_at IS NULL AND t.purge_requested_at IS NULL
  AND ((current_database()='resolv_be02_m3_fresh' AND r.rolname::text ~ '^resolv_m3f_')
    OR (current_database()='resolv_be02_m3_upgrade' AND r.rolname::text ~ '^resolv_m3u_'))
  AND (SELECT count(*) FROM pg_catalog.pg_auth_members m WHERE m.member=r.oid)=1
  AND EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member=r.oid
    AND m.roleid=g.oid AND m.inherit_option AND NOT m.set_option AND NOT m.admin_option)
  AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member=g.oid OR m.roleid=r.oid)
  AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_db_role_setting s WHERE s.setrole=r.oid);
$scope$;
REVOKE ALL ON FUNCTION knowledge_security.worker_scope_v1() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION knowledge_security.worker_scope_v1() TO resolv_knowledge_reader;"""

POLICY_SQL = r"""DO $policies$
DECLARE relation_name text;
BEGIN
 FOREACH relation_name IN ARRAY ARRAY[
  'knowledge_documents','knowledge_versions','knowledge_snapshots','knowledge_contents',
  'knowledge_processing_jobs','knowledge_index_runs','knowledge_chunks','knowledge_embeddings',
  'knowledge_processing_requests','knowledge_processing_job_state','knowledge_processing_attempts',
  'knowledge_index_run_builds','knowledge_embedding_artifacts','knowledge_processing_budget_reservations']
 LOOP
  EXECUTE pg_catalog.format($policy$
   CREATE POLICY knowledge_worker_bound_v1 ON public.%I
   AS RESTRICTIVE FOR ALL TO resolv_knowledge_reader
   USING (tenant_id = (SELECT s.tenant_id FROM knowledge_security.worker_scope_v1() s)
     AND tenant_id = NULLIF(pg_catalog.current_setting('app.tenant_id',true),''))
   WITH CHECK (tenant_id = (SELECT s.tenant_id FROM knowledge_security.worker_scope_v1() s)
     AND tenant_id = NULLIF(pg_catalog.current_setting('app.tenant_id',true),''))
  $policy$,relation_name);
 END LOOP;
END;
$policies$;"""
