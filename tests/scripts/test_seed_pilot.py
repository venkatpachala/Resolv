"""scripts/seed_pilot.py builds a ready-to-test brand: owner login plus the three real policy PDFs."""
import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

# seed_pilot is SQLite-only by design (see test_seed_refuses_a_non_sqlite_database), so the
# tests that actually seed are skipped when the whole suite runs on PostgreSQL.
sqlite_only = pytest.mark.skipif(
    bool(os.environ.get("TEST_DATABASE_URL")),
    reason="seed_pilot refuses anything but a local SQLite file",
)


def _load():
    spec = importlib.util.spec_from_file_location("seed_pilot", ROOT / "scripts" / "seed_pilot.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@sqlite_only
def test_seed_creates_a_brand_the_owner_can_log_into_with_all_three_policies():
    seed = _load()
    result = seed.seed(email="seed-one@example.com", password="dev-pass-123")

    from identity.accounts import tenant_for_credentials
    assert tenant_for_credentials("seed-one@example.com", "dev-pass-123") == result["tenant_id"]
    assert sorted(result["documents"]) == [
        "allbirds-returns-policy.pdf",
        "boat-return-policy.pdf",
        "mamaearth-refund-policy.pdf",
    ]
    assert result["created"] is True


@sqlite_only
def test_seed_twice_changes_nothing():
    seed = _load()
    first = seed.seed(email="seed-two@example.com", password="dev-pass-123")
    second = seed.seed(email="seed-two@example.com", password="dev-pass-123")

    from controlplane.knowledge import list_documents
    assert second["tenant_id"] == first["tenant_id"]
    assert second["created"] is False
    assert len(list_documents(first["tenant_id"])) == 3


@sqlite_only
def test_seeded_policies_are_searchable_for_that_brand_only():
    seed = _load()
    mine = seed.seed(email="seed-three@example.com", password="dev-pass-123")["tenant_id"]
    other = seed.seed(email="seed-four@example.com", password="dev-pass-123")["tenant_id"]

    from rag.managed import TenantRetriever
    docs = TenantRetriever().retrieve("how long do I have to return shoes", k=8, final_k=4,
                                      use_hybrid=True, metadata_filter={"tenant_id": mine})
    assert docs, "seeded policies should answer a returns question"
    assert {d.metadata.get("tenant_id") for d in docs} == {mine}
    assert mine != other


def test_seed_refuses_a_database_that_is_not_local_sqlite():
    seed = _load()
    with pytest.raises(RuntimeError, match="local SQLite"):
        seed.seed(email="seed-five@example.com", password="dev-pass-123",
                  database_url="postgresql://user:pw@prod.example.com/db")


def test_seed_refuses_a_non_sqlite_database():
    seed = _load()
    with pytest.raises(RuntimeError, match="SQLite"):
        seed.seed(email="never-created@example.com", database_url="postgresql+psycopg2://u:p@127.0.0.1:5432/prod")
