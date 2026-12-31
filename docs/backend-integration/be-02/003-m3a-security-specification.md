# BE-02.03 M3-A executable security specification

Status: **finalized proposal for owner review; no SQL/commands executed**. Baseline: accepted M2 `ee42902c6f418028ace232199e45ed270d14168e`. Decisions are recorded separately in [003-m3a-decisions.md](003-m3a-decisions.md); the [original design](003-m3-worker-security-design.md) remains historical evidence. This specification narrows its initial payload grants and resolves the review findings. M3-B and migration 008 implementation remain unauthorized.

“Executable” means concrete proposed PostgreSQL 18 definitions and commands suitable for later implementation/qualification. It does not mean SQL has been parsed or run against a server. Only documentation/source/ref/preservation checks occur in M3-A. Every object below belongs in a separately reviewed future migration/provisioning plan, not in the runtime today.

## 1. Pilot environment, trust and limits

Use a **new dedicated PostgreSQL 18 cluster**, proposed name `resolv_be02_m3`, loopback port **55433**, containing only `resolv_be02_m3_fresh` and `resolv_be02_m3_upgrade` plus standard administrative/template databases. Never reuse or modify port 55432, hosted databases, developer SQLite, the earlier lab/schema-test/M2 databases, their logins or their cluster-wide defaults. A shared-cluster alternative is blocked until owner reviews equivalent HBA/ACL isolation; application admission checks alone are not an alternative.

Roles and SQL ownership are trusted administrative prerequisites. A hostile worker may send arbitrary SQL under its own credential and change GUCs; it still cannot widen table/column access, binding or home database. A trusted superuser/schema owner can change this boundary and remains outside the adversary model. Within-tenant metadata exposure and already disclosed data are not retractable. No identity, source text or credential is inferred from role/application names.

| Provisional bound | Pilot setting and enforcement |
| --- | --- |
| Tenant count | At most 4 operator-approved synthetic tenants. This admission limit is operational; it is not a production scaling claim. |
| Credentials | One normal active login/tenant/home DB, up to two active during explicitly approved rotation. Database guard caps active bindings at two. |
| Credential lifetime | At most 24 hours from binding creation; explicit PostgreSQL VALID UNTIL and equal registry expiry; no automatic renewal or in-place password rotation. |
| Rotation overlap | At most 10 minutes operationally; old binding has its expiry shortened only by revocation, never edited. At overlap deadline operator revokes/NOLOGIN/terminates old sessions. No claim of automatic enforcement by a background worker. |
| Connections | Login CONNECTION LIMIT 2; one process/login, QueuePool size 1, max_overflow 0, 5-second wait; second connection reserved for independent security probe only. With 4 tenant/home-database bindings and overlap, maximum 16 bound-worker connections; two unbound negative-test identities add at most 4. Reserve at most 8 administrative/test connections in a cluster configured for 32 total connections. |
| Pool/transaction lifetime | Physical connection recycled after at most 5 minutes; transaction wall deadline 5 seconds; statement timeout 2 seconds, lock timeout 250 ms, idle-in-transaction timeout 5 seconds, PostgreSQL transaction timeout 5 seconds. Adapter rolls back/discards on expiry; mutable GUCs are cooperative controls, not hostile-client revocation barriers. |
| Discovery | One explicit read page, <=25 rows, stable `(available_at,id)` cursor, <=64 KiB encoded metadata response; no polling loop. Client limit/byte caps cannot restrict a hostile tenant's repeated authorized metadata SELECT. No global discovery. |
| Connect/auth | 5-second connect deadline; direct TCP loopback SCRAM only for synthetic workers. Remote/production TLS and external poolers remain unqualified. |

All numbers are provisional qualification configuration. PostgreSQL limits and adapter limits serve different purposes. Scaling requires credential/role lifecycle automation, connection/resource measurements and a separately reviewed dispatcher; no shared super-login or tenant-switching pool is an implicit fallback.

## 2. Exact initial worker column allowlist

The following SQL is the complete worker relation privilege envelope. There is no GRANT SELECT ON TABLE, grant option, DML/sequence/MAINTAIN/DDL privilege or default grant to workers. Every existing/future unlisted column and relation is denied. Permission tests must compare effective column privileges, not just table ACLs. Explicitly granting all safe columns of a table still does not authorize new columns added later.

```sql
GRANT SELECT (id,tenant_id,active_version_id,revision,deleted,created_at)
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
 ON public.knowledge_processing_budget_reservations TO resolv_knowledge_reader;
```

Especially denied: `knowledge_contents.pdf`, `chunks_json`; document title/snapshot filename/error; job lease-owner/idempotency-key; request idempotency-key and both canonical payloads; chunk text/section/provenance/search representation; embeddings vector; build artifact descriptor/chunk plan/embedding manifest text; artifact `float32_le`; attempt worker identifiers; reservation operation key and accounting counters not needed by discovery. No worker SELECT on `tenants`, security/owner/API-key/customer-session tables, views, materialized/foreign tables, large objects, extension tables, tenant-pauses, unrelated schemas or operational monitoring roles. Database catalogs expose ordinary PostgreSQL non-secret metadata; catalog secrecy is not promised.

### Legacy JSON and separately bounded source qualification

Source audit: `controlplane/knowledge.py:140–148` serializes chunk text/metadata and optionally adds `embedding` arrays; line 291 retains `source_text` for text ingestion. `rag/managed.py` reads those vectors. Thus `chunks_json` is neither metadata-only nor a guaranteed original-source text format. JSON subfield projection would still require raw column access and let arbitrary SQL read everything; it is denied.

