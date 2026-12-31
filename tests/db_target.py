"""Pick the database for a test run.

Default is a throwaway SQLite file. Set TEST_DATABASE_URL to run the same suite on
Postgres (scripts/test-postgres.ps1 does this). Only a database whose name ends in
_test is accepted, because the runner wipes it.
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping

from sqlalchemy.engine import make_url


def resolve_test_database_url(env: Mapping[str, str], temp_dir: Path) -> str:
    override = (env.get("TEST_DATABASE_URL") or "").strip()
    if not override:
        return "sqlite:///" + (Path(temp_dir) / "tests.db").as_posix()
    url = make_url(override)
    if url.get_backend_name() != "postgresql" or not (url.database or "").endswith("_test") \
            or url.database.endswith("_testing"):
        raise RuntimeError(
            "TEST_DATABASE_URL must be a PostgreSQL database whose name ends in _test "
            f"(got {url.get_backend_name()}/{url.database}); the test run wipes it."
        )
    if "+" not in url.drivername:
        url = url.set(drivername="postgresql+psycopg2")
    return url.render_as_string(hide_password=False)
