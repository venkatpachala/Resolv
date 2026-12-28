"""Canonical merchant profile and setup read model."""

from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy import select

from config.tenant_contract import load_platform_tenant, platform_tenant_from_storage, platform_tenant_yaml_path
from db.models import KnowledgeDocumentRow, PlatformTenantRow, TenantAccountRow
from gateway.contracts import (
    DEFAULT_BRAND_TONE, BrandSettingsResponse, BrandSettingsUpdate, ProfileFields, SetupResult, support_mailbox,
)

_PROFILE_FIELDS = frozenset(ProfileFields.model_fields) | {"brand_name", "support_email", "tone"}
_LIMIT_FIELDS = ("auto_refund_max", "manager_refund_max")
_REQUIRED_FIELDS = ("brand_name", "website_url", "support_email")


class ProfileConflict(ValueError):
    status_code = 409


class IncompleteProfile(ValueError):
    status_code = 422


class InvalidRefundCaps(ValueError):
    status_code = 400


def _profile_config(row):
    return dict(row.config_json or {}) if row else {}


def safe_profile_fields(values):
    """Keep reading historical data even if a value fails an updated validator."""
    candidate = {key: value for key, value in values.items() if key in ProfileFields.model_fields}
    try:
        return ProfileFields.model_validate(candidate)
    except ValidationError as exc:
        for error in exc.errors():
            candidate.pop(error["loc"][0], None)
        return ProfileFields.model_validate(candidate)


def public_support_mailbox(config):
    try:
        return support_mailbox((config.get("brand_settings") or {}).get("support_email") or "")
    except ValueError:
        return ""


def profile(db, tenant):
    config = _profile_config(db.get(PlatformTenantRow, tenant))
    return config, safe_profile_fields(config.get("brand_settings") or {})


def profile_snapshot(db, tenant):
    """Read the account and its visible profile row in one database snapshot."""
    row = db.execute(select(TenantAccountRow, PlatformTenantRow).outerjoin(
        PlatformTenantRow, PlatformTenantRow.tenant_id == TenantAccountRow.id,
    ).where(TenantAccountRow.id == tenant)).one_or_none()
    return tuple(row) if row else (None, None)


def settings(db, tenant):
    account, row = profile_snapshot(db, tenant)
    config = _profile_config(row)
    data = config.get("brand_settings") or {}
    contract = _read_contract(tenant, row, account)
    return BrandSettingsResponse(
        **safe_profile_fields(data).model_dump(),
        brand_name=account.name if account else tenant,
        tone=contract.tone or DEFAULT_BRAND_TONE,
        support_email=data.get("support_email") or "",
        auto_refund_max=contract.limits.auto_refund_max,
        manager_refund_max=contract.limits.manager_refund_max,
        revision=config.get("profile_revision", 0),
    )


def _read_contract(tenant, row, account):
    if platform_tenant_yaml_path(tenant).is_file():
        return load_platform_tenant(tenant)
    return platform_tenant_from_storage(tenant, row, account)


def lock_config(db, tenant):
    """Serialize JSON writers with the tenant row, including first profile creation."""
    if db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    account = db.get(TenantAccountRow, tenant, with_for_update=True, populate_existing=True)
    if account is None:
        raise ProfileConflict("Brand settings are unavailable")
    stored = db.get(PlatformTenantRow, tenant, with_for_update=True, populate_existing=True)
    return account, stored


def _missing_required(values):
    required = {key: values.get(key) or "" for key in _REQUIRED_FIELDS}
    try:
        validated = BrandSettingsUpdate.model_validate(required)
    except ValidationError as exc:
        return [error["loc"][0] for error in exc.errors()]
    return [key for key in _REQUIRED_FIELDS if not getattr(validated, key)]


def save_settings(db, tenant, body: BrandSettingsUpdate, *, require_complete=False):
    """Stage one merged profile update. The caller owns commit or rollback."""
    if platform_tenant_yaml_path(tenant).is_file():
        raise ProfileConflict("reference tenants use versioned YAML; create your own brand to edit settings")
    account, row = lock_config(db, tenant)
    config = _profile_config(row)
    revision = config.get("profile_revision", 0)
    if body.expected_revision is not None and body.expected_revision != revision:
        raise ProfileConflict("Settings changed in another session. Reload before saving.")

    patch = body.model_dump(exclude_unset=True, exclude={"expected_revision"})
    previous = dict(config.get("brand_settings") or {})
    merged = {**previous, **{k: v for k, v in patch.items() if k in _PROFILE_FIELDS}}
    if require_complete and _missing_required(merged):
        raise IncompleteProfile("Enter a brand name, HTTPS website and support email before continuing.")
    if not patch:
        return revision

    contract = dict(config.get("tenant_contract") or {})
    if "brand_name" in patch:
        account.name = patch["brand_name"]
        contract["brand"] = patch["brand_name"]
    if "tone" in patch:
        contract["tone"] = patch["tone"]

    if any(key in patch for key in _LIMIT_FIELDS):
        effective = platform_tenant_from_storage(tenant, row, account).limits
        caps = {key: patch.get(key, Decimal(str(getattr(effective, key)))) for key in _LIMIT_FIELDS}
        if caps["manager_refund_max"] < caps["auto_refund_max"]:
            raise InvalidRefundCaps("manager cap must be at least the automatic cap")
        limits = dict(contract.get("limits") or {})
        for key in _LIMIT_FIELDS:
            limits[key] = float(caps[key])
            if key in patch:
                merged[key] = str(patch[key])
        contract["limits"] = limits
    if contract:
        # Preserve every authored contract field and its version markers.
        config["tenant_contract"] = contract

    if not previous.get("brand_name"):
        config.setdefault("profile_schema_version", 2)
    config["brand_settings"] = merged
    config["profile_revision"] = revision + 1
    if row is None:
        row = PlatformTenantRow(tenant_id=tenant, name=account.name)
        db.add(row)
    elif "brand_name" in patch:
        row.name = account.name
    row.config_json = config
    return revision + 1


def setup(db, tenant):
    config = _profile_config(db.get(PlatformTenantRow, tenant))
    values = config.get("brand_settings") or {}
    saved = bool(values.get("brand_name"))  # Preserve eligibility earned under the former rule.
    if config.get("profile_schema_version") == 2:
        saved = not _missing_required(values)
    policies = db.scalar(select(KnowledgeDocumentRow.id).where(
        KnowledgeDocumentRow.tenant_id == tenant, KnowledgeDocumentRow.active_version_id.is_not(None),
        KnowledgeDocumentRow.deleted.is_(False),
    ).limit(1)) is not None
    progress = config.get("setup_progress") or {}
    from controlplane.knowledge import knowledge_signature
    signature = knowledge_signature(db, tenant)
    accepted = policies and bool(signature) and bool(progress.get("test_accepted")) and (
        progress.get("accepted_knowledge_signature") == signature
    )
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
    return SetupResult(
        current_step="brand" if not saved else "policies" if not policies else "test" if not accepted else "install",
        profile_saved=saved, policies_available=policies, completed=not blockers,
        blockers=blockers, test_accepted=accepted, installation_state=installation,
        policy_active=bool(config.get("policy_assistant_active")),
    )
