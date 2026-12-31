"""Dedicated CI database only. Exercises policies with a non-bypass application role."""
import os
import uuid
from sqlalchemy import create_engine, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import DBAPIError


def grant_fixture_tables(conn):
    """Legacy fixture grants must preserve migration 007's read-only sidecars."""
    from db.session import Base
    import db.models
    from db.knowledge_processing_models import TABLE_NAMES
    for name in sorted(set(Base.metadata.tables) - set(TABLE_NAMES)):
        conn.exec_driver_sql(f'GRANT SELECT, INSERT, UPDATE, DELETE ON public."{name}" TO d2c_test_app')
    conn.exec_driver_sql('GRANT SELECT ON public.schema_migrations TO d2c_test_app')


def main():
    admin_url = os.environ["POSTGRES_TEST_ADMIN_URL"]
    if make_url(admin_url).database != "d2c_test":
        raise RuntimeError("PostgreSQL integration checks require the dedicated d2c_test database")
    os.environ["DATABASE_URL"] = admin_url
    from db.session import init_db, engine
    from db.models import SessionRow, CaseRow, MessageRow, CustomerSessionRow
    from controlplane.tenant_context import use_tenant
    # Migration004 installs role-specific policies only for provisioned roles.
    # Provision the restricted fixture identity before a fresh schema lifecycle.
    with engine.begin() as conn:
        conn.execute(text("""DO $$ BEGIN
            CREATE ROLE d2c_test_app LOGIN PASSWORD 'integration-test-only' NOSUPERUSER NOBYPASSRLS;
            EXCEPTION WHEN duplicate_object THEN NULL; END $$;"""))
    init_db()
    with engine.begin() as conn:
        conn.execute(text("REVOKE CREATE ON SCHEMA public FROM PUBLIC"))
        conn.execute(text("GRANT USAGE ON SCHEMA public TO d2c_test_app"))
        grant_fixture_tables(conn)
        conn.execute(text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO d2c_test_app"))
        from db.migrations_v5 import install_identity_privileges
        install_identity_privileges(conn, "d2c_test_app")
    app_url = make_url(admin_url).set(username="d2c_test_app", password="integration-test-only")
    app_engine = create_engine(app_url, pool_size=1, max_overflow=0)
    factory = sessionmaker(app_engine)
    tenant_a, tenant_b, session_id, case_id = [uuid.uuid4().hex for _ in range(4)]
    with use_tenant(tenant_a), factory() as db:
        from datetime import datetime, timedelta
        auth_id = uuid.uuid4().hex
        db.add(CustomerSessionRow(id=auth_id, tenant_id=tenant_a, customer_ref="fixture",
                                 expires_at=datetime.utcnow() + timedelta(hours=1)))
        db.add(SessionRow(session_id=session_id, tenant_id=tenant_a, customer_id="fixture"))
        db.flush()
        db.add(CaseRow(case_id=case_id, session_id=session_id, tenant_id=tenant_a, customer_id="fixture"))
        db.flush()
        db.add(MessageRow(session_id=session_id, case_id=case_id, role="user", content="private fixture"))
        db.commit()
    with app_engine.connect() as conn:
        flags = conn.execute(text("SELECT current_user, current_database(), version(), rolsuper, rolbypassrls FROM pg_roles WHERE rolname=current_user")).one()
        assert flags[0] == 'd2c_test_app' and flags[1] == 'd2c_test'
        assert not flags[3] and not flags[4]
        assert not conn.execute(text("SELECT has_schema_privilege(current_user,'public','CREATE')")).scalar_one()
        print('PostgreSQL restricted-role environment:', flags[0], flags[1], flags[2].split(',')[0])
    with use_tenant(tenant_b), factory() as db:
        assert db.execute(update(CaseRow).where(CaseRow.case_id == case_id).values(status='forged')).rowcount == 0
        db.rollback()
    with use_tenant(tenant_a), factory() as db:
        try:
            db.add(CaseRow(case_id=uuid.uuid4().hex, tenant_id=tenant_b, session_id=session_id, customer_id='fixture'))
            db.commit()
        except ValueError as exc:
            assert str(exc) == 'Cross-tenant parent association'
            db.rollback()
        else:
            raise AssertionError('ORM accepted cross-tenant parent association')
    # Core INSERT bypasses ORM before_flush only, never PostgreSQL RLS/triggers.
    # This independently proves the database boundary instead of broadening the
    # exception caught by the application-layer assertion above.
    with use_tenant(tenant_a), factory() as db:
        try:
            db.execute(CaseRow.__table__.insert().values(case_id=uuid.uuid4().hex,
                tenant_id=tenant_b, session_id=session_id, customer_id='fixture', provenance='LEGACY'))
            db.commit()
        except DBAPIError as exc:
            assert exc.orig.pgcode in {'42501','P0001'}
            assert 'row-level security' in str(exc.orig) or 'invalid case parent' in str(exc.orig)
            db.rollback()
        else:
            raise AssertionError('restricted SQL accepted cross-tenant association')
    with use_tenant(tenant_a), factory() as db:
        valid_id = uuid.uuid4().hex
        db.execute(CaseRow.__table__.insert().values(case_id=valid_id,
            tenant_id=tenant_a, session_id=session_id, customer_id='fixture', provenance='LEGACY'))
        db.commit()
        assert db.get(CaseRow, valid_id) is not None
    # A parent hidden by RLS must not be usable by a same-tenant child either.
    with use_tenant(tenant_b), factory() as db:
        try:
            db.execute(CaseRow.__table__.insert().values(case_id=uuid.uuid4().hex,
                tenant_id=tenant_b, session_id=session_id, customer_id='fixture', provenance='LEGACY'))
            db.commit()
        except DBAPIError as exc:
            assert exc.orig.pgcode == 'P0001' and 'invalid case parent' in str(exc.orig)
            db.rollback()
        else:
            raise AssertionError('database accepted an RLS-hidden parent')
    for tenant, visible in ((tenant_a, True), (tenant_b, False), ("", False), (tenant_a, True)):
        with use_tenant(tenant), factory() as db:
            assert bool(db.execute(select(CaseRow).where(CaseRow.case_id == case_id)).scalars().all()) == visible
            assert bool(db.execute(select(MessageRow).where(MessageRow.case_id == case_id)).scalars().all()) == visible
    with use_tenant(""), factory() as db:
        assert db.get(CustomerSessionRow, auth_id) is None
        db.execute(text("SELECT set_config('app.customer_session_id', :token, true)"), {"token": auth_id})
        assert db.get(CustomerSessionRow, auth_id) is not None
    with use_tenant(""), factory() as db:
        assert db.get(CustomerSessionRow, auth_id) is None
    with use_tenant(tenant_b), factory() as db:
        try:
            db.add(SessionRow(session_id=uuid.uuid4().hex, tenant_id=tenant_a, customer_id="forged"))
            db.commit()
        except DBAPIError as exc:
            assert exc.orig.pgcode == '42501' and 'row-level security' in str(exc.orig)
            db.rollback()
        else:
            raise AssertionError("RLS accepted a cross-tenant insert")
    app_engine.dispose()
    print("PostgreSQL RLS PASS: case and message isolation, pooled-connection reset, forbidden insert")


if __name__ == "__main__":
    main()
