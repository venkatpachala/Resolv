# Phase 2B Supabase migrations

Scope: owner-authorized resolv-staging (`ivoguqhmqfpjaobhardk`), PostgreSQL17.12, database postgres through session pooler. No local destructive checker was pointed at Supabase. Existing migrations001–003 were retained unchanged.

## Lifecycle evidence

| Executed command | Expected | Actual/status | Evidence | Limitation |
|---|---|---|---|---|
| evaluation.inspect_supabase_staging, pinned endpoint/private password/verify-full CA | Same dedicated project endpoint, empty application schema, no existing proposed roles | PASS, postgres17.12, public relations empty, custom roles absent | evidence/phase2b/prechange-catalog.json; preflight.log | Catalog identifies database/actor; project pin comes from explicit endpoint/login suffix |
| Managed row-count inspection, administrator read-only | No customer records in managed auth/storage | PASS, auth.users0/storage.objects0; no managed objects changed | managed-row-counts.json | Counts only; no row content read |
| evaluation.supabase_stage bootstrap --project-ref ivoguqhmqfpjaobhardk --authorize-staging-writes --admin-password-file <private> | Separate non-superuser/non-bypass custom role logins | PASS, both authenticate through session pooler | bootstrap.json | Admin bootstrap only; no admin API/runtime queries |
| evaluation.supabase_stage migrate --project-ref ivoguqhmqfpjaobhardk --authorize-staging-writes | Ordered001_pilot/002_conversation_provenance/003_integrity_and_documents and replay | PASS; ledger exactly3 revisions, schema inventory38 tables | migrate.json; migration-replay-after-correction.log | Fresh staging install/replay, not historical PostgreSQL17 customer upgrade |
| Initial migration/grant attempt | Same | FAIL after schema migration succeeded: driver TypeError in grant wrapper | migrate-attempt1.json | SQLAlchemy text wrapping fixed literal %I interpretation; no migration changes |
| Application production startup before hosted correction | Schema visible, restricted runtime | FAIL as designed: ledger hidden by automatically enabled RLS | p2b_8224b5f2046e-qualification.json; hosted-rls-diagnostic.json | Supabase pre-existing ensure_rls behavior differed from local PostgreSQL |
| Owner-approved global-policies action | Operation-specific role policies only; ENABLE/FORCE RLS retained | PASS | global-policies.json; global-table-justification.md; deployments/supabase-staging-global-policies.sql | Intentionally global/pre-auth runtime access; not tenant-scoped direct merchant credentials |
| Function ACL correction as migrator | New Resolv functions not executable by PUBLIC/Data API roles | PASS after removing global PUBLIC execute default and explicit function grants | function-privilege-correction.json; data-api-before-function-correction.json; data-api-effective-privileges.json | Only application-owned functions/defaults changed |
| Sequence correction as migrator | All approved INSERT identity paths work without setval authority | PASS, USAGE only on messages_id_seq/tool_calls_id_seq/daily_usage_id_seq | sequence-grants-before.json; sequence-correction.json | Initial shopper journey correctly exposed missing daily_usage sequence access |

## Schema and ownership

`migrate.json` inventories columns/types, foreign keys, checks, unique constraints and indexes from actual PostgreSQL17. `security-catalog.json` inventories actual table ownership/RLS/FORCE, policies and14 application triggers. All38 application tables, including ledger, are migration-owned. The31 tenant/parent-scoped tables retain their existing policies; seven intentional global/lookup/ledger tables have separately approved role-specific policies. Metadata inspection and runtime initialization validate expected tables/columns and exact revision ledger.

The application role has no schema CREATE, database CREATE, table ownership, migrator membership, superuser or bypass privileges. Migrator ownership/CREATE in public is used only for explicit migrations. It remains NOBYPASSRLS, including FORCE RLS. Future data migrations require a reviewed tenant-aware strategy; ownership does not authorize ignoring FORCE RLS.

## Exact deployment SQL

- deployments/supabase-staging-bootstrap.sql: initial role split and schema/default privileges; executed once, refuses existing roles/populated schema.
- deployments/supabase-staging-roles.sql: explicit application table operations and Data API revocation; reduced global-table operation grants.
- deployments/supabase-staging-global-policies.sql: separately approved ledger/global role policies, FORCE RLS, operation-specific grants.
- deployments/supabase-staging-function-privileges.sql: correction for PostgreSQL's global function EXECUTE default.
- deployments/supabase-staging-sequences.sql: only USAGE on the three named backing sequences; revokes unnecessary privileges and Data API/PUBLIC access.

No provider-owned event trigger/function, auth/storage/realtime/vault schema or existing managed table was modified. Public schema CREATE ACL is scoped by the approved bootstrap. The existing ensure_rls trigger stays enabled. All original tenant/parent policy bodies were compared before/after and matched exactly (policy-preservation.json).

## Recovery and replay boundaries

Application schema/data export and restore are qualified separately in phase2b-recovery-report.md. Local PostgreSQL16 historical001/002 upgrades, rollback/retry and concurrent migrations were rerun, with distinct evidence; those results are not presented as PostgreSQL17 historical upgrade tests. Remote schema revision remains003; hosted role/policy provisioning is an explicit staging deployment supplement, not a rewritten accepted migration.
