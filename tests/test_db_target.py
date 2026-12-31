"""Which database the test run uses, and the guard that keeps it away from real data."""
from pathlib import Path

import pytest

from tests.db_target import resolve_test_database_url

TMP = Path("/tmp/d2c-tests")


def test_without_an_override_the_run_uses_a_throwaway_sqlite_file():
    url = resolve_test_database_url({}, TMP)
    assert url.startswith("sqlite:///") and url.endswith("tests.db")


def test_a_postgres_test_database_is_accepted():
    url = resolve_test_database_url(
        {"TEST_DATABASE_URL": "postgresql+psycopg2://d2c:d2c@127.0.0.1:55432/d2c_test"}, TMP)
    assert url == "postgresql+psycopg2://d2c:d2c@127.0.0.1:55432/d2c_test"


def test_a_plain_postgresql_url_gets_the_psycopg2_driver():
    url = resolve_test_database_url({"TEST_DATABASE_URL": "postgresql://u:p@localhost/x_test"}, TMP)
    assert url.startswith("postgresql+psycopg2://")


@pytest.mark.parametrize("bad", [
    "postgresql://u:p@prod.example.com/d2c",       # not a *_test database
    "postgresql://u:p@localhost/d2c_testing",      # looks similar, is not
    "mysql://u:p@localhost/d2c_test",              # wrong engine
    "sqlite:///./data/local-support.db",           # your dev data
])
def test_anything_that_could_be_real_data_is_refused(bad):
    with pytest.raises(RuntimeError, match="TEST_DATABASE_URL"):
        resolve_test_database_url({"TEST_DATABASE_URL": bad}, TMP)
