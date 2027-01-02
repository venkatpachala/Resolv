"""Offline-testable C2 reference path. Not wired to workers or application startup.

Only explicit trusted bootstrap constructs this adapter. No ORM session, ambient
tenant authority, administrative callback, retry, pool reuse or cancellation API.
Native authentication/resource enforcement is pending separate qualification.
"""
from dataclasses import dataclass
import json
import math
import os
from threading import BoundedSemaphore
import time
from uuid import uuid4

from sqlalchemy.pool import NullPool

from controlplane.knowledge_processing.worker_security import (
    ReviewedLocalWorkerProfile, TransactionWorkerPrincipal, TrustedWorkerTarget,
    WorkerContractError, WorkerErrorCode, _require, safe_worker_diagnostic,
)
from db.knowledge_worker_security import WORKER_COLUMNS


def _driver_connect(**kwargs):
    import psycopg2  # Lazy; module import/bootstrap never opens a connection.
    return psycopg2.connect(**kwargs)


@dataclass(frozen=True, slots=True)
class MetadataReadResult:
    table: str
    columns: tuple[str, ...]
    rows: tuple[tuple[str | None, ...], ...]
    encoded_bytes: int


class _PhysicalConnection:
    """Keep driver close errors out of SQLAlchemy pool logging/exception chains."""
    def __init__(self, raw):
        self.raw = raw
        self.close_failed = False

    def close(self):
        try:
            self.raw.close()
        except BaseException:
            self.close_failed = True


_IDENTITY = """SELECT current_user,session_user,current_database(),
 current_setting('port')::int,current_setting('transaction_read_only'),
 current_setting('transaction_isolation'),current_setting('row_security'),
 r.oid,r.rolcanlogin,r.rolinherit,r.rolsuper,r.rolbypassrls,r.rolcreatedb,
 r.rolcreaterole,r.rolreplication,r.rolconnlimit
 FROM pg_catalog.pg_roles r WHERE r.rolname=SESSION_USER"""
_SCOPE = """SELECT tenant_id,login_oid,binding_generation
 FROM knowledge_security.worker_scope_v1() LIMIT 2"""


