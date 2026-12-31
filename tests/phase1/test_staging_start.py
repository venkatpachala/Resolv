"""Staging and production start the app as a login that cannot change tables: start-up only checks."""
import pytest

import resolv.app as app_module
import resolv.models as models


def test_production_start_refuses_a_database_that_is_not_set_up(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setattr(models, "missing_schema", lambda: ["table resolv_brand_profiles"])
    monkeypatch.setattr(app_module, "create_tables", lambda: pytest.fail("must not change tables in production"))
    with pytest.raises(RuntimeError) as raised:
        app_module.check_schema()
    assert "resolv_brand_profiles" in str(raised.value) and "supabase_setup.py" in str(raised.value)


def test_production_start_changes_nothing_when_the_database_is_ready(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setattr(models, "missing_schema", lambda: [])
    monkeypatch.setattr(app_module, "create_tables", lambda: pytest.fail("must not change tables in production"))
    app_module.check_schema()


def test_development_start_creates_what_is_missing(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    made = []
    monkeypatch.setattr(app_module, "create_tables", lambda: made.append(True))
    app_module.check_schema()
    assert made == [True]
