"""Create or refresh one brand on your own computer, to try the shopper widget with.

    uv run --env-file .env python scripts/seed_widget_brand.py data/sample_brand/<folder>

The folder holds brand.json (name, website, colour, support_email, support_hours, timezone, greeting,
position "bottom-right" or "bottom-left", icon, policies) and the files it names. Keep real brands'
material out of git.
"""
from __future__ import annotations

import json
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from controlplane.settings import production  # noqa: E402
from controlplane.tenant_context import use_tenant  # noqa: E402
from db.models import PlatformTenantRow  # noqa: E402
from db.session import SessionLocal, init_db  # noqa: E402
from resolv.auth import accounts  # noqa: E402
from resolv.brand import profile  # noqa: E402
from resolv.knowledge import store  # noqa: E402
from resolv.models import create_tables  # noqa: E402


def main(folder: Path) -> None:
    if production():
        raise SystemExit("This is for your own computer only.")
    brand = json.loads((folder / "brand.json").read_text(encoding="utf-8"))
    init_db()
    create_tables()
    email = f"owner@{folder.name.lower()}.example"
    row = accounts.find(email)
    password = None
    if row is None:
        password = secrets.token_urlsafe(12)
        row = accounts.create(email, password, brand["name"])
    tenant = row.tenant_id
    icon = brand.get("icon")  # optional: without one the widget shows the Resolv mark
    profile.save(tenant, brand["name"], brand["website"], support_email=brand["support_email"],
                 support_hours=brand["support_hours"], colour=brand["colour"],
                 logo=(icon, (folder / icon).read_bytes()) if icon else None)
    with SessionLocal() as db:
        config_row = db.get(PlatformTenantRow, tenant) or PlatformTenantRow(tenant_id=tenant, config_json={})
        config = dict(config_row.config_json or {})
        config["brand_settings"] = {**config.get("brand_settings", {}), "timezone": brand["timezone"],
                                    "widget_greeting": brand["greeting"],
                                    "widget_position": brand["position"].replace("-", "_")}
        config_row.config_json = config
        db.merge(config_row)
        db.commit()
    for name in brand["policies"]:
        text = (folder / name).read_text(encoding="utf-8")
        with use_tenant(tenant), SessionLocal() as db:
            store._save(db, tenant, f"page:{name}", brand["name"] + " " + Path(name).stem.replace("-", " "),
                        brand.get("website", ""), text, "Added for local testing")
            db.commit()
    print(f"brand id: {tenant}")
    print(f"sample shop: http://127.0.0.1:8000/_resolv/dev/store?tenant={tenant}")
    if password:
        print(f"owner log in: {email} / {password}  (shown once)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
