"""B1 brand details and the B5 setup checklist (Part 6). The brand always comes from the session."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple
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


DEFAULT_COLOUR = "#0F0F0F"
SWATCHES = [("Ink", "#0F0F0F"), ("Grey", "#5C5C5C"), ("Lime", "#DCF58F"), ("Olive", "#3F4D0F")]
LOGO_MAX_BYTES = 1024 * 1024
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_HOST = re.compile(r"(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
_HEX = re.compile(r"#?[0-9a-fA-F]{6}")


def clean_website(value: str) -> str:
    """'mybrand.com', 'www.mybrand.com/shop' or an https/http address -> 'https://host[/path]'; '' if not a store address."""
    raw = (value or "").strip()
    if not raw or any(ch.isspace() for ch in raw):
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    parts = urlsplit(raw)
    host = (parts.hostname or "").lower()
    if parts.scheme not in {"http", "https"} or parts.username or parts.password or not _HOST.fullmatch(host):
        return ""
    return "https://" + host + (parts.path.rstrip("/") if parts.path not in {"", "/"} else "")


def clean_colour(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return DEFAULT_COLOUR
    return ("#" + raw.lstrip("#")).upper() if _HEX.fullmatch(raw) else ""


def logo_kind(data: bytes) -> str:
    """The image type from the file's own bytes (never its name): png, jpeg or svg; '' if none of them."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    head = data[:2048].lstrip().lower()
    if head.startswith((b"<svg", b"<?xml")) and b"<svg" in data[:4096].lower():
        lowered = data.lower()
        if any(bad in lowered for bad in (b"<script", b"javascript:", b"<foreignobject", b"<iframe")) or re.search(rb"\son[a-z]+\s*=", lowered):
            return ""
        return "image/svg+xml"
    return ""


def validate(name: str, website: str, support_email: str, support_hours: str, colour: str) -> Dict[str, str]:
    errors: Dict[str, str] = {}
    if not (name or "").strip():
        errors["name"] = "Enter your brand name"
    elif len(name.strip()) > 128:
        errors["name"] = "Keep the brand name under 128 characters"
    if not clean_website(website):
        errors["website"] = "Enter your store address, like mybrand.com"
    email = (support_email or "").strip()
    if not _EMAIL.fullmatch(email) or len(email) > 320:
        errors["support_email"] = "Enter the email shoppers and alerts should use, like care@mybrand.com"
    if len((support_hours or "").strip()) > 80:
        errors["support_hours"] = "Keep support hours under 80 characters"
    if not clean_colour(colour):
        errors["colour"] = "Use a six-digit hex colour, like 0F0F0F"
    return errors


def check_logo(data: bytes, size: Optional[int] = None) -> str:
    """The content type of an acceptable logo; raises FieldErrors otherwise. ``size`` is the whole
    upload's size when only its start was read."""
    size = max(size or 0, len(data))
    if size > LOGO_MAX_BYTES:
        raise FieldErrors({"logo": f"Use an image under 1 MB. This one is {size / 1024 / 1024:.1f} MB."})
    kind = logo_kind(data) if data else ""
    if not kind:
        raise FieldErrors({"logo": "Use a PNG, JPG or SVG image"})
    return kind


def load(tenant_id: str) -> dict:
    with use_tenant(tenant_id), SessionLocal() as db:
        tenant = db.get(TenantAccountRow, tenant_id)
        profile = db.get(BrandProfileRow, tenant_id)
        has_logo = bool(profile and profile.logo_data)
        return {
            "name": tenant.name if tenant else "",
            "website": profile.website if profile else "",
            "support_email": profile.support_email if profile else "",
            "support_hours": profile.support_hours if profile else "",
            "colour": (profile.colour if profile and profile.colour else DEFAULT_COLOUR),
            "logo": (f"/brand/{tenant_id}/logo?v={int(profile.updated_at.timestamp())}" if has_logo else ""),
            "logo_name": profile.logo_name if has_logo else "",
            "logo_size": len(profile.logo_data) if has_logo else 0,
        }


def save(tenant_id: str, name: str, website: str, support_email: str = "", support_hours: str = "",
         colour: str = "", logo: Optional[Tuple[str, bytes]] = None, remove_logo: bool = False,
         logo_size: Optional[int] = None) -> dict:
    """Save brand details. ``logo`` is (file name, bytes) for a new upload; ``logo_size`` its full size."""
    errors = validate(name, website, support_email, support_hours, colour)
    logo_type = ""
    if logo is not None:
        try:
            logo_type = check_logo(logo[1], logo_size)
        except FieldErrors as exc:
            errors.update(exc.fields)
    if errors:
        raise FieldErrors(errors)
    with use_tenant(tenant_id), SessionLocal() as db:
        db.get(TenantAccountRow, tenant_id).name = name.strip()
        profile = db.get(BrandProfileRow, tenant_id) or BrandProfileRow(tenant_id=tenant_id)
        profile.website = clean_website(website)
        profile.support_email = support_email.strip()
        profile.support_hours = (support_hours or "").strip()
        profile.colour = clean_colour(colour)
        if logo is not None:
            profile.logo_type, profile.logo_data = logo_type, logo[1]
            profile.logo_name = (logo[0] or "logo")[-255:]
        elif remove_logo:
            profile.logo_type, profile.logo_data, profile.logo_name = "", None, ""
        profile.updated_at = datetime.utcnow()
        db.merge(profile)
        db.commit()
    return load(tenant_id)


def logo_file(tenant_id: str) -> Optional[Tuple[str, bytes]]:
    with use_tenant(tenant_id), SessionLocal() as db:
        profile = db.get(BrandProfileRow, tenant_id)
        if profile is None or not profile.logo_data:
            return None
        return profile.logo_type, profile.logo_data


def checklist(tenant_id: str) -> List[dict]:
    """The setup steps, in order, with done/not done. Later phases add their own steps."""
    from controlplane.knowledge import list_documents

    brand = load(tenant_id)
    with use_tenant(tenant_id), SessionLocal() as db:
        connected = {row.provider for row in db.execute(
            select(ConnectionRow).where(ConnectionRow.tenant_id == tenant_id)).scalars() if row.secret_value}
    try:
        with use_tenant(tenant_id):
            has_policies = any(d["status"] == "ingested" for d in list_documents(tenant_id))
    except Exception:
        has_policies = False
    return [
        {"key": "brand", "label": "Brand details", "done": bool(brand["website"] and brand["support_email"]), "href": "/app/brand"},
        {"key": "shopify", "label": "Connect Shopify", "done": "shopify" in connected, "href": "/app/connections"},
        {"key": "stripe", "label": "Connect Stripe (optional)", "done": "stripe" in connected,
         "href": "/app/connections", "optional": True},
        {"key": "policies", "label": "Add your policies", "done": has_policies, "href": "/app/knowledge"},
    ]