Migration 008 includes **no source-payload grant or source-reader helper**. A separately authorized synthetic source-boundary test extension may later expose only original PDF bytes: one exact tenant/source ID, one read, <=1 MiB, <=2 seconds, max two reads/test, with `octet_length` and source/version association evaluated in the same statement/snapshot as bytes. It would require a separate read-only, argument-validated definer with its own least-privilege owner and RLS; a raw PDF column grant cannot enforce those bounds against arbitrary SQL and is rejected. Exact retained text materialization needs its own original-source/provenance contract, not reconstructing chunks. This extension is not part of 008 and cannot be enabled by a flag. Metadata-only M3 acceptance must not claim source-payload isolation was qualified.

## 3. Rotation and principal invariants

One login/OID/name binds once to one tenant in one home database. Per-home-database registry has PK login_oid and UNIQUE login_name, `(tenant_id,login_oid)` and `(tenant_id,binding_generation)`. There is **no UNIQUE tenant_id**: two authorized identities for the same tenant may coexist during rotation. Home-database CONNECT ACL/HBA fixes each login to one database, so the same worker principal cannot authenticate to a second database with a different binding.

Under a tenant advisory transaction lock, generation is exactly one greater than the highest retained generation, starting at 1; never reuse, decrement or reset it. Initial issuance requires no earlier row. Every subsequent issuance is rotation, references the immediately preceding identity for the same tenant and carries an approved non-secret operator change reference. At insertion, existing active count must be <2. Expired-but-not-revoked rows still count until explicitly revoked; no automatic cleanup. Concurrent rotations serialize, so a third active credential fails. Revoked rows cannot be edited/deleted/reinserted or reactivated. Qualified operator rotation means a new identity/binding; resetting the same login's password is not that path. PostgreSQL can permit an ordinary role to change its own password: M3 does not claim password immutability or prevent that built-in operation. Such a reset cannot change the tenant/generation/immutable binding expiry, does not revoke already connected sessions, and supplies no cross-tenant authority. Emergency revocation still requires the explicit barrier below. PostgreSQL OIDs are cluster-local, not restore-portable; any restore requires NOLOGIN/quarantine and new qualification.

## 4. Registry SQL, guards and ownership

The proposed transaction runs under controlled migration authority with explicit role transitions. Objects live in a new private schema; no edits to 001–007 or legacy rows. Schema/table owner: `resolv_knowledge_security_owner`. Scope helper owner: `resolv_knowledge_binding_reader`. Both are NOLOGIN and inaccessible by worker SET ROLE. Temporary REFERENCES(id) during registry FK creation is revoked in the same migration transaction. `venkat` is a controlled local migration login **only on the new cluster**, not a runtime credential.

```sql
CREATE SCHEMA knowledge_security AUTHORIZATION resolv_knowledge_security_owner;
REVOKE ALL ON SCHEMA knowledge_security FROM PUBLIC;
GRANT USAGE ON SCHEMA knowledge_security TO resolv_knowledge_binding_reader,resolv_knowledge_reader;
GRANT USAGE ON SCHEMA public TO resolv_knowledge_reader,
 resolv_knowledge_security_owner,resolv_knowledge_binding_reader;
GRANT SELECT (id,killed_at,purge_requested_at) ON public.tenants
 TO resolv_knowledge_security_owner,resolv_knowledge_binding_reader;

GRANT REFERENCES (id) ON public.tenants TO resolv_knowledge_security_owner;
SET LOCAL ROLE resolv_knowledge_security_owner;
CREATE TABLE knowledge_security.worker_bindings (
 login_oid oid PRIMARY KEY,
 login_name name NOT NULL UNIQUE,
 tenant_id varchar(64) NOT NULL REFERENCES public.tenants(id) ON UPDATE NO ACTION ON DELETE NO ACTION,
 binding_generation bigint NOT NULL CHECK (binding_generation>0),
 predecessor_login_oid oid,
 issue_reason text NOT NULL CHECK (issue_reason IN ('initial','rotation')),
 change_ref varchar(128) NOT NULL CHECK (change_ref ~ '^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$'),
 created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
 created_by name NOT NULL DEFAULT SESSION_USER,
 valid_until timestamptz NOT NULL,
 state text NOT NULL DEFAULT 'active' CHECK (state IN ('active','revoked')),
 revoked_at timestamptz,
 revoked_by name,
 revoke_reason text,
 UNIQUE (tenant_id,login_oid),
 UNIQUE (tenant_id,binding_generation),
 FOREIGN KEY (tenant_id,predecessor_login_oid)
  REFERENCES knowledge_security.worker_bindings(tenant_id,login_oid)
  ON UPDATE NO ACTION ON DELETE NO ACTION,
 CHECK (tenant_id ~ '^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$'),
 CHECK (login_name::text ~ '^resolv_m3[fu]_(a1|a2|b1|b2|unbound)$'),
 CHECK (valid_until>created_at AND valid_until<=created_at+interval '24 hours'),
 CHECK ((issue_reason='initial' AND predecessor_login_oid IS NULL)
     OR (issue_reason='rotation' AND predecessor_login_oid IS NOT NULL AND predecessor_login_oid<>login_oid)),
 CHECK ((state='active' AND revoked_at IS NULL AND revoked_by IS NULL AND revoke_reason IS NULL)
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
   AND login_oid=(SELECT r.oid FROM pg_catalog.pg_roles r WHERE r.rolname=SESSION_USER));
```

