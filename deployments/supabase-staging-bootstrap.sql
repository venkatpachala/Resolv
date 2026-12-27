-- REVIEW ONLY: owner approval required before execution.
-- A future guarded migration connection must verify endpoint/project first and set
-- SET LOCAL resolv.approved_project_ref = 'ivoguqhmqfpjaobhardk'; inside its transaction.
-- This SQL deliberately fails if the proposed roles already exist.
DO $$ BEGIN
 IF current_database() <> 'postgres'
    OR current_user <> 'postgres'
    OR current_setting('resolv.approved_project_ref', true) IS DISTINCT FROM 'ivoguqhmqfpjaobhardk' THEN
  RAISE EXCEPTION 'Staging project approval context missing';
 END IF;
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('resolv_app','resolv_migrator')) THEN
  RAISE EXCEPTION 'Existing roles require inspection, not automatic modification';
 END IF;
END $$;
CREATE ROLE resolv_migrator LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE resolv_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
GRANT CONNECT ON DATABASE postgres TO resolv_migrator, resolv_app;
REVOKE CREATE ON DATABASE postgres FROM resolv_app, resolv_migrator;
REVOKE CREATE ON SCHEMA public FROM PUBLIC, resolv_app;
GRANT USAGE, CREATE ON SCHEMA public TO resolv_migrator;
GRANT USAGE ON SCHEMA public TO resolv_app;
-- Administrator may inspect migration-owned objects; application never inherits it.
GRANT resolv_migrator TO postgres;
-- Prevent provider Data API roles receiving new backend tables by default.
ALTER DEFAULT PRIVILEGES FOR ROLE resolv_migrator IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES FOR ROLE resolv_migrator IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES FOR ROLE resolv_migrator IN SCHEMA public REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
-- No passwords are embedded here. Provision each role password using private input.
-- Run migrations while authenticated as resolv_migrator so ownership is separated.
-- FORCE RLS also applies to this non-bypass migration role. Future data repairs
-- require a reviewed per-tenant strategy; no automatic RLS bypass is granted.
