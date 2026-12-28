"""Synthetic onboarding transactions under the disposable restricted PostgreSQL role."""
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import secrets
from multiprocessing import get_context
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.engine import make_url


def _apply_patch(tenant, values, ready):
    from controlplane.profile import ProfileConflict, save_settings
    from controlplane.tenant_context import use_tenant
    from db.session import SessionLocal
    from gateway.contracts import BrandSettingsUpdate

    ready.wait(timeout=15)
    try:
        with use_tenant(tenant), SessionLocal() as db:
            save_settings(db, tenant, BrandSettingsUpdate(**values))
            db.commit()
        return 200
    except ProfileConflict:
        return 409


def main():
    url = make_url(os.environ["POSTGRES_TEST_ADMIN_URL"])
    if (url.host, url.port, url.database, url.username) != ("127.0.0.1", 55432, "d2c_test", "testadmin"):
        raise RuntimeError("Dedicated disposable PostgreSQL d2c_test required")
    os.environ.update(DATABASE_URL=url.set(username="d2c_test_app", password="integration-test-only").render_as_string(hide_password=False),
                      APP_ENV="test", AUTH_EMAIL_MODE="capture", OPS_SESSION_SECRET=secrets.token_hex(32),
                      TOOLS_MODE="mock", LIVE_REFUNDS_ENABLED="0", KNOWLEDGE_EMBEDDINGS="none")
    from controlplane.profile import save_settings, settings
    from controlplane.tenant_context import use_tenant
    from db.models import PlatformTenantRow
    from db.session import SessionLocal, engine
    from gateway.contracts import BrandSettingsUpdate
    from identity.accounts import signup

    with engine.connect() as db:
        flags = db.execute(text("SELECT current_user,rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user")).one()
        assert flags == ("d2c_test_app", False, False)
    tenant = signup(uuid4().hex + "@example.test", "synthetic-password")["tenant_id"]
    other = signup(uuid4().hex + "@example.test", "synthetic-password")["tenant_id"]
    with use_tenant(tenant), SessionLocal() as db:
        save_settings(db, tenant, BrandSettingsUpdate(brand_name="Concurrent brand", website_url="https://store.example.test",
                                                      support_email="care@example.test"), require_complete=True)
        db.commit()
        stored = db.get(PlatformTenantRow, tenant)
        config = dict(stored.config_json)
        config["retained_scope"] = {"workflow_version": "synthetic-version"}
        stored.config_json = config
        db.commit()

    def parallel(patches):
        context = get_context("spawn")
        with context.Manager() as manager, ProcessPoolExecutor(max_workers=2, mp_context=context) as pool:
            ready = manager.Barrier(2)
            pending = [pool.submit(_apply_patch, tenant, values, ready) for values in patches]
            return [result.result(timeout=30) for result in pending]
    assert parallel([{"widget_greeting": "Synthetic welcome"}, {"widget_accent_colour": "#123ABC"}]) == [200, 200]
    with use_tenant(tenant), SessionLocal() as db:
        data = settings(db, tenant)
        assert data.widget_greeting == "Synthetic welcome" and data.widget_accent_colour == "#123ABC"
        revision = data.revision
        assert db.get(PlatformTenantRow, tenant).config_json["retained_scope"]["workflow_version"] == "synthetic-version"
    assert sorted(parallel([{"expected_revision": revision, "tone": "Friendly"}, {"expected_revision": revision, "tone": "Concise"}])) == [200, 409]
    identical = {"expected_revision": revision + 1, "widget_greeting": "Same submitted edit"}
    assert sorted(parallel([identical, identical])) == [200, 409]
    with use_tenant(tenant), SessionLocal() as db:
        before = settings(db, tenant).model_dump()
        save_settings(db, tenant, BrandSettingsUpdate(brand_name="Rolled back", widget_position="bottom_left"))
        db.flush()
        db.rollback()
    with use_tenant(tenant), SessionLocal() as db:
        assert settings(db, tenant).model_dump() == before
    with use_tenant(other), SessionLocal() as db:
        assert db.get(PlatformTenantRow, tenant) is None
        assert db.execute(text("UPDATE platform_tenants SET name='denied' WHERE tenant_id=:id"), {"id": tenant}).rowcount == 0
        db.rollback()
    evidence = {"status": "PASS", "runtime_role": flags[0], "disjoint_update_merge": True,
                "same_revision_single_winner": True, "identical_submit_single_winner": True,
                "separate_runtime_processes": True, "rollback_preserves_account_and_profile": True,
                "tenant_config_rls_denial": True, "external_effects": False}
    output = Path(os.getenv("BATCH2_PROFILE_EVIDENCE", "artifacts/batch2/postgres-profile.json"))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, indent=2) + "\n")
    print("Restricted PostgreSQL profile merge, stale revision, rollback and tenant RLS PASS")
    engine.dispose()


if __name__ == "__main__":
    main()