The schema's principal-name check is deliberately pilot-specific; production names/cluster portability require a reviewed revision, not a permissive arbitrary-role option. New security timestamps use TIMESTAMPTZ; 001–007 timestamp types/semantics remain unchanged. Role password expiry and binding expiry are the same instant.

```sql
CREATE FUNCTION knowledge_security.guard_worker_binding_v1() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER
SET search_path=pg_catalog,pg_temp AS $guard$
DECLARE
 last_generation bigint;
 last_oid oid;
 active_count bigint;
 valid_login boolean;
BEGIN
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
 EXECUTE FUNCTION knowledge_security.guard_worker_binding_v1();
RESET ROLE;
REVOKE REFERENCES (id) ON public.tenants FROM resolv_knowledge_security_owner;
```

Role identity/expiry/shape validation is repeated by the scope helper and catalog verifier after LOGIN is enabled. Guard functions are SECURITY INVOKER; worker cannot call a trigger function as a mutation capability. Advisory hash collisions only serialize unrelated tenants; they do not authorize another tenant. Revocation may race a rotation conservatively: an in-progress revoke can cause a safe overlap rejection/retry, never an extra active principal. Owner/superuser DDL can replace guards and is outside the adversary boundary.

## 5. Exact scope helper and policies

Create helper under controlled migration authority, grant temporary CREATE on the private schema to its NOLOGIN owner only within the same creation transaction, then revoke it. No PUBLIC EXECUTE window may commit.

```sql
SET LOCAL ROLE resolv_knowledge_security_owner;
GRANT CREATE ON SCHEMA knowledge_security TO resolv_knowledge_binding_reader;
RESET ROLE;
SET LOCAL ROLE resolv_knowledge_binding_reader;
CREATE FUNCTION knowledge_security.worker_scope_v1()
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
GRANT EXECUTE ON FUNCTION knowledge_security.worker_scope_v1() TO resolv_knowledge_reader;
RESET ROLE;
SET LOCAL ROLE resolv_knowledge_security_owner;
REVOKE CREATE ON SCHEMA knowledge_security FROM resolv_knowledge_binding_reader;
RESET ROLE;
```

At most one row; no arbitrary principal/tenant arguments, no dynamic SQL, no identity from GUC/current_user and no write capability. Registry RLS filters to original SESSION_USER even though the helper's CURRENT_USER is the binding-reader owner. Fixed qualified references prevent temp-schema shadowing. Missing/revoked/expired/misprovisioned/killed/purging scope returns no row. Owner/role flags, all effective object ACLs and helper source remain independently verified; a trusted admin changing ACLs is not defeated by hiding its changes in application code.

For **each of the 14 tables in section 2**, add exactly this policy using the closed administrative expansion below. It accepts no caller input; dynamic DDL is limited to migration-time quoted identifiers, never used by the scope helper.

```sql
DO $policies$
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
$policies$;
```

The administrative expansion enumerates the exact policy-bearing relations. Existing `d2c_tenant_TABLE_NAME` PUBLIC permissive policy remains byte/semantically equivalent. Effective policy = existing tenant context **AND** authenticated binding. No extra permissive worker policy is needed. FORCE/ENABLE RLS remains set. Worker has no DML grant; WITH CHECK is additional fail-closed coverage if a grant drifts. No policy on unrelated tenant/identity tables is rewritten. `tenants` stays an existing pre-auth table; helper sees only three granted columns. If tenant RLS/shape later changes, scope fails closed pending review.

## 6. Ownership, ACLs and callable authority

| Principal | Ownership / privileges | Forbidden |
| --- | --- | --- |
| Dedicated cluster postgres | Trusted cluster provisioning/HBA/session termination | Never used by application/worker |
| New-cluster `venkat` | Controlled migration owner of legacy public schema/tables, can explicitly SET the two private NOLOGIN owners | Never worker credential or inherited worker role |
| `resolv_knowledge_security_owner` | Private schema/registry/guard owner; SELECT three tenant eligibility columns; provision/revoke through guard | LOGIN, worker membership, bypass/role management; no new source/artifact writes |
| `resolv_knowledge_binding_reader` | Scope function owner; registry SELECT filtered by self policy; SELECT three tenant eligibility columns; schema USAGE | DML, LOGIN, bypass, ownership of source/registry, persistent schema CREATE |
| `resolv_knowledge_reader` | NOLOGIN group; section-2 column SELECT, schema USAGE, scope EXECUTE | Database CONNECT by group, all other relation/routine grants, DML/DDL/SET-role path |
| Tenant pilot login | INHERIT reader only, CONNECT its home DB only, CONNECTION LIMIT 2, expiry | Ownership, grant option, SET/ADMIN memberships, role/database creation, bypass, replication, other DBs |

In the two NEW databases only, PUBLIC has no relation/sequence/large-object/application-routine privileges or schema CREATE. Revoke existing PUBLIC EXECUTE on application-schema routines after bootstrap, preserve trusted migration owner's required execution explicitly, then grant only scope EXECUTE to worker group. No worker EXECUTE on other application definer/invoker routines, procedures or overloads. Worker cannot reach public views/foreign servers or server-file/program/monitor/extension administration roles. Built-in pg_catalog functions retain supported PostgreSQL defaults/internal checks; review all callable SECURITY DEFINER routines and any extension-owned routine, and reject unsafe extensions/unreviewed privileges. Do not claim a universal sandbox for malicious SQL or availability.