class WorkerSessionFactory:
    """One non-reusable physical connection per read, bounded single admission.

    authority/resolver/profiles and private dependency-injection arguments belong
    to reviewed bootstrap/test code only. There is no request-facing constructor.
    Approved profiles are explicit; structural Protocol checks are not authority.
    """
    def __init__(self, authority, resolver, *, approved_profiles: tuple,
                 _connector=_driver_connect, _clock=time.monotonic_ns):
        target = None
        failed = False
        try:
            target = authority.reviewed_target()
        except Exception:
            failed = True
        if failed:
            raise WorkerContractError(WorkerErrorCode.INVALID_CONFIGURATION)
        _require(type(target) is TrustedWorkerTarget)
        _require(type(approved_profiles) is tuple and 0 < len(approved_profiles) <= 32)
        _require(all(type(p) is ReviewedLocalWorkerProfile for p in approved_profiles))
        _require(len({p.profile_id for p in approved_profiles}) == len(approved_profiles))
        _require(target.profile in approved_profiles, WorkerErrorCode.AUTHORITY_MISMATCH)
        _require(callable(_connector) and callable(_clock))
        self._target = target
        self._resolver = resolver
        self._connector = _connector
        self._clock = _clock
        self._gate = BoundedSemaphore(1)
        self._disposed = False
        self._pool = NullPool(self._open, reset_on_return=None)

    def close(self):
        self._disposed = True
        self._pool.dispose()  # NullPool retains no idle physical connections.

    def _check(self, deadline):
        _require(not self._disposed, WorkerErrorCode.CONNECTION_UNUSABLE)
        _require(self._clock() < deadline, WorkerErrorCode.DEADLINE_EXCEEDED)

    def _open(self):
        # Refuse libpq environment overrides rather than inspecting/printing or
        # changing them. Explicit password/passfile avoids implicit pgpass lookup.
        _require(not any(name.startswith('PG') for name in os.environ))
        p = self._target.profile
        if p.transport == 'namespace-loopback-tcp-scram':
            # Filesystem namespace identity, not a privileged DB callback. Fail
            # before secret resolution; never dial host 55433 by accident.
            failed = False
            try:
                current = os.stat('/proc/self/ns/net')
                named = os.stat('/run/netns/resolv_c2')
                expected = (p.namespace_device, p.namespace_inode)
                failed = ((current.st_dev,current.st_ino) != expected or
                          (named.st_dev,named.st_ino) != expected or
                          (p.host_namespace_device,p.host_namespace_inode) == expected or named.st_uid != 0)
            except OSError:
                failed = True
            _require(not failed, WorkerErrorCode.AUTHORITY_MISMATCH)
        credential = password = None
        failure = None
        connection = None
        try:
            credential = self._resolver.resolve(self._target.credential)
            password = credential.reveal_for_connection()
            _require(type(password) is str and 0 < len(password) <= 1024 and '\0' not in password,
                     WorkerErrorCode.SECRET_UNAVAILABLE)
        except Exception:
            failure = WorkerErrorCode.SECRET_UNAVAILABLE
        if failure is None:
            p, b = self._target.profile, self._target.bounds
            try:
                connection = self._connector(
                    host=p.host, hostaddr=p.host, port=p.port, dbname=p.home_database,
                    user=p.login_name, password=password, passfile='/dev/null',
                    sslmode='disable', gssencmode='disable', require_auth='scram-sha-256',
                    connect_timeout=1, application_name='resolv-c2-metadata',
                    options=('-c default_transaction_read_only=on -c row_security=on '
                             '-c search_path=pg_catalog -c timezone=UTC '
                             f'-c statement_timeout={b.statement_timeout_ms} '
                             f'-c lock_timeout={b.lock_timeout_ms} '
                             f'-c transaction_timeout={b.transaction_timeout_ms}'))
            except Exception:
                failure = WorkerErrorCode.CONNECTION_UNUSABLE
        credential = password = None  # No secret retained on target/pool/result.
        if failure is not None:
            raise WorkerContractError(failure) from None
        return _PhysicalConnection(connection)

    def _execute(self, cursor, sql, params, deadline):
        self._check(deadline)
        cursor.execute(sql, params)
        self._check(deadline)

    def _control(self, raw, cursors, sql, params, deadline):
        self._check(deadline)
        cursor = raw.cursor()
        cursors.append(cursor)
        self._execute(cursor, sql, params, deadline)
        rows = cursor.fetchmany(2)
        self._check(deadline)
        _require(len(rows) == 1, WorkerErrorCode.AUTHORITY_MISMATCH)
        return rows[0]

    def read_metadata(self, table: str) -> MetadataReadResult:
        """Complete bounded table snapshot for this tenant, or an explicit error.

        No pagination/partial-success claim; exceeding the row sentinel or byte
        budget discards the entire result. Table/columns come only from 008's
        immutable manifest. No raw SQL, column list, tenant or filter is accepted.
        """
        _require(type(table) is str and table in WORKER_COLUMNS)
        _require(not self._disposed, WorkerErrorCode.CONNECTION_UNUSABLE)
        target, bounds = self._target, self._target.bounds
        deadline = self._clock() + bounds.transaction_timeout_ms * 1_000_000
        wait = min(bounds.admission_wait_ms / 1000, max(0, (deadline-self._clock())/1e9))
        if not self._gate.acquire(timeout=wait):
            raise WorkerContractError(WorkerErrorCode.ADMISSION_EXHAUSTED)
        handle = physical = raw = None
        cursors = []
        result = None
        failure = None
        cleanup_failed = False
        try:
            self._check(deadline)
            handle = self._pool.connect()
            physical = handle.dbapi_connection
            raw = physical.raw
            self._check(deadline)
            # psycopg2 TRANSACTION_STATUS_IDLE=0. Never repair an inherited tx.
            _require(raw.get_transaction_status() == 0, WorkerErrorCode.TRANSACTION_MISMATCH)
            raw.set_session(isolation_level='READ COMMITTED', readonly=True, autocommit=False)
            self._check(deadline)
            started = self._clock()
            identity = self._control(raw, cursors, _IDENTITY, (), deadline)
            p = target.profile
            expected = (target.login_name, target.login_name, target.home_database,
                        p.server_port, 'on', 'read committed', 'on',
                        target.expected_role_oid, True, True, False, False, False, False, False, 2)
            _require(tuple(identity) == expected, WorkerErrorCode.AUTHORITY_MISMATCH)
            scope = self._control(raw, cursors, _SCOPE, (), deadline)
            _require(len(scope) == 3, WorkerErrorCode.AUTHORITY_MISMATCH)
            principal = TransactionWorkerPrincipal(
                target, str(uuid4()), scope[0], identity[1], identity[0], scope[1], scope[2],
                target.credential.credential_epoch, started, deadline)
            remaining = max(1, math.floor((deadline-self._clock())/1_000_000))
            configured = self._control(raw, cursors,
                "SELECT set_config('app.tenant_id',%s,true),"
                "set_config('statement_timeout',%s,true),set_config('lock_timeout',%s,true),"
                "set_config('transaction_timeout',%s,true)",
                (principal.observed_tenant_id, str(min(remaining,bounds.statement_timeout_ms)),
                 str(min(remaining,bounds.lock_timeout_ms)), str(remaining)), deadline)
            _require(len(configured) == 4 and configured[0] == principal.observed_tenant_id,
                     WorkerErrorCode.TRANSACTION_MISMATCH)
            columns = WORKER_COLUMNS[table]
            quoted = [f'"{name}"::text' for name in columns]
            total = '+'.join(f'COALESCE(octet_length({name}),0)' for name in quoted)
            payload = 'json_build_array(' + ','.join(quoted) + ')::text'
            # First bound source bytes before JSON construction, then exact wire
            # bytes before transfer; NULL is an oversize sentinel, never omission.
            sql = (f'SELECT CASE WHEN ({total})>%s THEN NULL ELSE '
                   f'CASE WHEN octet_length({payload})>%s THEN NULL ELSE {payload} END END '
                   f'FROM public."{table}" WHERE tenant_id=%s '
                   f'ORDER BY "{columns[0]}" LIMIT %s')
            self._check(deadline)
            cursor = raw.cursor(name='resolv_c2_' + uuid4().hex)
            cursors.append(cursor)
            cursor.itersize = 1
            self._execute(cursor, sql, (bounds.max_row_bytes, bounds.max_row_bytes,
                                      principal.observed_tenant_id, bounds.scan_row_limit), deadline)
            rows = []
            header = {'table': table, 'columns': list(columns), 'rows': []}
            used = len(json.dumps(header, ensure_ascii=False, separators=(',', ':')).encode())
            _require(used <= bounds.max_result_bytes, WorkerErrorCode.OVERSIZED_RESULT)
            while True:
                self._check(deadline)
                item = cursor.fetchone()
                self._check(deadline)
                if item is None:
                    break
                _require(len(rows) < bounds.max_records, WorkerErrorCode.INCOMPLETE_RESULT)
                _require(type(item) is tuple and len(item) == 1)
                wire = item[0]
                _require(type(wire) is str and len(wire) <= bounds.max_row_bytes,
                         WorkerErrorCode.OVERSIZED_RESULT)
                size = len(wire.encode('utf-8'))
                _require(size <= bounds.max_row_bytes, WorkerErrorCode.OVERSIZED_RESULT)
                used += size + bool(rows)
                _require(used <= bounds.max_result_bytes, WorkerErrorCode.OVERSIZED_RESULT)
                data = json.loads(wire)
                _require(type(data) is list and len(data) == len(columns))
                _require(all(type(v) is str or v is None for v in data))
                _require(data[columns.index('tenant_id')] == principal.observed_tenant_id,
                         WorkerErrorCode.AUTHORITY_MISMATCH)
                rows.append(tuple(data))
            result = MetadataReadResult(table, tuple(columns), tuple(rows), used)
        except Exception as error:
            failure = safe_worker_diagnostic(error).code
        finally:
            for cursor in reversed(cursors):
                try:
                    cursor.close()
                except BaseException:
                    cleanup_failed = True
            if raw is not None:
                try:
                    raw.rollback()
                except BaseException:
                    cleanup_failed = True
            if handle is not None:
                try:
                    handle.close()  # NullPool physically closes, never returns to reuse.
                except BaseException:
                    cleanup_failed = True
            if physical is not None and physical.close_failed:
                cleanup_failed = True
            if cleanup_failed:
                # No subsequent open while an earlier backend's cleanup is
                # uncertain. Operator reconciliation, not a hidden retry/reset.
                self._disposed = True
            self._gate.release()
        if cleanup_failed:
            raise WorkerContractError(WorkerErrorCode.CONNECTION_UNUSABLE)
        if failure is not None:
            raise WorkerContractError(failure)
        self._check(deadline)  # No late or partially cleaned result is released.
        return result
