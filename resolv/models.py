"""Tables the new product adds. They share the legacy database and engine but never alter a legacy table.

All names start with ``resolv_``. Session, attempt, reset and OAuth-state rows are looked up before a
tenant is known (like the legacy api_keys table), so they carry no tenant row-level security;
``resolv_brand_profiles`` and the ``resolv_polic*`` tables are tenant data and get the same policy as the legacy tenant tables.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, LargeBinary, String, Text, UniqueConstraint, inspect, text
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base, engine


def utcnow() -> datetime:
    return datetime.utcnow()


class OwnerSessionRow(Base):
    """One signed-in browser. The cookie holds a random token; only its SHA-256 is stored."""

    __tablename__ = "resolv_owner_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(64), index=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class AttemptRow(Base):
    """Rate-limit and lockout events, e.g. ``login-fail:<email>`` or ``signup:<ip>``."""

    __tablename__ = "resolv_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(320), index=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class PasswordResetRow(Base):
    __tablename__ = "resolv_password_resets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # SHA-256 of the emailed token
    owner_id: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class OAuthStateRow(Base):
    """One sign-in or store-connect round trip (Google, Shopify). Used once."""

    __tablename__ = "resolv_oauth_states"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # SHA-256 of the state value
    provider: Mapped[str] = mapped_column(String(32))
    nonce: Mapped[str] = mapped_column(String(128), default="")
    verifier: Mapped[str] = mapped_column(String(128), default="")
    next_path: Mapped[str] = mapped_column(String(512), default="")
    tenant_id: Mapped[str] = mapped_column(String(64), default="")
    shop: Mapped[str] = mapped_column(String(256), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class BrandProfileRow(Base):
    """B1 brand details beyond the name (the name stays on the legacy tenants row)."""

    __tablename__ = "resolv_brand_profiles"

    tenant_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    website: Mapped[str] = mapped_column(String(512), default="")
    logo_url: Mapped[str] = mapped_column(Text, default="")  # unused since logos are uploaded; kept for old rows
    support_email: Mapped[str] = mapped_column(String(320), default="")
    support_hours: Mapped[str] = mapped_column(String(80), default="")
    colour: Mapped[str] = mapped_column(String(7), default="#0F0F0F")
    logo_type: Mapped[str] = mapped_column(String(32), default="")
    logo_data: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    logo_name: Mapped[str] = mapped_column(String(255), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class PolicyImportRow(Base):
    """One "read my policies" run: what was read, the rules found, and whether the owner confirmed them.
    Nothing here is visible to the bot."""

    __tablename__ = "resolv_policy_imports"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(16), default="reading")  # reading, ready, failed, done
    detail: Mapped[str] = mapped_column(Text, default="")
    sources: Mapped[str] = mapped_column(Text, default="[]")  # JSON: [{label, url, text}]
    rules: Mapped[str] = mapped_column(Text, default="[]")  # JSON: see resolv.knowledge.check
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PolicyRow(Base):
    """One policy the bot may use. ``snapshot_id`` is the live copy in the legacy knowledge tables."""

    __tablename__ = "resolv_policies"
    __table_args__ = (UniqueConstraint("tenant_id", "key", name="uq_resolv_policy_key"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    key: Mapped[str] = mapped_column(String(255))  # "topic:returns" or "page:<label>"
    title: Mapped[str] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(255), default="")
    version: Mapped[int] = mapped_column(Integer, default=0)
    snapshot_id: Mapped[str] = mapped_column(String(64), default="")  # empty when deleted
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class PolicyVersionRow(Base):
    """Every saved text of a policy, so any of them can be restored."""

    __tablename__ = "resolv_policy_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    policy_id: Mapped[str] = mapped_column(String(64), index=True)
    number: Mapped[int] = mapped_column(Integer)
    body: Mapped[str] = mapped_column(Text)
    note: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SetupRow(Base):
    """What the setup steps and settings need to remember and nothing else holds."""

    __tablename__ = "resolv_setup"

    tenant_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tested_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    installed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    greeting: Mapped[str] = mapped_column(String(140), default="")
    position: Mapped[str] = mapped_column(String(8), default="right")
    dismissed: Mapped[str] = mapped_column(Text, default="[]")  # JSON: unanswered questions the owner dismissed


_TABLES = [OwnerSessionRow.__table__, AttemptRow.__table__, PasswordResetRow.__table__,
           OAuthStateRow.__table__, BrandProfileRow.__table__, PolicyImportRow.__table__,
           PolicyRow.__table__, PolicyVersionRow.__table__, SetupRow.__table__]


# Columns added after a table first shipped: (table, column, SQL type and default).
_LATER_COLUMNS = [
    ("resolv_brand_profiles", "support_email", "VARCHAR(320) DEFAULT '' NOT NULL"),
    ("resolv_brand_profiles", "support_hours", "VARCHAR(80) DEFAULT '' NOT NULL"),
    ("resolv_brand_profiles", "colour", "VARCHAR(7) DEFAULT '#0F0F0F' NOT NULL"),
    ("resolv_brand_profiles", "logo_type", "VARCHAR(32) DEFAULT '' NOT NULL"),
    ("resolv_brand_profiles", "logo_data", "BLOB"),
    ("resolv_brand_profiles", "logo_name", "VARCHAR(255) DEFAULT '' NOT NULL"),
]
_TENANT_LOCKED = [BrandProfileRow.__tablename__, PolicyImportRow.__tablename__,
                  PolicyRow.__tablename__, PolicyVersionRow.__tablename__,
                  SetupRow.__tablename__]


def missing_schema() -> list[str]:
    """What create_tables would still have to change. Empty means nothing to do."""
    found = inspect(engine)
    names = set(found.get_table_names())
    todo = [f"table {t.name}" for t in _TABLES if t.name not in names]
    for table, column, _ in _LATER_COLUMNS:
        if table in names and column not in {c["name"] for c in found.get_columns(table)}:
            todo.append(f"column {table}.{column}")
    if engine.dialect.name == "postgresql":
        with engine.connect() as conn:
            have = {row[0] for row in conn.execute(text("SELECT tablename FROM pg_policies WHERE policyname LIKE 'resolv_tenant_%'"))}
        todo += [f"policy on {t}" for t in _TENANT_LOCKED if t not in have]
    return todo


def create_tables() -> None:
    """Create or update the new tables. Does nothing when everything is already there, so the app
    can start as a login that may not change the schema (Supabase's d2c_app)."""
    if not missing_schema():
        return
    Base.metadata.create_all(bind=engine, tables=_TABLES)
    found = inspect(engine)
    for table, column, sql_type in _LATER_COLUMNS:
        if column not in {c["name"] for c in found.get_columns(table)}:
            if engine.dialect.name == "postgresql":
                sql_type = sql_type.replace("BLOB", "BYTEA")
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}"))
    if engine.dialect.name != "postgresql":
        return
    for table in _TENANT_LOCKED:
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
            conn.execute(text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
            conn.execute(text(f"DROP POLICY IF EXISTS resolv_tenant_{table} ON {table}"))
            conn.execute(text(
                f"CREATE POLICY resolv_tenant_{table} ON {table} "
                "USING (current_setting('app.tenant_id', true) <> '' "
                "AND tenant_id = current_setting('app.tenant_id', true)) "
                "WITH CHECK (tenant_id = current_setting('app.tenant_id', true))"
            ))
