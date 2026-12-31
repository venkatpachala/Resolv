"""scripts/supabase_setup.py: the parts that run without a live Supabase project."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REF = "qvswhqssiknfgldjgwar"


def _load():
    spec = importlib.util.spec_from_file_location("supabase_setup", ROOT / "scripts" / "supabase_setup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pooler_admin_url_becomes_the_app_role_url_on_the_same_pooler():
    s = _load()
    admin = f"postgresql://postgres.{REF}:admin-secret@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    app = s.app_url_from_admin(admin, "app-secret")
    assert app == (f"postgresql://d2c_app.{REF}:app-secret@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
                   "?sslmode=require")
    assert "admin-secret" not in app


def test_direct_admin_url_becomes_the_plain_app_role_url():
    s = _load()
    app = s.app_url_from_admin(f"postgresql://postgres:x@db.{REF}.supabase.co:5432/postgres", "pw")
    assert app == f"postgresql://d2c_app:pw@db.{REF}.supabase.co:5432/postgres?sslmode=require"


@pytest.mark.parametrize("url", [
    "sqlite:///./data/local-support.db",
    "postgresql://postgres:x@localhost:55432/d2c_test",
    "postgresql://postgres:x@evil-supabase.co.example.com:5432/postgres",
    "",
])
def test_refuses_anything_that_is_not_a_supabase_postgres_url(url):
    s = _load()
    with pytest.raises(SystemExit):
        s.require_supabase(url)


def test_upsert_env_replaces_an_existing_line_and_keeps_the_rest(tmp_path):
    s = _load()
    env = tmp_path / ".env"
    env.write_bytes(b"A=1\r\nSUPABASE_DATABASE_URL=old\r\nB=2\r\n")
    s.upsert_env(env, "SUPABASE_DATABASE_URL", "new")
    assert env.read_bytes() == b"A=1\r\nSUPABASE_DATABASE_URL=new\r\nB=2\r\n"


def test_upsert_env_appends_when_missing_even_without_a_final_newline(tmp_path):
    s = _load()
    env = tmp_path / ".env"
    env.write_bytes(b"A=1")
    s.upsert_env(env, "SUPABASE_DATABASE_URL", "new")
    assert env.read_bytes() == b"A=1\nSUPABASE_DATABASE_URL=new\n"


def test_the_lockdown_revokes_the_supabase_web_api_roles_from_every_table():
    s = _load()
    sql = " ".join(s.LOCKDOWN_SQL)
    for role in ("anon", "authenticated"):
        assert role in sql
    assert "REVOKE ALL ON ALL TABLES IN SCHEMA public" in sql
    assert "ALTER DEFAULT PRIVILEGES" in sql
