"""Verify timeout initialization on an established pooler session."""
from unittest.mock import MagicMock


def test_postgres_timeout_is_committed_on_connection(monkeypatch):
    import sqlalchemy
    from db.session import build_database_engine
    engine = MagicMock()
    listener = {}
    monkeypatch.setattr('db.session.create_engine', lambda *args, **kwargs: engine)
    monkeypatch.setattr(sqlalchemy.event, 'listens_for',
                        lambda target, name: lambda fn: listener.setdefault(name, fn))
    monkeypatch.setenv('DB_STATEMENT_TIMEOUT_MS', '21000')
    build_database_engine('postgresql+psycopg2://example:example@127.0.0.1/example')
    connection = MagicMock()
    listener['connect'](connection, None)
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.execute.assert_called_once_with(
        "SELECT set_config('statement_timeout', %s, false)", ('21000',))
    connection.commit.assert_called_once()
