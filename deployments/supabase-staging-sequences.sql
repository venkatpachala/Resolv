-- Sequences backing the three approved INSERT paths; no setval/UPDATE privilege.
REVOKE ALL ON SEQUENCE public.messages_id_seq,public.tool_calls_id_seq,public.daily_usage_id_seq FROM resolv_app,PUBLIC,anon,authenticated,service_role;
GRANT USAGE ON SEQUENCE public.messages_id_seq,public.tool_calls_id_seq,public.daily_usage_id_seq TO resolv_app;