Default privileges must be set **globally within each new database for each object-creating owner**, not only IN SCHEMA for default PUBLIC routine EXECUTE: per-schema REVOKE cannot cancel a global default. Revoke future PUBLIC routine EXECUTE and all worker default grants; reject unknown owner/default ACL drift. Type USAGE/catalog visibility required by PostgreSQL are not permission to read data. Private composite function return uses built-in types only.

No worker owns an object, has an administrative grant, belongs to any other role, or is itself granted to another role. Group has no parent memberships. These exact graph rules eliminate inherited/transitive paths; verify `pg_auth_members`, object/column ACL expansion, grant options, database ownership/ACLs and `pg_default_acl`. Database/HBA/SQL grants enforce denial without trusting the adapter. New direct grants/inheritance after qualification are security drift, not accepted changes.

## 7. Cluster/home-database restrictions and owner-review provisioning commands

**Proposals only: do not run until M3-B/provisioning is explicitly authorized.** Commands target a NEW cluster and fail on name conflicts; no drop/recreate/cleanup commands. Host inspection found `/usr/bin/pg_createcluster` and PostgreSQL 18 binaries, but no server/provisioning qualification was run. Verify port/path availability before execution. The dedicated-cluster requirement is an explicit additional provisioning cost, not permission to change existing shared defaults.

### 7.1 New cluster and first-match HBA

```bash
sudo pg_createcluster 18 resolv_be02_m3 --port=55433 --start-conf=manual -- --auth-local=peer --auth-host=scram-sha-256
```

Before starting it, owner places the following complete reviewed HBA content at `/etc/postgresql/18/resolv_be02_m3/pg_hba.conf`, owner postgres/mode 0640, and sets `listen_addresses='127.0.0.1'`, `password_encryption='scram-sha-256'` and `max_connections=32`, `statement_timeout=2s`, `lock_timeout=250ms`, `idle_in_transaction_session_timeout=5s`, `transaction_timeout=5s` in **this new cluster only**. No trust rule; no include file/earlier match may widen worker admission.

```text
local all postgres peer
local all venkat peer
local all +resolv_knowledge_reader reject
local all all reject
host resolv_be02_m3_fresh resolv_m3f_a1,resolv_m3f_a2,resolv_m3f_b1,resolv_m3f_b2,resolv_m3f_unbound 127.0.0.1/32 scram-sha-256
host resolv_be02_m3_upgrade resolv_m3u_a1,resolv_m3u_a2,resolv_m3u_b1,resolv_m3u_b2,resolv_m3u_unbound 127.0.0.1/32 scram-sha-256
host all +resolv_knowledge_reader 0.0.0.0/0 reject
host all +resolv_knowledge_reader ::/0 reject
host all all 0.0.0.0/0 reject
host all all ::/0 reject
```

```bash
sudo pg_ctlcluster 18 resolv_be02_m3 start
sudo -u postgres psql -X -v ON_ERROR_STOP=1 -p 55433 -d postgres
```

In that interactive admin connection, exact proposed cluster roles (initially all worker identities NOLOGIN, no credentials):

```sql
CREATE ROLE venkat LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE resolv_knowledge_reader NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE resolv_knowledge_security_owner NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE resolv_knowledge_binding_reader NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
GRANT resolv_knowledge_security_owner,resolv_knowledge_binding_reader TO venkat
 WITH INHERIT FALSE, SET TRUE, ADMIN FALSE;
CREATE ROLE resolv_m3f_a1 NOLOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 2;
CREATE ROLE resolv_m3f_a2 NOLOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 2;
CREATE ROLE resolv_m3f_b1 NOLOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 2;
CREATE ROLE resolv_m3f_b2 NOLOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 2;
CREATE ROLE resolv_m3f_unbound NOLOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 2;
CREATE ROLE resolv_m3u_a1 NOLOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 2;
CREATE ROLE resolv_m3u_a2 NOLOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 2;
CREATE ROLE resolv_m3u_b1 NOLOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 2;
CREATE ROLE resolv_m3u_b2 NOLOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 2;
CREATE ROLE resolv_m3u_unbound NOLOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 2;
GRANT resolv_knowledge_reader TO resolv_m3f_a1,resolv_m3f_a2,resolv_m3f_b1,resolv_m3f_b2,resolv_m3f_unbound,
 resolv_m3u_a1,resolv_m3u_a2,resolv_m3u_b1,resolv_m3u_b2,resolv_m3u_unbound
 WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;
REVOKE CONNECT,TEMPORARY ON DATABASE postgres,template1,template0 FROM PUBLIC;
```

Create the two NEW databases from template0 with no copied application state:

```bash
sudo -u postgres createdb -p 55433 -T template0 -O venkat resolv_be02_m3_fresh
sudo -u postgres createdb -p 55433 -T template0 -O venkat resolv_be02_m3_upgrade
sudo -u postgres psql -X -v ON_ERROR_STOP=1 -p 55433 -d resolv_be02_m3_fresh -c 'CREATE EXTENSION vector WITH SCHEMA public;'
sudo -u postgres psql -X -v ON_ERROR_STOP=1 -p 55433 -d resolv_be02_m3_upgrade -c 'CREATE EXTENSION vector WITH SCHEMA public;'
```

Execute in the new cluster's postgres admin connection:

```sql
REVOKE ALL ON DATABASE resolv_be02_m3_fresh,resolv_be02_m3_upgrade FROM PUBLIC,resolv_knowledge_reader;
GRANT CONNECT ON DATABASE resolv_be02_m3_fresh TO resolv_m3f_a1,resolv_m3f_a2,resolv_m3f_b1,resolv_m3f_b2,resolv_m3f_unbound;
GRANT CONNECT ON DATABASE resolv_be02_m3_upgrade TO resolv_m3u_a1,resolv_m3u_a2,resolv_m3u_b1,resolv_m3u_b2,resolv_m3u_unbound;
```

