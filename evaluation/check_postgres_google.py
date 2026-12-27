"""Run Google identity checks against the dedicated restricted-role CI database."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import secrets
from threading import Barrier
from urllib.parse import parse_qs, urlsplit
import uuid

from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url


def run_parallel(method):
    barrier = Barrier(2)

    def run(index):
        barrier.wait(timeout=20)
        return method(index)

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(run, range(2)))


def main():
    admin_url = make_url(os.environ["POSTGRES_TEST_ADMIN_URL"])
    if (admin_url.host, admin_url.port, admin_url.database, admin_url.username) != ("127.0.0.1", 55432, "d2c_test", "testadmin"):
        raise RuntimeError("Google PostgreSQL qualification requires the dedicated local d2c_test database")
    app_url = admin_url.set(username="d2c_test_app", password="integration-test-only")
    os.environ.update(DATABASE_URL=app_url.render_as_string(hide_password=False), APP_ENV="development",
                      OPS_SESSION_SECRET=secrets.token_hex(32), TOOLS_MODE="mock", LIVE_REFUNDS_ENABLED="0")

    from db.migrate import verify_schema
    from db.models import FederatedIdentityRow, OAuthRequestRow, OwnerAccountRow
    from db.session import SessionLocal, engine
    from identity.accounts import signup
    from identity.federation import google_session
    from identity.google_auth import GoogleConfig, GoogleFlowError, GoogleIdentity, begin, consume
    from identity.security_sessions import digest, lookup

    admin = create_engine(admin_url)
    try:
        verify_schema(admin)
        with engine.connect() as db:
            flags = db.execute(text("SELECT current_user, rolsuper, rolbypassrls, version() FROM pg_roles WHERE rolname=current_user")).one()
            assert tuple(flags[:3]) == ("d2c_test_app", False, False)
            assert not db.scalar(text("SELECT has_schema_privilege(current_user, 'public', 'CREATE')"))
            for table in ("oauth_requests", "federated_identities"):
                assert db.scalar(text("SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE oid=to_regclass(:table)"), {"table": f"public.{table}"})
                assert not db.scalar(text("SELECT has_table_privilege(current_user, :table, 'UPDATE')"), {"table": table})

        config = GoogleConfig("local-postgres.apps.googleusercontent.com", "synthetic-config", "https://resolv.example.test")
        location, binding = begin(config, "/app/account", "synthetic-postgres-" + uuid.uuid4().hex)
        state = parse_qs(urlsplit(location).query)["state"][0]
        state_id = digest(state)
        with SessionLocal() as db:
            assert db.get(OAuthRequestRow, state_id) is None
            db.execute(text("SELECT set_config('app.oauth_state', :id, true)"), {"id": digest(secrets.token_urlsafe(32))})
            assert db.get(OAuthRequestRow, state_id) is None
            db.execute(text("SELECT set_config('app.oauth_state', :id, true)"), {"id": state_id})
            assert db.get(OAuthRequestRow, state_id).browser_digest == digest(binding)
        with SessionLocal() as db:
            assert db.get(OAuthRequestRow, state_id) is None
        assert consume(state, secrets.token_urlsafe(32)) is None
        assert sum(attempt is not None for attempt in run_parallel(lambda _: consume(state, binding))) == 1
        assert consume(state, binding) is None
        print("PostgreSQL Google callback state scope, browser binding, concurrency and replay PASS", flush=True)

        subject = uuid.uuid4().hex
        email = uuid.uuid4().hex + "@gmail.com"
        identity = GoogleIdentity(subject, email, True)

        def sign_in(_):
            try:
                return google_session(identity)
            except GoogleFlowError as exc:
                assert str(exc) in {"owner_unavailable", "ownership_proof_required"}
                return None

        outcomes = run_parallel(sign_in)
        assert sum(outcome is not None and outcome[1] for outcome in outcomes) == 1
        token, created = google_session(identity)
        assert not created and lookup(token, "owner", fresh=True) and lookup(token, "ops", fresh=True) is None
        owner = lookup(token, "owner", fresh=True)
        with SessionLocal() as db:
            identifier = digest("google:" + subject)
            assert db.get(FederatedIdentityRow, identifier) is None
            db.execute(text("SELECT set_config('app.federated_id', :id, true)"), {"id": identifier})
            assert db.get(FederatedIdentityRow, identifier).owner_id == owner["actor_id"]
            assert db.scalars(select(OwnerAccountRow.id).where(OwnerAccountRow.email == email)).all() == [owner["actor_id"]]
        claimed_email = uuid.uuid4().hex + "@gmail.com"
        signup(claimed_email, "synthetic-password")
        try:
            google_session(GoogleIdentity(uuid.uuid4().hex, claimed_email, True))
        except GoogleFlowError as exc:
            assert str(exc) == "ownership_proof_required"
        else:
            raise AssertionError("Email equality linked an existing account")
        print("PostgreSQL Google subject concurrency, canonical owner session and existing-account collision PASS", flush=True)

        evidence = {
            "status": "PASS",
            "postgresql": flags[3].split(",")[0],
            "runtime_role": flags[0],
            "forced_rls": True,
            "single_concurrent_state_consumer": True,
            "single_concurrent_subject_provisioner": True,
            "owner_session_and_ops_separation": True,
            "existing_email_collision_denied": True,
            "provider_network_used": False,
        }
        path = Path(os.getenv("GOOGLE_POSTGRES_EVIDENCE", "artifacts/batch1b/google-postgres-integration.json"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    finally:
        engine.dispose()
        admin.dispose()


if __name__ == "__main__":
    main()
