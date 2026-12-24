"""B1 brand details and the B5 setup checklist (Part 6). The brand always comes from the session."""
from __future__ import annotations

from typing import Dict, List
from urllib.parse import urlsplit

from sqlalchemy import select

from controlplane.tenant_context import use_tenant
from db.models import ConnectionRow, TenantAccountRow
from db.session import SessionLocal
from resolv.models import BrandProfileRow


class FieldErrors(ValueError):
    def __init__(self, fields: Dict[str, str]):
        super().__init__("; ".join(fields.values()))
        self.fields = fields


def _https_url(value: str) -> bool:
    parts = urlsplit(value or "")
    return parts.scheme == "https" and bool(parts.netloc) and " " not in value


def validate(name: str, website: str, logo_url: str) -> Dict[str, str]:
    errors: Dict[str, str] = {}
    if not (name or "").strip():
        errors["name"] = "Enter your brand name"
    elif len(name.strip()) > 128:
        errors["name"] = "Keep the brand name under 128 characters"
    if not _https_url((website or "").strip()):
        errors["website"] = "Enter your store's address, starting https://"
    if (logo_url or "").strip() and not _https_url(logo_url.strip()):
        errors["logo_url"] = "Use an image address starting https://"
    return errors


def load(tenant_id: str) -> dict:
    with use_tenant(tenant_id), SessionLocal() as db:
        tenant = db.get(TenantAccountRow, tenant_id)
        profile = db.get(BrandProfileRow, tenant_id)
        return {"name": tenant.name if tenant else "", "website": profile.website if profile else "",
                "logo_url": profile.logo_url if profile else ""}


def save(tenant_id: str, name: str, website: str, logo_url: str) -> dict:
    errors = validate(name, website, logo_url)
    if errors:
        raise FieldErrors(errors)
    with use_tenant(tenant_id), SessionLocal() as db:
        db.get(TenantAccountRow, tenant_id).name = name.strip()
        profile = db.get(BrandProfileRow, tenant_id) or BrandProfileRow(tenant_id=tenant_id)
        profile.website, profile.logo_url = website.strip(), (logo_url or "").strip()
        db.merge(profile)
        db.commit()
    return load(tenant_id)


def checklist(tenant_id: str) -> List[dict]:
    """The setup steps, in order, with done/not done. Later phases add their own steps."""
    from controlplane.knowledge import list_documents

    brand = load(tenant_id)
    with use_tenant(tenant_id), SessionLocal() as db:
        connected = {row.provider for row in db.execute(
            select(ConnectionRow).where(ConnectionRow.tenant_id == tenant_id)).scalars() if row.secret_value}
    try:
        with use_tenant(tenant_id):
            has_policies = bool(list_documents(tenant_id))
    except Exception:
        has_policies = False
    return [
        {"key": "brand", "label": "Brand details", "done": bool(brand["website"]), "href": "/app/brand"},
        {"key": "shopify", "label": "Connect Shopify", "done": "shopify" in connected, "href": "/app/connections"},
        {"key": "stripe", "label": "Connect Stripe (optional)", "done": "stripe" in connected,
         "href": "/app/connections", "optional": True},
        {"key": "policies", "label": "Add your policies", "done": has_policies, "href": "/app/knowledge"},
    ]