Each worker has exactly one home database. No TEMP/CREATE privilege. HBA denies other databases, including postgres/template/future databases even if a later database accidentally defaults to PUBLIC CONNECT. Current unrelated-database ACLs must independently show no effective CONNECT. Future PUBLIC CONNECT is still drift to fix in this dedicated cluster; HBA is an independent hard denial, not a reason to waive ACL tests. Direct Unix socket and IPv6 worker attempts also deny. Outside this new cluster, no worker roles/authentication are provisioned. The existing cluster remains out of scope: do not probe it with the synthetic credentials or reuse its logins.

### 7.2 Per-new-database ACL prerequisites

Owner runs the following proposed statements as postgres in **each named new database**, before exposing any worker login; repeat after historical bootstrap and before installing 008 to cover existing routines. Do not rerun the blanket reader revocations after the 008 column grants; subsequent verification is read-only. Do not run this in an existing application database.

```sql
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC,resolv_knowledge_reader;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC,resolv_knowledge_reader;
GRANT EXECUTE ON ALL ROUTINES IN SCHEMA public TO venkat;
REVOKE EXECUTE ON ALL ROUTINES IN SCHEMA public FROM PUBLIC,resolv_knowledge_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE venkat REVOKE EXECUTE ON ROUTINES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE resolv_knowledge_security_owner REVOKE EXECUTE ON ROUTINES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE resolv_knowledge_binding_reader REVOKE EXECUTE ON ROUTINES FROM PUBLIC;
```

Default worker table/sequence/column/routine grants must be absent for all three creators; no blanket future SELECT is added. Apply private-schema revocations/grants transactionally as defined above. A per-database catalog audit must enumerate all schemas/views/routines/large objects/default ACLs, not assume public is the only schema. Built-in/pgvector extension execution needed by controlled schema-owner tests remains explicit; workers receive no vector-function access. Reject any additional extension/schema/foreign server or routine not in the reviewed catalog. These new-database ACL prerequisites do not change any recognized legacy runtime-role grants from 006/007. If the future fixtures introduce legacy runtime roles, their existing grants must be qualified separately without worker membership.

### 7.3 Credentials, bindings and activation order

After separately authorized 008 implementation, owner seeds only synthetic tenant accounts through controlled fixtures. Fresh gate migrates empty fresh database through 008; upgrade gate installs 007, seeds original/owned/unowned evidence, snapshots it, then applies 008. Do not use today's migration runner to invent 008 before code review. Registry creation/guards/policies and column grants are one future migration transaction; cluster roles/HBA/default ACL prerequisites are separately recorded provisioning.

For initial `resolv_m3f_a1`, owner uses psql variables/interactive secret entry without command-line or documented password values. Proposed expiry setup in an admin connection:

```sql
SELECT statement_timestamp()+interval '23 hours' AS m3_expiry \gset
ALTER ROLE resolv_m3f_a1 VALID UNTIL :'m3_expiry';
\password resolv_m3f_a1
```

The 23-hour provisioning expiry leaves time for registry creation while remaining within the 24-hour bound. Worker remains NOLOGIN. As `venkat` connected to fresh on port 55433 after 008 and synthetic tenant-A creation:

```sql
BEGIN;
SET LOCAL ROLE resolv_knowledge_security_owner;
INSERT INTO knowledge_security.worker_bindings
 (login_oid,login_name,tenant_id,binding_generation,issue_reason,change_ref,valid_until)
SELECT r.oid,r.rolname,'m3-tenant-a',1,'initial','m3-initial-a1',r.rolvaliduntil
FROM pg_catalog.pg_roles r WHERE r.rolname='resolv_m3f_a1';
COMMIT;
```

Then admin may enable only that provisioned identity for independent security qualification. No claim of runtime qualification is made merely by enabling LOGIN:

```sql
ALTER ROLE resolv_m3f_a1 LOGIN;
```

Repeat the expiry and interactive `\password` procedure for each login before its binding; do not copy a credential between roles. The exact remaining initial binding rows are shown below. `unbound` roles get a credential/expiry and LOGIN solely for negative tests, **no registry row**. a2 remains NOLOGIN until a controlled rotation test. To provision a2, set its expiry/secret interactively, insert generation 2 with `issue_reason='rotation'`, predecessor a1 OID and approved change_ref, then enable LOGIN; generation uniqueness/active cap is enforced by the guard. No plaintext secrets in SQL scripts, env dumps, tracked artifacts or docs. Actual secrets must use approved secret delivery/interactive entry, with independently generated random material of at least 32 bytes per login; no credential reuse across home databases/epochs.

Exact additional initial bindings, executed only after each referenced role is provisioned with expiry/secret while still NOLOGIN, and after its synthetic tenant exists. Each SELECT must insert exactly one row; an unknown role/tenant, zero rowcount or conflict aborts provisioning rather than being ignored.

