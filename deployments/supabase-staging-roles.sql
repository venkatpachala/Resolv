-- PREPARED ONLY. Do not run until resolv-staging SQL access is authorized.
-- Run AFTER migrations as the actual object-creating migration role.
-- Inspect existing roles/default privileges first. No passwords in this file.
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='resolv_app') THEN
  CREATE ROLE resolv_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
 END IF;
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='resolv_app' AND (rolsuper OR rolbypassrls OR rolcreatedb OR rolcreaterole OR rolreplication)) THEN
  RAISE EXCEPTION 'resolv_app has forbidden privileges; review before proceeding';
 END IF;
END $$;
REVOKE CREATE ON SCHEMA public FROM PUBLIC, resolv_app;
GRANT USAGE ON SCHEMA public TO resolv_app;
DO $$ BEGIN EXECUTE format('GRANT CONNECT ON DATABASE %I TO resolv_app',current_database()); END $$;
GRANT SELECT,INSERT,UPDATE,DELETE ON public.cases,
 public.chat_receipts,
 public.customer_sessions,
 public.daily_usage,
 public.delivery_outbox,
 public.evidence,
 public.evidence_files,
 public.human_tasks,
 public.intake_requests,
 public.interactions,
 public.knowledge_documents,
 public.knowledge_snapshots,
 public.messages,
 public.operator_cases,
 public.order_payments,
 public.platform_conversations,
 public.platform_customers,
 public.platform_events,
 public.platform_tenants,
 public.refund_budgets,
 public.refund_reservations,
 public.sessions,
 public.tenant_connections,
 public.tool_calls,
 public.verification_challenges,
 public.webhook_deliveries,
 public.webhook_endpoints,
 public.workflow_runs,
 public.workflow_steps TO resolv_app;
GRANT SELECT,INSERT ON public.knowledge_versions,public.knowledge_contents TO resolv_app;
GRANT SELECT ON public.schema_migrations TO resolv_app;
REVOKE INSERT,UPDATE,DELETE,TRUNCATE ON public.schema_migrations FROM resolv_app;
GRANT USAGE,SELECT ON SEQUENCE public.messages_id_seq,public.tool_calls_id_seq TO resolv_app;
-- This backend does not expose its tables through anon/authenticated Data API roles.
REVOKE ALL ON public.api_keys,
 public.cases,
 public.chat_receipts,
 public.customer_sessions,
 public.daily_usage,
 public.delivery_outbox,
 public.evidence,
 public.evidence_files,
 public.execution_leases,
 public.human_tasks,
 public.intake_requests,
 public.interactions,
 public.knowledge_contents,
 public.knowledge_documents,
 public.knowledge_snapshots,
 public.knowledge_versions,
 public.messages,
 public.operator_cases,
 public.order_payments,
 public.owner_accounts,
 public.platform_conversations,
 public.platform_customers,
 public.platform_events,
 public.platform_tenants,
 public.rate_limit_buckets,
 public.refund_budgets,
 public.refund_reservations,
 public.sessions,
 public.tenant_connections,
 public.tenants,
 public.tool_calls,
 public.verification_challenges,
 public.webhook_deliveries,
 public.webhook_endpoints,
 public.worker_heartbeats,
 public.workflow_runs,
 public.workflow_steps,
 public.schema_migrations FROM anon, authenticated;
REVOKE ALL ON SEQUENCE public.messages_id_seq,public.tool_calls_id_seq FROM anon,authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon,authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon,authenticated;
-- Future migrations explicitly grant their required objects; no blanket future CRUD.
-- Set the app password using private interactive provisioning, never this file.

-- Operation-specific intentional global/pre-auth privileges (no blanket CRUD).
REVOKE DELETE ON public.api_keys,public.tenants,public.worker_heartbeats FROM resolv_app;
REVOKE UPDATE,DELETE ON public.owner_accounts FROM resolv_app;
GRANT SELECT,INSERT,UPDATE ON public.api_keys,public.tenants,public.worker_heartbeats TO resolv_app;
GRANT SELECT,INSERT ON public.owner_accounts TO resolv_app;
GRANT SELECT,INSERT,UPDATE,DELETE ON public.execution_leases,public.rate_limit_buckets TO resolv_app;
