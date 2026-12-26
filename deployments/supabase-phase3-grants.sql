-- PREPARED ONLY, NOT APPLIED. Owner approval required for migration004 and these grants.
-- Run as the existing resolv_migrator after ordered migration004.
GRANT SELECT,INSERT ON public.security_sessions,public.password_resets,public.auth_locks,public.tenant_pauses TO resolv_app;
GRANT UPDATE(last_seen_at,revoked_at) ON public.security_sessions TO resolv_app;
GRANT UPDATE(used_at) ON public.password_resets TO resolv_app;
GRANT UPDATE(failures,window_start,locked_until,disabled) ON public.auth_locks TO resolv_app;
GRANT UPDATE(active,actor_id,reason,updated_at) ON public.tenant_pauses TO resolv_app;
GRANT SELECT,INSERT ON public.security_audit TO resolv_app;
REVOKE UPDATE,DELETE,TRUNCATE ON public.security_audit FROM resolv_app;
GRANT UPDATE(password_hash) ON public.owner_accounts TO resolv_app;
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='owner_accounts' AND policyname='security_owner_password_update') THEN
  CREATE POLICY security_owner_password_update ON public.owner_accounts FOR UPDATE TO resolv_app USING(true) WITH CHECK(true);
 END IF;
END $$;
REVOKE ALL ON public.security_sessions,public.password_resets,public.auth_locks,public.tenant_pauses,public.security_audit FROM PUBLIC,anon,authenticated,service_role;
REVOKE EXECUTE ON FUNCTION public.security_audit_immutable() FROM PUBLIC,anon,authenticated,service_role;
-- Keep existing table policies/roles unchanged; no BYPASSRLS or additional schemas.
