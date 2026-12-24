"""Create a ready-to-test brand in your LOCAL database: owner login plus three real policy PDFs.

    uv run --env-file .env python scripts/seed_pilot.py

Safe to run again: it reuses the account and skips policies that are already uploaded.
It refuses to run unless DATABASE_URL is a local SQLite file. Orders in mock mode are
built in (any order number returns a delivered, paid test order), so none are seeded.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

POLICIES = ROOT / "evaluation" / "knowledge" / "policies"
DEFAULT_EMAIL = "pilot@example.com"
DEFAULT_PASSWORD = "resolv-dev-pass"  # local development only
DEFAULT_BRAND = "Pilot Test Brand"


def _require_local_sqlite(url: str) -> None:
    if not url.startswith("sqlite:"):
        raise RuntimeError(
            "seed_pilot only runs against a local SQLite database "
            f"(DATABASE_URL starts with {url.split(':', 1)[0]!r}). Point DATABASE_URL at a local file."
        )


def seed(email: str = DEFAULT_EMAIL, password: str = DEFAULT_PASSWORD,
         brand_name: str = DEFAULT_BRAND, database_url: str | None = None) -> dict:
    from db.session import get_database_url
    _require_local_sqlite(database_url if database_url is not None else get_database_url())

    from controlplane.knowledge import list_documents, store_pdf
    from db.session import ensure_schema
    from identity.accounts import signup, tenant_for_credentials

    ensure_schema()
    tenant_id = tenant_for_credentials(email, password)
    created = tenant_id is None
    if created:
        tenant_id = signup(email, password, brand_name=brand_name)["tenant_id"]

    have = {doc["filename"] for doc in list_documents(tenant_id)}
    for pdf in sorted(POLICIES.glob("*.pdf")):
        if pdf.name not in have:
            store_pdf(tenant_id, pdf.name, pdf.read_bytes())
    documents = [doc["filename"] for doc in list_documents(tenant_id)]
    return {"tenant_id": tenant_id, "email": email, "password": password,
            "created": created, "documents": documents}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--email", default=DEFAULT_EMAIL)
    parser.add_argument("--password", default=DEFAULT_PASSWORD)
    parser.add_argument("--brand", default=DEFAULT_BRAND)
    args = parser.parse_args()
    try:
        out = seed(args.email, args.password, args.brand)
    except RuntimeError as exc:
        print(f"refused: {exc}")
        return 2
    print(("created" if out["created"] else "already there") + f": brand {out['tenant_id']}")
    print(f"  owner login : {out['email']} / {out['password']}")
    print(f"  policies    : {', '.join(out['documents'])}")
    print(f"  widget page : http://127.0.0.1:8000/w/{out['tenant_id']}")
    print("  orders      : mock mode returns a delivered, paid test order for any order number")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
