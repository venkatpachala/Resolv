"""Profile and setup read model in the existing tenant configuration store."""
from sqlalchemy import select
from db.models import PlatformTenantRow, KnowledgeSnapshotRow, KnowledgeDocumentRow
from gateway.contracts import ProfileFields, SetupResult


def profile(db, tenant):
    row = db.get(PlatformTenantRow, tenant)
    config = dict(row.config_json or {}) if row else {}
    return config, ProfileFields.model_validate({k: v for k, v in config.get("brand_settings", {}).items() if k in ProfileFields.model_fields})


def setup(db, tenant):
    config, fields = profile(db, tenant)
    saved = bool(config.get("brand_settings", {}).get("brand_name"))
    policies = db.execute(select(KnowledgeDocumentRow.id).where(KnowledgeDocumentRow.tenant_id == tenant, KnowledgeDocumentRow.active_version_id.is_not(None), KnowledgeDocumentRow.deleted.is_(False)).limit(1)).scalar_one_or_none() is not None
    progress = config.get("setup_progress", {})
    from controlplane.knowledge import latest_snapshot_id
    accepted = bool(progress.get("test_accepted")) and progress.get("accepted_knowledge_signature") == latest_snapshot_id(tenant)
    # Verified requires a trusted installation verifier, currently unavailable.
    installation = "skipped" if progress.get("installation_skipped") else "not_checked"
    blockers = []
    if not saved:
        blockers.append("PROFILE_REQUIRED")
    if not policies:
        blockers.append("KNOWLEDGE_REQUIRED")
    if not accepted:
        blockers.append("TEST_ACCEPTANCE_REQUIRED")
    if installation == "not_checked":
        blockers.append("INSTALL_OR_SKIP_REQUIRED")
    return SetupResult(current_step="brand" if not saved else "policies" if not policies else "test" if not accepted else "install",
        profile_saved=saved, policies_available=policies, completed=not blockers,
        blockers=blockers, test_accepted=accepted, installation_state=installation,
        policy_active=bool(config.get("policy_assistant_active")))
