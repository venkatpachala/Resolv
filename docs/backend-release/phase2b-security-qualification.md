# Phase 2B security qualification

Target: only resolv-staging PostgreSQL17.12. Runtime tests authenticate as resolv_app with NOSUPERUSER/NOBYPASSRLS; migrations use resolv_migrator with the same safety flags. Admin is used only for authorized bootstrap/read-only catalogs/export. No security test relies on superuser visibility to claim tenant isolation.

## Hosted policy correction

Owner explicitly approved the correction after the pre-existing ensure_rls event trigger was discovered. The exact six tables and operation justifications were documented before execution in evidence/phase2b/global-table-justification.md. Exact applied SQL is deployments/supabase-staging-global-policies.sql; effective permissions are in global-policies.json:

| Object | Runtime operations | Reason |
|---|---|---|
| api_keys | SELECT/INSERT/UPDATE | Pre-auth bearer lookup, issue, revoke/rotate/reveal |
| owner_accounts | SELECT/INSERT | Signup and credential lookup only |
| tenants | SELECT/INSERT/UPDATE | Tenant anchor/authentication, profile/pause, worker enumeration |
| execution_leases | SELECT/INSERT/UPDATE/DELETE | Shared acquisition/renewal/release |
| rate_limit_buckets | SELECT/INSERT/UPDATE/DELETE | Atomic counters and expired cleanup |
| worker_heartbeats | SELECT/INSERT/UPDATE | Worker progress and readiness |
| schema_migrations | SELECT only | Runtime schema verification; migrator SELECT/INSERT policy |

All seven use ENABLE and FORCE RLS. These are trusted infrastructure/pre-auth tables, not tenant-owned business rows. No new policy/grant is assigned to PUBLIC, anon, authenticated or service_role. Existing31 tenant/parent policies and provenance/integrity triggers remain unchanged. No ensure_rls modification, RLS disabling or BYPASSRLS grant occurred.

## Qualification evidence and limits

Main command: `uv run --frozen python -m evaluation.qualify_supabase_phase2b --project-ref ivoguqhmqfpjaobhardk --authorize-synthetic-writes`. Detailed actual outcomes and per-group timings are recorded in its uniquely named qualification JSON and summarized in phase2b-integration-results.md. The runner pins the endpoint/database/project, uses unique p2b_ tenants and refuses unapproved target/scope arguments. Guard tests run without network access in tests/platform/test_supabase_stage_guards.py.

- Effective table/sequence/function privileges are checked for anon/authenticated/service_role, including inherited PUBLIC access. Initial function execution grants were found and removed; final data-api-effective-privileges.json records the actual result.
- Role/schema ownership, no migrator membership, tenant/parent FORCE RLS, triggers and policy catalog are checked in security-catalog.json. Public ACL entries are explicitly inspected.
- TenantA/tenantB/missing-context reads, denied writes, direct SQL hidden-parent rejection and expected ORM cross-tenant rejection are exercised separately, with positive same-tenant fixtures.
- Direct runtime DDL, ledger insertion, owner-account UPDATE/DELETE and API-key DELETE must return42501. Legitimate key/account/tenant creation, authenticated lookups, rate counters, leases and heartbeat use the authorized operations.
- SET ROLE resolv_migrator returns42501. Independently generated passwords differ. Customer capability and tenant GUC rollback reset are checked; same-backend pool reuse and real57014 cancellation/recovery are exercised.
- Merchant and customer calls to metrics return401; internal global-table API paths do not exist (404); customer /v1/me returns401; merchant /v1/me returns only its own identity. Wrong-tenant case access returns404; widget role is denied staff APIs. These are bounded API regression checks, not a claim that all Phase3 security review is complete.
- TEST/LIVE/LEGACY values are verified; raw provenance mutation is denied; TEST notification enqueue is suppressed. Separate real-process restart evidence persists TEST scope and forces mock tools despite a live snapshot. Legacy fixtures use actual historical capabilities rather than the new-session constructor, which intentionally assigns LIVE.
- Reply/outbox injection occurs before commit; stored rows are checked before retry. Email jobs are queued only, never delivered. External SMTP/model/provider IO is blocked/doubled.

Privilege checks are not authorization for merchants to hold the runtime DB password. A compromised trusted application connection could choose tenant context; the application must derive it from authenticated principals. Database global lookups do not replace API authorization. Full lockout, incident/operations permissions, credential lifecycle, general security review and production load qualification remain later-phase work.

Evidence: security-catalog.json, data-api-effective-privileges.json, global-policies.json, policy-preservation.json, extra-role-pool-explain.json, persisted-test-restart.json and the final qualification JSON/log under evidence/phase2b. Unexecuted scopes must not be inferred from route existence or catalog PASS.
