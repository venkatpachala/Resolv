"""Offline driver-error fixtures, never native HBA qualification."""
from types import SimpleNamespace

import psycopg2
import pytest
from sqlalchemy.exc import OperationalError as WrappedOperationalError

from tests.knowledge_worker_hba_assertions import assert_explicit_hba_rejection

HOST = '127.0.0.1'
LOGIN = 'resolv_m3f_b1'
DATABASE = 'postgres'


def diagnostic(*, host=HOST, login=LOGIN, database=DATABASE, mode='', prefix=False, address=False):
    lead = (f'connection to server at "{host}"' + (f' ({host})' if address else '') +
            ', port 55433 failed: ') if prefix else ''
    suffix = ', ' + mode if mode else ''
    return (lead + f'FATAL:  pg_hba.conf rejects connection for host "{host}", '
            f'user "{login}", database "{database}"' + suffix + '\n')


class StructuredError(psycopg2.OperationalError):
    """Synthetic structured diagnostics; no connection is attempted."""
    def __init__(self, message, code, diag_code=None):
        super().__init__(message)
        self._code = code
        self._diag_code = diag_code

    @property
    def pgcode(self):
        return self._code

    @property
    def diag(self):
        return SimpleNamespace(sqlstate=self._diag_code)


def check(error):
    assert_explicit_hba_rejection(error, host=HOST, login=LOGIN, database=DATABASE, port=55433)


@pytest.mark.parametrize('code,diag_code', [('28000', None), ('28000', '28000'), (None, '28000')])
def test_structured_hba_rejection(code, diag_code):
    check(StructuredError(diagnostic(), code, diag_code))


@pytest.mark.parametrize('mode', ['', 'SSL encryption', 'no encryption'])
@pytest.mark.parametrize('prefix,address', [(False, False), (True, False), (True, True)])
def test_explicit_hba_rejection_without_sqlstate(mode, prefix, address):
    error = psycopg2.OperationalError(diagnostic(mode=mode, prefix=prefix, address=address))
    assert error.pgcode is None and error.diag.sqlstate is None
    check(error)


def test_both_libpq_encryption_attempts_are_checked():
    check(psycopg2.OperationalError(diagnostic(mode='SSL encryption', prefix=True, address=True) +
                                   diagnostic(mode='no encryption', prefix=True, address=True)))


@pytest.mark.parametrize('message', [
    diagnostic(database='template1'), diagnostic(login='resolv_m3f_a1'), diagnostic(host='127.0.0.2'),
    diagnostic().replace('FATAL:', 'ERROR:'),
    diagnostic(prefix=True).replace('port 55433', 'port 55432'),
    diagnostic(prefix=True).replace('server at "127.0.0.1"', 'server at "localhost"'),
    diagnostic(prefix=True, address=True).replace('(127.0.0.1)', '(127.0.0.2)'),
    'FATAL: password authentication failed for user "resolv_m3f_b1"',
    'connection to server at "127.0.0.1", port 55433 failed: Connection refused',
    'connection to server at "127.0.0.1", port 55433 failed: timeout expired',
    'FATAL: database "postgres" does not exist',
    'FATAL: role "resolv_m3f_b1" does not exist',
    'FATAL: permission denied for database "postgres"',
    'FATAL: no pg_hba.conf entry for host "127.0.0.1", user "resolv_m3f_b1", database "postgres"',
    'FATAL: Peer authentication failed for user "resolv_m3f_b1"',
    'SSL error: certificate verify failed',
    diagnostic() + diagnostic(database='template1', mode='no encryption'),
    diagnostic() + 'FATAL: password authentication failed for user "resolv_m3f_b1"',
    diagnostic() + 'connection timeout expired',
    diagnostic().replace('database "postgres"', 'database "postgres-extra"'),
    diagnostic() + 'DETAIL: unrelated authentication error',
    diagnostic(mode='GSS encryption'),
    diagnostic().replace('pg_hba.conf rejects connection', 'authentication failed'),
    '', '   \n',
], ids=[
    'wrong-db', 'wrong-worker', 'wrong-host', 'not-fatal', 'wrong-port', 'wrong-prefix-host',
    'wrong-prefix-address', 'password', 'refused', 'timeout', 'missing-db', 'missing-role',
    'db-acl', 'missing-hba-entry', 'peer-auth', 'certificate', 'mixed-db', 'mixed-auth',
    'mixed-timeout', 'db-substring', 'extra-detail', 'unknown-encryption', 'wrong-reason',
    'empty', 'whitespace',
])
def test_unrelated_or_ambiguous_startup_errors_fail(message):
    with pytest.raises(AssertionError):
        check(psycopg2.OperationalError(message))


@pytest.mark.parametrize('code,diag_code', [
    ('28P01', None), ('08001', None), ('3D000', None), ('', None),
    ('28000', '28P01'), (None, '08006'),
])
def test_wrong_structured_sqlstate_fails_even_with_expected_text(code, diag_code):
    with pytest.raises(AssertionError, match='SQLSTATE'):
        check(StructuredError(diagnostic(), code, diag_code))


def test_non_driver_error_with_matching_text_fails():
    with pytest.raises(AssertionError, match='psycopg2'):
        check(RuntimeError(diagnostic()))


@pytest.mark.parametrize('target', ['postgres', 'template0', 'template1', 'resolv_be02_m3_upgrade'])
@pytest.mark.parametrize('outcome', ['explicit-hba', 'success', 'unrelated-error'])
def test_native_gate_requires_exact_hba_evidence_and_disposes_engine(monkeypatch, target, outcome):
    from tests.platform import test_knowledge_worker_security_postgres as native

    class Engine:
        disposed = False

        def connect(self):
            if outcome == 'success':
                from contextlib import nullcontext
                return nullcontext()
            error = psycopg2.OperationalError(diagnostic(database=target, prefix=True)
                if outcome == 'explicit-hba' else 'connection refused')
            raise WrappedOperationalError(None, None, error, hide_parameters=True)

        def dispose(self):
            self.disposed = True

    engine = Engine()

    def create(url, **kwargs):
        assert (url.host, url.port, url.username, url.database) == (HOST, 55433, LOGIN, target)
        assert kwargs['connect_args']['connect_timeout'] == 5
        return engine

    monkeypatch.setattr(native, 'create_engine', create)
    if outcome == 'success':
        with pytest.raises(pytest.fail.Exception, match='DID NOT RAISE'):
            native.test_24_hba_rejects_other_databases_independent_of_client_admission(target)
    elif outcome == 'unrelated-error':
        with pytest.raises(AssertionError, match='explicit HBA'):
            native.test_24_hba_rejects_other_databases_independent_of_client_admission(target)
    else:
        native.test_24_hba_rejects_other_databases_independent_of_client_admission(target)
    assert engine.disposed
