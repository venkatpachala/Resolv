"""Tables the new product adds. They share the legacy database and engine but never alter a legacy table.

All names start with ``resolv_``. Session, attempt, reset and OAuth-state rows are looked up before a
tenant is known (like the legacy api_keys table), so they carry no tenant row-level security;
``resolv_brand_profiles`` is tenant data and gets the same policy as the legacy tenant tables.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, String, Text, text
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
    logo_url: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


_TABLES = [OwnerSessionRow.__table__, AttemptRow.__table__, PasswordResetRow.__table__,
           OAuthStateRow.__table__, BrandProfileRow.__table__]


def create_tables() -> None:
    Base.metadata.create_all(bind=engine, tables=_TABLES)
    if engine.dialect.name != "postgresql":
        return
    table = BrandProfileRow.__tablename__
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
