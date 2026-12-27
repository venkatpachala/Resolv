> Phase2A update: actual local PostgreSQL qualification now passed; see [current results](phase2a-qualification.md). Statements below describing unexecuted PostgreSQL reflect the earlier Phase2 audit. Supabase remains unconnected.

# PostgreSQL RLS qualification — NOT EXECUTED

No local PostgreSQL or Supabase connection was made. RLS tests as superuser are not accepted as application evidence.

Migration003 calls db/rls.py inside its transaction. Existing transaction-local app.tenant_id binding remains in db/session.py; pooled transactions set it from server TenantScope, not request JSON. Knowledge documents/versions, webhook endpoints/deliveries and tenant intake join the protected tables. Messages/workflow_steps retain parent-scoped policies. Customer capability lookup permits only the exact opaque session id. Anonymous intake has INSERT-only null-tenant policy; no null-tenant read policy is granted to ordinary tenants.

Pre-auth key/account/tenant lookups and global leases/limits/heartbeat tables require backend service access. RLS is not blindly applied to them. Their least-privilege grants and merchant API denial must still be verified with real roles. Current single application role necessarily serves some internal functions; absence of a public merchant endpoint is not proof of a fully separate worker/ops database boundary.

Prepared evaluation/check_postgres.py now verifies a NOSUPERUSER/NOBYPASSRLS role, schema CREATE denial, tenant read/update/insert denial, cross-tenant parent rejection, pooled reset, missing context and exact customer-session lookup. evaluation/check_postgres_phase2.py adds independent-session API races for handoff/reply/intake/quota/evidence/approval/document replacement and checks row counts. CI invokes the latter against its disposable PostgreSQL16 service. These prepared paths are unexecuted; CI was not pushed or observed.

Production startup rejects application table ownership/inherited ownership and schema/database CREATE privileges. Migration role may own schema and bypass RLS for controlled migration/backfill, application role must not. Staging grants, inherited memberships, RLS FORCE flags and selected session/direct connection mode remain release blockers.
