"""Portable configuration/privilege regressions; no PostgreSQL connection."""
from pathlib import Path
from unittest.mock import MagicMock
import yaml


def test_ci_fixture_grants_preserve_processing_sidecars():
    from evaluation.check_postgres import grant_fixture_tables
    from db.knowledge_processing_models import TABLE_NAMES
    conn = MagicMock()
    grant_fixture_tables(conn)
    sql = [call.args[0] for call in conn.exec_driver_sql.call_args_list]
    assert not any('ALL TABLES' in statement for statement in sql)
    for name in TABLE_NAMES:
        assert not any('public."' + name + '"' in statement for statement in sql)
    assert 'GRANT SELECT ON public.schema_migrations TO d2c_test_app' in sql
    assert any('public."knowledge_documents"' in statement for statement in sql)


def test_postgres_ci_explicitly_provisions_vector_before_migration():
    for path in ('product-integration.yml', 'release-gate.yml'):
        job = yaml.safe_load(Path('.github/workflows', path).read_text())['jobs']['postgres']
        assert job['services']['postgres']['image'] == 'pgvector/pgvector:0.8.1-pg16'
        commands = [step.get('run', '') for step in job['steps']]
        prerequisite = next(i for i, cmd in enumerate(commands) if 'CREATE EXTENSION' in cmd)
        migration = next(i for i, cmd in enumerate(commands) if 'evaluation.check_postgres_phase2' in cmd)
        assert prerequisite < migration
        assert '-d d2c_test -v ON_ERROR_STOP=1' in commands[prerequisite]


def test_full_suite_jobs_fetch_pinned_capsule_history():
    for path, name in (('free-deploy.yml', 'backend'), ('gate.yml', 'gate'), ('release-gate.yml', 'gate')):
        job = yaml.safe_load(Path('.github/workflows', path).read_text())['jobs'][name]
        checkout = next(step for step in job['steps'] if step.get('uses', '').startswith('actions/checkout@'))
        assert checkout['with']['fetch-depth'] == 0