```sql
-- venkat, fresh database, after 008 and synthetic tenant-B fixture
BEGIN;
SET LOCAL ROLE resolv_knowledge_security_owner;
INSERT INTO knowledge_security.worker_bindings
 (login_oid,login_name,tenant_id,binding_generation,issue_reason,change_ref,valid_until)
SELECT r.oid,r.rolname,'m3-tenant-b',1,'initial','m3-initial-b1',r.rolvaliduntil
FROM pg_catalog.pg_roles r WHERE r.rolname='resolv_m3f_b1';
COMMIT;
-- venkat, upgrade database, after 008 and synthetic tenant-A/B fixtures
BEGIN;
SET LOCAL ROLE resolv_knowledge_security_owner;
INSERT INTO knowledge_security.worker_bindings
 (login_oid,login_name,tenant_id,binding_generation,issue_reason,change_ref,valid_until)
SELECT r.oid,r.rolname,v.tenant_id,1,'initial',v.change_ref,r.rolvaliduntil
FROM (VALUES ('resolv_m3u_a1','m3-tenant-a','m3-upgrade-a1'),
             ('resolv_m3u_b1','m3-tenant-b','m3-upgrade-b1')) v(login_name,tenant_id,change_ref)
JOIN pg_catalog.pg_roles r ON r.rolname=v.login_name::name;
COMMIT;
-- Dedicated-cluster postgres admin, after identity/ACL/binding verification:
ALTER ROLE resolv_m3f_b1 LOGIN;
ALTER ROLE resolv_m3u_a1 LOGIN;
ALTER ROLE resolv_m3u_b1 LOGIN;
```

Exact tenant-A fresh rotation binding (after a2 secret/expiry setup while NOLOGIN); the same explicit home-name substitution applies to upgrade or tenant-B b2 fixtures:

```sql
BEGIN;
SET LOCAL ROLE resolv_knowledge_security_owner;
INSERT INTO knowledge_security.worker_bindings
 (login_oid,login_name,tenant_id,binding_generation,predecessor_login_oid,
  issue_reason,change_ref,valid_until)
SELECT newer.oid,newer.rolname,'m3-tenant-a',2,older.oid,
 'rotation','m3-rotation-a2',newer.rolvaliduntil
FROM pg_catalog.pg_roles newer CROSS JOIN pg_catalog.pg_roles older
WHERE newer.rolname='resolv_m3f_a2' AND older.rolname='resolv_m3f_a1';
COMMIT;
-- Separate cluster-admin action after checks:
ALTER ROLE resolv_m3f_a2 LOGIN;
```

Fresh and upgrade commands are separate connections, not one script blindly applied to both databases. No synthetic account/source/attempt/job creation is hidden in the provisioning snippets; future controlled migration fixtures own that setup.

Independent direct TCP probe prompts for the credential instead of taking it on the command line:

```bash
psql -X -W -h 127.0.0.1 -p 55433 -U resolv_m3f_a1 -d resolv_be02_m3_fresh -c 'SELECT current_user,session_user;'
```

Urgent revocation sequence: stop admission, admin `ALTER ROLE resolv_m3f_a1 NOLOGIN`; registry owner transaction sets `state='revoked',revoked_at=statement_timestamp(),revoked_by=SESSION_USER,revoke_reason='owner_revoked'` for its exact OID; dispose pool and admin terminate all that login's backend PIDs via `pg_stat_activity`/`pg_terminate_backend`, including idle/old-snapshot sessions, then recheck until none remain. No broad termination-by-tenant-name query. Login disabled prevents newly authenticated sessions; account for handshake races before reporting barrier complete. Soft SQL revocation alone may leave an old statement/snapshot reading already authorized metadata. Do not grant session-signaling authority to workers.

## 8. Forward-compatible 008 verification without historical edits

Preserve migrations 001–007 **and their verifier functions byte-for-byte**. Existing <=007 target dispatch remains unchanged. 008 adds a separate latest-schema verifier and selects it before calling legacy one-policy verifiers. It must inspect real catalogs read-only; no dropping policies/savepoint DDL, fake connection/catalog filtering or temporary relaxation.

Normative dispatch:

```text
verify_schema(target_revision):
  verify exact supported ordered ledger and all revision-relevant base tables/columns
  if target_revision <= 007: run existing historical verifier path unchanged
  elif target_revision == 008 and dialect == PostgreSQL:
    verify_legacy_006_storage_and_grants_on_real_catalog()
    verify_legacy_007_storage_guards_and_grants_on_real_catalog()
    verify_exact_008_policy_delta_and_worker_column_acl()
    verify_registry_helper_roles_and_cluster_admission_evidence()
  elif target_revision == 008 and dialect == SQLite:
    run unchanged 006/007 SQLite verifiers; assert worker security capability unsupported
  otherwise: reject unknown schema
```

Only intentional historical security difference: derived-table policy count changes from one to exactly two, with the exact original permissive policy preserved plus `knowledge_worker_bound_v1`. Canonical source table policy set must also equal its reviewed existing set plus this single restrictive policy; baseline fixture/source policies must be captured explicitly, not accepted by count alone. Store normalized typed catalog representations (expressions, roles, permissive flag, command, USING/WITH CHECK), not only names or whitespace-stripped SQL. New role-column grants are additional; known web/runtime grants remain identical.

