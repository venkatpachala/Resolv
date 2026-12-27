-- Apply as resolv_migrator. Tightens only application-owned function privileges.
-- Per-schema defaults cannot remove PostgreSQL's global PUBLIC execute default.
ALTER DEFAULT PRIVILEGES FOR ROLE resolv_migrator REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC,anon,authenticated,service_role;
REVOKE EXECUTE ON FUNCTION public.resolv_immutable_provenance(),public.resolv_parent_integrity(),public.resolv_immutable_content(),public.resolv_document_integrity() FROM PUBLIC,anon,authenticated,service_role;
