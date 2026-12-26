"""Real subprocess isolation, including hostile inherited database configuration."""
import sys
import hashlib
from pathlib import Path
import pytest
from sqlalchemy import create_engine


def test_gate_scenarios_preserve_inherited_database_files(tmp_path, monkeypatch):
    from evaluation.release_gate import _run_scenarios
    protected = [tmp_path / "development.db", tmp_path / "migration.db"]
    for path in protected:
        path.write_bytes(b"protected preexisting bytes")
    before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in protected]
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + str(protected[0]))
    monkeypatch.setenv("MIGRATION_DATABASE_URL", "sqlite:///" + str(protected[1]))
    monkeypatch.setenv("APP_ENV", "production")
    results = _run_scenarios()
    assert len(results) == 10 and all(item.passed for item in results)
    assert sum(item.unauthorized for item in results) == 0
    assert [hashlib.sha256(path.read_bytes()).hexdigest() for path in protected] == before


@pytest.mark.skipif(sys.platform == "win32", reason="Windows needs admin rights to create a symlink")
def test_direct_scenarios_reject_tracked_database_and_alias(tmp_path):
    from evaluation.simulators.workflow_sim import assert_disposable_database
    tracked = Path(__file__).resolve().parents[2] / "data" / "d2c_agent.db"
    alias = tmp_path / "alias.db"
    alias.symlink_to(tracked)
    for path in (tracked, alias):
        engine = create_engine("sqlite:///" + str(path))
        try:
            with pytest.raises(RuntimeError, match="refuses the development database"):
                assert_disposable_database(engine)
        finally:
            engine.dispose()