| Preserved verifier invariant | Required 008 parity and mutation test |
| --- | --- |
| 006 vector prerequisite | pgvector >=0.8.1 in public; reject missing/other-schema/unsupported extension. |
| 006 source candidate key and columns | Same unique tenant/source index, required columns and nullability on all four tables; new check also verifies declared types. |
| 006 relationships/metadata | Same composite FK columns/targets and RESTRICT actions; all UQ/check names retained; constraints validated; exact expressions checked where new verifier can strengthen attestation. |
| 006 representations | Stored computed search column; PostgreSQL TSVECTOR/to_tsvector and unbounded VECTOR with row dimension/nonzero checks; SQLite historical adapter path unchanged. |
| 006 runtime grants | Known non-super/non-bypass runtime roles still CRUD only, no TRUNCATE/REFERENCES/TRIGGER/MAINTAIN/ownership inheritance. Worker is separate and column-only. |
| 007 candidate keys/sidecars | All five unique candidate indexes, six sidecar columns/nullability, all UQ/checks and exact composite FKs with NO ACTION, DEFERRABLE INITIALLY DEFERRED and validated status. |
| 007 partial indexes | Exact tenant/job running/succeeded uniqueness and predicates, not merely matching a state substring. |
| 007 runtime/security metadata | All old sidecars SELECT-only for recognized runtimes, no grant option or owner membership; ENABLE/FORCE RLS and exact policy delta; no arbitrary extra permissive policy. |
| 007 guards | All 30 enabled triggers on exact tables/events, original function owners/SECURITY INVOKER/fixed search_path preserved. Verify definitions against accepted semantic inventory, all disabled success/ready/completion/readback/accounting/dispatch/adoption/deletion paths still reject. |
| Base 001–005 and global session authority | All old base tables/columns and existing verification invariants remain; no identity/pre-auth/public API/session behavior rewrite. Latest verifier adds security checks without reclassifying old migration ledger entries. |
| 008 additions | Exact registry schema/FKs/UQs/checks/revoke-only guards, helper source/owner/ACL/volatility/search_path, role graph, home-DB/HBA/default privileges, metadata-only column envelope and expected new trigger/policy inventories. |

For SQLite, proposed 008 is an explicitly recorded security-no-op revision: no roles, OID registry or emulated binding helper. Existing storage/guard checks still run on real SQLite catalogs; every worker-security entry point rejects the adapter. This preserves application SQLite regression behavior without claiming RLS qualification. Historical 006/007 fixture assertions remain pinned to their revisions; new latest-ledger tests are separate. No accepted historical assertion is deleted to obtain green tests.

Implementation may copy/extract forward structural checks into a new module, but must map **every branch/check** of both historical verifiers to the latest suite with paired tamper tests. Unknown relation/column/index/policy/grant/routine changes require a reviewed schema manifest update, not auto-learning a new baseline. Never call runtime startup a complete attestation against a malicious schema administrator. PostgreSQL cluster/HBA evidence is collected by an operator/verifier with administrative visibility; a worker need not receive HBA/catalog-secret access. Missing administrative evidence blocks provisioning/qualification even if an application-only check passes.

## 9. Connection and transaction protocol

One physical pool key = server identity + home database + authenticated login OID/name + credential epoch. The epoch is exactly `(home_database, login_oid, binding_generation)`, not a caller-supplied string or a password-derived fingerprint. Direct PostgreSQL only; reject external pooler/forced shared user, ORM Session reuse and cross-login credential replacement. Use the existing reviewed engine builder plus worker-specific Core hooks, not the global ORM ContextVar binder. No SQL handle is passed to parsers/providers. Reset hooks affect worker engines only.

On every checkout, verify clean idle DBAPI state; compare database and current/session users to expected login and server/database identity pinned by trusted config; inspect unexpected role/session identity residue and invalidate on mismatch. Full admission verifier checks role graph/effective privileges. A raw malicious SQL client can skip these checks but remains constrained by HBA/ACL/RLS/helper.

For each read: explicit READ COMMITTED READ ONLY transaction; local safe timeouts; call scope helper; require one matching OID/generation, set LOCAL tenant from that row, call again and require equality; execute only explicit allowlisted projection with parameterized cursor/source identifiers; close/rollback transaction before returning bounded results. No ambient tenant argument upgrades authority. Helper is STABLE per statement, not IMMUTABLE; do not cache its row across transactions. A mid-transaction revoke can make next statement return no row; fail whole operation rather than return partial metadata as complete.

Pool return algorithm: rollback any active/failed transaction; outside transactions temporarily use DBAPI autocommit for `DISCARD ALL`; restore driver autocommit setting; reapply only reviewed connection deadlines/timezone; commit the initialization if driver starts a transaction; confirm idle; checkout later verifies identity and empty tenant/customer/identity GUCs. `DISCARD ALL` is invalid inside a transaction. If any step errors, times out, is cancelled or has uncertain protocol state: invalidate/close, never check it back in or silently skip cleanup. NullPool provides a discard-every-time reference; QueuePool lifecycle tests qualify the reusable path.

No persistent application PREPARE, server cursors, LISTEN, temp tables, advisory session locks or per-connection authority cache. The reset protocol removes prepared state; qualification also tests SQL PREPARE/EXECUTE across READ COMMITTED transactions with a revoke between executions to prove scope is evaluated afresh. The supported psycopg2/SQLAlchemy path must record exact versions and driver settings. If a driver auto-prepares, explicitly disable or qualify/rebuild it after reset; never assume reset preserved its cache. Cancellation uses the current connection's cancel path only; drain error, rollback, then discard if uncertain. An interrupted reset always discards. Prepared statements and client timeouts cannot make revocation instantaneous for an already executing snapshot.

## 10. Required operational/negative tests before M3 acceptance

No runtime tests were run in M3-A. Future M3-B/C gates require independent TCP logins, not only SET ROLE:

