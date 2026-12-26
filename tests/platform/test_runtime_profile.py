"""Profiling must preserve behavior and exclude sensitive SQL values."""
import json
from sqlalchemy import create_engine, text
from observability.runtime_profile import fingerprint, instrument, measure, span


def test_fingerprints_remove_literals_and_comments():
    sql="SELECT 'private-session-capability', 12345, $$credential$$ /* private-comment */ -- private-line\n"
    normalized=fingerprint(sql)
    for secret in ['private-session-capability','12345','credential','private-comment','private-line']:
        assert secret not in normalized


def test_profile_does_not_retain_bind_parameters_or_install_on_import():
    engine=create_engine('sqlite:///:memory:')
    with instrument(engine):
        with measure()as stats:
            with span('service'):
                with engine.begin()as c:
                    assert c.execute(text('SELECT :value'),{'value':'private-api-key'}).scalar_one()=='private-api-key'
        assert stats['statements']==1
        assert stats['transactions']==1
        assert stats['commits']==1
        assert stats['checkouts']==stats['checkins']==1
        assert stats['stages']['service']['inclusive_seconds']>=stats['stages']['service']['exclusive_seconds']
        assert 'private-api-key'not in json.dumps(stats)
        assert stats['stages']['db.execute']['calls']==1
    # Listeners have been removed: later ordinary database work is unaffected.
    with engine.connect()as c:assert c.execute(text('SELECT 2')).scalar_one()==2
    engine.dispose()


def test_profile_isolates_nested_measurements_and_records_failed_sql():
    engine=create_engine('sqlite:///:memory:')
    with instrument(engine):
        with measure()as outer:
            with engine.connect()as c:
                c.execute(text('SELECT 1'))
                with measure()as inner:c.execute(text('SELECT 2'))
                try:c.execute(text('SELECT * FROM missing_synthetic_table'))
                except Exception:pass
        assert outer['statements']==2 and inner['statements']==1
        assert sum(q['failures']for q in outer['queries'].values())==1
        assert all(v['exclusive_seconds']>=0 for v in outer['stages'].values())
    engine.dispose()
