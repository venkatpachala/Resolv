"""Forward security lifecycle; existing revisions001–003 are immutable."""
from sqlalchemy import text

TABLES=('security_sessions','password_resets','auth_locks','security_audit','tenant_pauses')


def migrate_security(conn):
    from db.session import Base
    from db import models
    for name in TABLES:
        Base.metadata.tables[name].create(conn,checkfirst=True)
    if conn.dialect.name=='postgresql':
        # Security/pre-auth tables have no merchant SQL interface. Runtime role
        # restriction is installed by the separate reviewed deployment grant plan.
        for name in TABLES:
            conn.execute(text(f'ALTER TABLE {name} ENABLE ROW LEVEL SECURITY'))
            conn.execute(text(f'ALTER TABLE {name} FORCE ROW LEVEL SECURITY'))
            # Local dedicated checker role and explicit hosted runtime only.
            for role in ('d2c_test_app','resolv_app'):
                exists=conn.execute(text('SELECT 1 FROM pg_roles WHERE rolname=:role'),{'role':role}).first()
                if exists:
                    predicate="tenant_id=current_setting('app.tenant_id',true)" if name=='tenant_pauses' else 'true'
                    conn.execute(text(f'CREATE POLICY security_runtime_{role} ON {name} TO {role} USING ({predicate}) WITH CHECK ({predicate})'))

    if conn.dialect.name=='postgresql':
        conn.execute(text("CREATE FUNCTION security_audit_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'security audit is append only'; END $$"))
        conn.execute(text('CREATE TRIGGER immutable_security_audit BEFORE UPDATE OR DELETE ON security_audit FOR EACH ROW EXECUTE FUNCTION security_audit_immutable()'))
    else:
        for operation in ('UPDATE','DELETE'):
            conn.exec_driver_sql(f"CREATE TRIGGER security_audit_{operation.lower()} BEFORE {operation} ON security_audit BEGIN SELECT RAISE(ABORT,'security audit is append only'); END")