- Every allowlisted column works only for its bound tenant with matching context; every excluded column/JSON projection and unlisted relation denies. Forge LOCAL/session-level tenant/customer/identity GUCs, row_security/search_path, role defaults and cross-tenant IDs; test all 14 tables, joins/CTEs/COPY of allowed metadata. Source-payload columns must remain denied.
- Rotation: a1/a2 same-tenant overlap reads succeed; b1 never sees A; third active insert fails; initial repeated issuance/generation gap/reuse/changed tenant/OID/name/expiry/predecessor/revoke metadata and unrevoking/deleting/truncating fail. Concurrent rotation transactions synchronize by barrier and cannot exceed two active. Expired-but-active occupancy requires explicit revoke. A1 revocation leaves A2 valid.
- Cluster access: each f/u login authenticates only its own database; postgres/templates/other home/new unexpected database, socket, IPv6 and inherited/SET-role variants deny. Create a separate synthetic future database with accidental PUBLIC CONNECT in the dedicated cluster and prove HBA still rejects; do not loosen the qualification ACL manifest afterward. Audit all databases/templates/defaults, not just the two data DBs.
- Privilege abuse: direct/transitive memberships, SET ROLE/SESSION AUTHORIZATION, grant option, role/database/schema creation, DML/UPSERT/COPY FROM/TRUNCATE/MAINTAIN/REFERENCES/TRIGGER, FOR UPDATE/SHARE requiring UPDATE, large objects/server files/program/foreign servers, other application definer/procedure calls all deny. Temporary shadow objects cannot be created because no TEMP; helper still uses fully qualified references. System built-ins retain internal permission checks; no worker signaling/monitoring role.
- Snapshot revocation: two connections with barriers test active READ COMMITTED statement, next statement, prepared EXECUTE, idle pool checkout, credential expiry, tenant kill/purge intent and role mutation. Demonstrate old REPEATABLE READ snapshot soft-revocation limitation and urgent NOLOGIN + registry revoke + backend termination barrier. No retained old session after barrier; no claim that scope update alone cancels old queries.
- Pool/cancel: commit/rollback/error/timeout/cancel/reset interruption/disconnect/reconnect/poisoned GUCs/search_path/prepared state; assert discard on every uncertain cleanup and no cross-login pool use. Cancel one tenant must not cancel another tenant's connection. Bound encoded result/transaction/connect/pool waits; do not silently retry partial reads with cached authority.
- Migration/verifier: fresh 008 and populated-007 upgrade snapshots, rollback/replay/two-connection migration lock, immutable historical ledger/data/guards; exact per-invariant tamper matrix in section 8, HBA/ACL/function/role drift denial; original M1/M2/knowledge/auth regressions and full Python on the final integration head. No historical qualification database is reset or silently reused.
- Record commands/versions/safe identity metadata/SQLSTATEs/concurrency barriers and preserve original source/history/pointers/hash evidence. Passwords, raw DSNs and payloads never enter reports. M3 read-only qualification is not provider or ingestion quality qualification.

## 11. Origin synchronization and migration numbering plan

Origin refetch during M3-A: `origin/main=825ad7d7ac4418d459e9f3c94b7c8bebc5dbc860`, unchanged from the earlier M3 design observation. Branch remains 9 ahead / 24 behind, shared base `b3983b0`. Checked db paths **and registry-reference text** across all 22 fetched origin refs; no 008 found. Local registry ends at accepted 007. Candidate `008_knowledge_worker_security` remains conditional, not reserved.

Safe future synchronization, **not performed now**:

1. Separately commit the accepted M2 acceptance/original M3 design and M3-A specification/decisions as documentation-only logical commits; preserve exact existing text and accepted implementation ancestors. Record content hashes and exact branch tips. Explicitly exclude the diagnostic; retain an owner-readable hash-verified copy outside tracked paths before any checkout operation.
2. With owner authorization, protect the current accepted branch tip with a local backup ref and create an integration branch from that local tip (no history rewrite). Keep the current worktree/diagnostic untouched; use a separately authorized isolated checkout if needed. Never stash/pop/remove the diagnostic as routine synchronization.
3. Refetch; inspect new origin migrations/auth/session/grants. Merge the reviewed origin/main tip into the integration branch using a merge commit, preserving all accepted BE-02 SHAs as ancestors. Resolve conflicts file-by-file; do not rebase/force-update accepted history or renumber an applied migration. Any migration-number collision requires owner decision before implementation.
4. Qualify combined auth/session-return/signup/source/knowledge tests and BE-02 security/storage matrix; verify original migrations/data/diagnostic hashes. Review integration diff and security verifier parity. No push/merge into main/deployment follows without separate authorization. Current local evidence does not certify that newer combined tree.

Main's 26 changed files are chiefly inbox/widget/setup; `security/principals.py`, `gateway/owner_ui.py`, onboarding/registration and session-return tests are security-relevant synchronization inputs. There is no db migration delta currently. This plan does not authorize or perform synchronization.

## 12. Stop boundary and evidence

M3-A creates only this specification and the separate decisions record. Original M3/M2 documents and accepted code remain unchanged. Checks performed: ref/source inventory, exact permission identifiers against source declarations, documentation links/fences, and preservation hashes. No DB connections, cluster operations, SQL execution, new migrations, roles or runtime tests. SQL syntax/semantics and server-version behavior remain an explicit M3-B qualification risk.

No worker DML, enqueue, claims/leases, providers, accounting, completion/readback verification, readiness/finalization, purge implementation, index/serving activation or frontend changes. Existing purge remains a production worker blocker. Stop for owner review; M3-B, push/merge/deployment are not authorized.

PostgreSQL behavior references: [membership options](https://www.postgresql.org/docs/18/catalog-pg-auth-members.html), [first-match HBA authentication](https://www.postgresql.org/docs/18/auth-pg-hba-conf.html), [per-creator default privileges](https://www.postgresql.org/docs/18/sql-alterdefaultprivileges.html). These support the design and do not constitute executed qualification.
