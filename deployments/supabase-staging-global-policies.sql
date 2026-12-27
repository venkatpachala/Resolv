-- Owner-authorized Phase2B correction, resolv-staging only.
-- Application-owned intentional global/pre-auth tables only. No tenant policy edits.
DO $$ BEGIN
 IF current_database()<>'postgres' OR current_user<>'resolv_migrator'
    OR current_setting('resolv.approved_project_ref',true) IS DISTINCT FROM 'ivoguqhmqfpjaobhardk' THEN
  RAISE EXCEPTION 'Explicit staging correction approval context required';
 END IF;
END $$;
ALTER TABLE public.schema_migrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.schema_migrations FORCE ROW LEVEL SECURITY;
CREATE POLICY resolv_ledger_read ON public.schema_migrations FOR SELECT TO resolv_app,resolv_migrator USING (true);
CREATE POLICY resolv_ledger_append ON public.schema_migrations FOR INSERT TO resolv_migrator WITH CHECK (true);
REVOKE ALL ON public.schema_migrations FROM resolv_app;
GRANT SELECT ON public.schema_migrations TO resolv_app;
DO $$ DECLARE tab text; operation text; operations text[]; BEGIN
 FOREACH tab IN ARRAY ARRAY['api_keys','owner_accounts','tenants','execution_leases','rate_limit_buckets','worker_heartbeats'] LOOP
  EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY',tab);
  EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY',tab);
  operations := CASE
   WHEN tab='owner_accounts' THEN ARRAY['SELECT','INSERT']
   WHEN tab IN ('execution_leases','rate_limit_buckets') THEN ARRAY['SELECT','INSERT','UPDATE','DELETE']
   ELSE ARRAY['SELECT','INSERT','UPDATE'] END;
  EXECUTE format('REVOKE ALL ON public.%I FROM resolv_app',tab);
  FOREACH operation IN ARRAY operations LOOP
   EXECUTE format('GRANT %s ON public.%I TO resolv_app',operation,tab);
   EXECUTE format('CREATE POLICY %I ON public.%I FOR %s TO resolv_app %s',
      'resolv_runtime_'||lower(operation),tab,operation,
      CASE operation WHEN 'SELECT' THEN 'USING (true)'
       WHEN 'INSERT' THEN 'WITH CHECK (true)'
       WHEN 'UPDATE' THEN 'USING (true) WITH CHECK (true)'
       ELSE 'USING (true)' END);
  END LOOP;
 END LOOP;
END $$;
-- No PUBLIC/anon/authenticated/service_role grants or policies are added.
-- Runtime role remains trusted FastAPI infrastructure, never a merchant DB login.
