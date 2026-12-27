# Phase 3 database changes and staging approval plan

Forward revision: `004_security_lifecycle`, implemented at `db/migrations_v4.py:7`. Revisions001–003 are not rewritten. Production startup verifies revision004 rather than running DDL. Accepted Supabase staging remains003 and must not run the new API/worker before an approved upgrade.

| Table | Identity and purpose | Scope / RLS | Runtime writes |
|---|---|---|---|
| security_sessions | Hashed opaque token PK, domain/actor/tenant, credential fingerprint, expiry/last-seen/revocation | Intentional server pre-auth/global lookup, role-specific policy; FORCE RLS | INSERT; UPDATE last_seen_at/revoked_at |
| password_resets | Hashed random token PK; owner account FK, expiry/used/fingerprint | Intentional server pre-auth/global lookup, role-specific policy; FORCE RLS | INSERT; UPDATE used_at |
| auth_locks | Hashed counter/disabled-state identity PK | Intentional server pre-auth/global lookup, role-specific policy; FORCE RLS | INSERT; UPDATE failures/window/lock/disabled |
| security_audit | Random event PK, actor/resource/tenant/request/outcome/time | Internal global append-only record; role-specific policy; FORCE RLS | INSERT only; UPDATE/DELETE blocked by triggers |
| tenant_pauses | Server-validated tenant identity, unique tenant+source, actor/reason/time/active | Tenant-owned; transaction-local tenant GUC, FORCE RLS | INSERT; UPDATE active/actor/reason/time |

New tables use model-defined indexes/constraints; actual migrated inventory is in evidence/phase3/migration-recovery/postgres-qualification.json. Authentication tables intentionally require pre-auth access and must not be exposed through Data API or HTTP table browsing. The owner account runtime role additionally needs UPDATE(password_hash), not broad account updates. No raw token/password columns are added. Retention/pruning for expired sessions/tokens/locks/audits requires owner policy; no destructive retention job is enabled.

Local evidence: fresh install,001->004,002->004, replay, failed transactional migration/retry, concurrent migrations, restricted-role startup/DDL denial, tenant isolation, persisted TEST restart and synthetic backup/restore. Upgrade fixtures exclude Phase3 tables so004 actually creates them. Historical fixture construction remains a synthetic representation of accepted old schemas, not a backup of a customer deployment. SQLite tests do not qualify PG locks/RLS.

## Proposed Supabase procedure — NOT EXECUTED

1. Obtain owner approval for004 and the exact SQL in deployments/supabase-phase3-grants.sql. Do not reuse the older Phase2B provisioner, whose grants intentionally prohibited all owner UPDATEs. The generic staging runner also refuses a new migration without an explicit approved revision.
2. Use the existing owner-only ignored migration config and pinned project ivoguqhmqfpjaobhardk, pooler5432, database postgres, session mode, verify-full CA; inspect catalog/roles/003 ledger and ensure synthetic-only scope; preserve a new schema-only catalog/export before DDL.
3. With resolv_migrator only, invoke `uv run --frozen python -m db.migrate` using MIGRATION_DATABASE_URL from the private config; confirm ordered001–004 and replay. The application URL must remain resolv_app; no admin runtime account.
4. Apply deployments/supabase-phase3-grants.sql through a transaction using the migration identity. Reviewed policy grants are only for resolv_app; preserve FORCE RLS and existing tenant policies. Runtime owner password UPDATE is column-scoped and needs the explicitly proposed pre-auth owner policy. Script revokes new objects from PUBLIC/anon/authenticated/service_role and the trigger function's inherited execution privilege.
5. Inspect effective table/column/function ACLs, roles NOSUPERUSER/NOBYPASSRLS, FORCE RLS, policies and schema catalog; exercise positive/negative restricted-role tests and pool reuse on PG17. Do not point destructive local checkers at Supabase.
6. Only after PG17/API/worker/browser qualification may the owner accept the staged deployment plan. No remote commands or grants have been applied in Phase3.

A Phase3-specific hosted security/concurrency runner remains to be qualified after approval; local PG16 PASS is not hosted PG17 evidence. The prepared grant script is replay-safe for its new owner policy; it does not implicitly repair unexpected existing policies. Stop on unexpected privileges or provider-owned objects.


Scope: local synthetic qualification only. Phase3 hosted migration/grants and frontend integration have NOT been executed. Financial/provider/SMTP execution remains disabled.
