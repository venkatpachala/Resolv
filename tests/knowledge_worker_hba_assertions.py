"""Strict startup-error evidence for the pilot's native HBA test only."""
import re

from psycopg2 import OperationalError


def assert_explicit_hba_rejection(error, *, host, login, database, port):
    if not isinstance(error, OperationalError):
        raise AssertionError('Expected a psycopg2 connection OperationalError')
    # libpq startup failure may supply only PQerrorMessage, without a PGresult.
    # Neither missing SQLSTATE nor a generic authentication failure proves HBA.
    codes = (error.pgcode, getattr(error.diag, 'sqlstate', None))
    if any(code is not None and code != '28000' for code in codes):
        raise AssertionError('Unexpected structured SQLSTATE for HBA rejection')
    host_re = re.escape(host)
    prefix = (rf'connection to server at "{host_re}"(?: \({host_re}\))?, '
              rf'port {re.escape(str(port))} failed:[ \t]*')
    reason = (rf'FATAL:[ \t]+pg_hba\.conf rejects connection for host "{host_re}", '
              rf'user "{re.escape(login)}", database "{re.escape(database)}"'
              r'(?:, (?:SSL encryption|no encryption))?')
    expected = re.compile(rf'(?:{prefix})?{reason}')
    lines = [line.strip() for line in str(error).splitlines() if line.strip()]
    if not lines or any(expected.fullmatch(line) is None for line in lines):
        raise AssertionError('Expected only explicit HBA rejection diagnostics for the exact target')
