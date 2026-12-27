"""Add mailbox ownership evidence and narrowly scoped pre-authentication rows."""

from sqlalchemy import inspect, text

REGISTRATION_SCOPE = "__owner_registration__"
RUNTIME_ROLES = ("d2c_test_app", "d2c_app", "resolv_app")
TABLE_SCOPES = {
    "pending_registrations": "app.registration_id",
    "oauth_requests": "app.oauth_state",
    "federated_identities": "app.federated_id",
}


def install_identity_privileges(connection, role):
    """Install only the privileges/policies for a provisioned runtime role."""
    if role not in RUNTIME_ROLES:
        raise ValueError("Unknown owner identity runtime role")
    exists = connection.execute(
        text("SELECT NOT (rolsuper OR rolbypassrls) FROM pg_roles WHERE rolname=:role"),
        {"role": role},
    ).scalar_one_or_none()
    if exists is None:
        return
    if not exists:
        raise RuntimeError("Owner identity runtime role must respect RLS")
    for table, setting in TABLE_SCOPES.items():
        name = f"owner_identity_{role}"
        exact = f"id = current_setting('{setting}', true)"
        account_view = (
            " OR owner_id = current_setting('app.identity_owner', true)"
            if table == "federated_identities" else ""
        )
        expired = (
            " OR (current_setting('app.auth_cleanup', true) = '1' AND expires_at <= CURRENT_TIMESTAMP AT TIME ZONE 'UTC')"
            if table != "federated_identities" else ""
        )
        for operation in ("select", "insert", "update", "delete"):
            connection.exec_driver_sql(f"DROP POLICY IF EXISTS {name}_{operation} ON public.{table}")
        connection.exec_driver_sql(
            f"CREATE POLICY {name}_select ON public.{table} FOR SELECT TO {role} USING ({exact}{account_view}{expired})"
        )
        connection.exec_driver_sql(
            f"CREATE POLICY {name}_insert ON public.{table} FOR INSERT TO {role} WITH CHECK ({exact})"
        )
        if table == "pending_registrations":
            connection.exec_driver_sql(
                f"CREATE POLICY {name}_update ON public.{table} FOR UPDATE TO {role} USING ({exact}) WITH CHECK ({exact})"
            )
        if table != "federated_identities":
            connection.exec_driver_sql(
                f"CREATE POLICY {name}_delete ON public.{table} FOR DELETE TO {role} USING ({exact}{expired})"
            )
        connection.exec_driver_sql(f"REVOKE ALL ON public.{table} FROM {role}")
        connection.exec_driver_sql(f"GRANT SELECT, INSERT ON public.{table} TO {role}")
        if table != "federated_identities":
            connection.exec_driver_sql(f"GRANT DELETE ON public.{table} TO {role}")
        if table == "pending_registrations":
            connection.exec_driver_sql(
                f"GRANT UPDATE (otp_digest, generation, attempts, code_expires_at, resend_after) ON public.{table} TO {role}"
            )


def migrate_owner_identity(connection):
    from db import models
    from db.session import Base

    if "email_verified_at" not in {field["name"] for field in inspect(connection).get_columns("owner_accounts")}:
        connection.exec_driver_sql("ALTER TABLE owner_accounts ADD COLUMN email_verified_at TIMESTAMP")
    for table in TABLE_SCOPES:
        Base.metadata.tables[table].create(connection, checkfirst=True)

    boundary = f"(tenant_id = '{REGISTRATION_SCOPE}') = (kind = 'signup_verification')"
    if connection.dialect.name == "postgresql":
        for table in TABLE_SCOPES:
            connection.exec_driver_sql(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
            connection.exec_driver_sql(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
        for role in RUNTIME_ROLES:
            install_identity_privileges(connection, role)
        connection.exec_driver_sql(
            f"ALTER TABLE public.delivery_outbox ADD CONSTRAINT ck_signup_mail_scope CHECK ({boundary})"
        )
        for table, field in (("tenants", "id"), ("owner_accounts", "tenant_id"), ("api_keys", "tenant_id")):
            connection.exec_driver_sql(
                f"ALTER TABLE public.{table} ADD CONSTRAINT ck_auth_reserved_scope CHECK ({field} <> '{REGISTRATION_SCOPE}')"
            )
    else:
        for action in ("INSERT", "UPDATE"):
            for table, field in (("tenants", "id"), ("owner_accounts", "tenant_id"), ("api_keys", "tenant_id")):
                connection.exec_driver_sql(
                    f"CREATE TRIGGER reserved_auth_scope_{table}_{action.lower()} BEFORE {action} ON {table} "
                    f"WHEN NEW.{field} = '{REGISTRATION_SCOPE}' BEGIN SELECT RAISE(ABORT, 'reserved auth scope'); END"
                )
            expression = boundary.replace("tenant_id", "NEW.tenant_id").replace("kind", "NEW.kind")
            connection.exec_driver_sql(
                f"CREATE TRIGGER signup_mail_scope_{action.lower()} BEFORE {action} ON delivery_outbox "
                f"WHEN NOT ({expression}) BEGIN SELECT RAISE(ABORT, 'invalid signup mail scope'); END"
            )
