"""M3-C C1 pure contracts for reviewed operator authority, never runtime admission.

Constructing these objects checks shape/consistency; it cannot authenticate their
origin or prove a PostgreSQL session. Only trusted operator/bootstrap code may
supply them. No processing DTO, web principal or ambient environment is consumed.
There are no connections, pools, secret implementations, clocks or IO here.
"""
from dataclasses import dataclass
from enum import Enum
import re
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from uuid import UUID


class WorkerErrorCode(str, Enum):
    INVALID_CONFIGURATION = "invalid_configuration"
    AUTHORITY_MISMATCH = "authority_mismatch"
    TRANSACTION_MISMATCH = "transaction_mismatch"
    DEADLINE_EXCEEDED = "deadline_exceeded"
    ADMISSION_EXHAUSTED = "admission_exhausted"
    SECRET_UNAVAILABLE = "secret_unavailable"
    INCOMPLETE_RESULT = "incomplete_result"
    OVERSIZED_RESULT = "oversized_result"
    CANCELLED = "cancelled"
    CONNECTION_UNUSABLE = "connection_unusable"
    OPERATION_FAILED = "operation_failed"


_MESSAGES = MappingProxyType({
    WorkerErrorCode.INVALID_CONFIGURATION: "Worker configuration is invalid.",
    WorkerErrorCode.AUTHORITY_MISMATCH: "Worker authority does not match.",
    WorkerErrorCode.TRANSACTION_MISMATCH: "Worker transaction does not match.",
    WorkerErrorCode.DEADLINE_EXCEEDED: "Worker deadline was exceeded.",
    WorkerErrorCode.ADMISSION_EXHAUSTED: "Worker admission is unavailable.",
    WorkerErrorCode.SECRET_UNAVAILABLE: "Worker credential is unavailable.",
    WorkerErrorCode.INCOMPLETE_RESULT: "Worker result is incomplete.",
    WorkerErrorCode.OVERSIZED_RESULT: "Worker result exceeds its bound.",
    WorkerErrorCode.CANCELLED: "Worker operation was cancelled.",
    WorkerErrorCode.CONNECTION_UNUSABLE: "Worker connection cannot be reused.",
    WorkerErrorCode.OPERATION_FAILED: "Worker operation failed.",
})


class WorkerContractError(ValueError):
    """Only a reviewed enum, never driver details, URLs, inputs or secret text."""

    def __init__(self, code: WorkerErrorCode):
        if type(code) is not WorkerErrorCode:
            raise TypeError("A worker error code is required.")
        self.code = code
        super().__init__(_MESSAGES[code])


def _require(condition: bool, code=WorkerErrorCode.INVALID_CONFIGURATION) -> None:
    if not condition:
        raise WorkerContractError(code)


def _integer(value: object, low: int, high: int) -> None:
    _require(type(value) is int and low <= value <= high)


def _identifier(value: object, pattern: str) -> None:
    _require(type(value) is str and re.fullmatch(pattern, value, re.ASCII) is not None)


def _uuid(value: object) -> None:
    _require(type(value) is str and len(value) == 36)
    try:
        parsed = UUID(value)
    except ValueError:
        raise WorkerContractError(WorkerErrorCode.INVALID_CONFIGURATION) from None
    _require(str(parsed) == value and parsed.int != 0)


@dataclass(frozen=True, slots=True)
class SafeWorkerDiagnostic:
    code: WorkerErrorCode

    def __post_init__(self):
        _require(type(self.code) is WorkerErrorCode)

    @property
    def message(self) -> str:
        return _MESSAGES[self.code]


def safe_worker_diagnostic(error: BaseException) -> SafeWorkerDiagnostic:
    """Drop all raw exception data, including str/repr/args/cause/traceback.

    This is an allowlisted diagnostic projection, not a regex secret detector.
    Future adapters must log/return this projection and never raw exceptions or
    exc_info. It does not sanitize logging performed elsewhere by a caller.
    """
    candidate = getattr(error, "code", None) if type(error) is WorkerContractError else None
    code = candidate if type(candidate) is WorkerErrorCode else WorkerErrorCode.OPERATION_FAILED
    return SafeWorkerDiagnostic(code)


@dataclass(frozen=True, slots=True)
class CredentialReference:
    """Opaque operator-local identifier, not a secret, env name, URL or path."""
    reference_id: str
    credential_epoch: str

    def __post_init__(self):
        _uuid(self.reference_id)
        _uuid(self.credential_epoch)


@runtime_checkable
class WorkerCredential(Protocol):
    """Opaque non-DTO capability; actual secret lifetime is a C2 review boundary."""

    def reveal_for_connection(self) -> str: ...


@runtime_checkable
class WorkerSecretResolver(Protocol):
    def resolve(self, reference: CredentialReference, /) -> WorkerCredential:
        """Resolve only reviewed authority; no implementation or invocation in C1."""
        ...


@dataclass(frozen=True, slots=True)
class WorkerResourceBounds:
    """Explicit provisional pilot caps; no operational production defaults."""
    max_records: int
    max_result_bytes: int
    max_row_bytes: int
    admission_wait_ms: int
    transaction_timeout_ms: int
    statement_timeout_ms: int
    lock_timeout_ms: int

    def __post_init__(self):
        _integer(self.max_records, 1, 100)
        _integer(self.max_result_bytes, 1, 65536)
        _integer(self.max_row_bytes, 1, self.max_result_bytes)
        _integer(self.admission_wait_ms, 1, 1000)
        _integer(self.transaction_timeout_ms, 1, 5000)
        _integer(self.statement_timeout_ms, 1, min(2000, self.transaction_timeout_ms))
        _integer(self.lock_timeout_ms, 1, min(250, self.statement_timeout_ms))

    @property
    def scan_row_limit(self) -> int:
        """C2 must stream with this sentinel ceiling; never unbounded fetchall."""
        return self.max_records + 1


@dataclass(frozen=True, slots=True)
class ReviewedLocalWorkerProfile:
    """Operator-reviewed exact association; never loaded from job/web input.

    C2 has no default profile. The separate cluster's pin/OID/epoch must be
    supplied after independently reviewed provisioning, not discovered by workers.
    The internal port/names preserve immutable 008 semantics in an isolated
    network/container; host port 55434 cannot select the preserved 55433 service.
    """
    profile_id: str
    authority_record_id: str
    system_identifier: str
    home_database: str
    tenant_id: str
    login_name: str
    expected_role_oid: int
    binding_generation: int
    credential: CredentialReference
    transport: str = "loopback-tcp-scram"
    host: str = "127.0.0.1"
    port: int = 55434
    server_port: int = 55433
    namespace_name: str | None = None
    namespace_device: int | None = None
    namespace_inode: int | None = None
    host_namespace_device: int | None = None
    host_namespace_inode: int | None = None

    def __post_init__(self):
        _uuid(self.profile_id)
        _uuid(self.authority_record_id)
        _identifier(self.system_identifier, r"[1-9][0-9]{0,19}")
        _require(int(self.system_identifier) < 2**64 and
                 self.system_identifier != "7725449361572733740")
        _identifier(self.tenant_id, r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
        _identifier(self.login_name, r"resolv_m3[fu]_([ab][1-9][0-9]{0,2}|unbound)")
        _integer(self.expected_role_oid, 1, 2**32 - 1)
        _integer(self.binding_generation, 1, 2**63 - 1)
        _require(type(self.credential) is CredentialReference)
        prefixes = {"resolv_be02_m3_fresh": "resolv_m3f_",
                    "resolv_be02_m3_upgrade": "resolv_m3u_"}
        _require(type(self.home_database) is str and self.home_database in prefixes)
        _require(self.login_name.startswith(prefixes[self.home_database]))
        _require(type(self.transport) is str and self.transport in
                 ("loopback-tcp-scram", "namespace-loopback-tcp-scram"))
        _require(type(self.host) is str and self.host == "127.0.0.1")
        _integer(self.server_port, 55433, 55433)
        if self.transport == "namespace-loopback-tcp-scram":
            _integer(self.port, 55433, 55433)
            _require(type(self.namespace_name) is str and self.namespace_name == "resolv_c2")
            _integer(self.namespace_device, 1, 2**64-1)
            _integer(self.namespace_inode, 1, 2**64-1)
            _integer(self.host_namespace_device, 1, 2**64-1)
            _integer(self.host_namespace_inode, 1, 2**64-1)
            _require((self.namespace_device,self.namespace_inode) !=
                     (self.host_namespace_device,self.host_namespace_inode))
        else:
            _integer(self.port, 55434, 55434)
            _require(self.namespace_name is None and self.namespace_device is None and
                     self.namespace_inode is None and self.host_namespace_device is None and
                     self.host_namespace_inode is None)


@dataclass(frozen=True, slots=True)
class TrustedWorkerTarget:
    """Internal reviewed configuration, not a serializable processing request.

    Authority identifiers are assertions by trusted bootstrap, not authenticity
    proofs. C2 must independently authenticate and check scope for every read.
    This closed profile admits only the reviewed local pilot endpoints; new
    native resources/profiles require separate review, never arbitrary URLs.
    """
    authority_record_id: str
    tenant_id: str
    login_name: str
    home_database: str
    expected_role_oid: int
    binding_generation: int
    credential: CredentialReference
    bounds: WorkerResourceBounds
    profile: ReviewedLocalWorkerProfile
    contract_version: int = 2
    pool_mode: str = "null"
    max_connections: int = 1
    max_overflow: int = 0
    automatic_retries: int = 0
    isolation_level: str = "READ COMMITTED"
    read_only: bool = True

    def __post_init__(self):
        _uuid(self.authority_record_id)
        _identifier(self.tenant_id, r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
        _identifier(self.login_name, r"[a-z][a-z0-9_]{0,62}")
        _integer(self.expected_role_oid, 1, 2**32 - 1)
        _integer(self.binding_generation, 1, 2**63 - 1)
        _require(type(self.credential) is CredentialReference)
        _require(type(self.bounds) is WorkerResourceBounds)
        _integer(self.contract_version, 2, 2)
        _require(type(self.profile) is ReviewedLocalWorkerProfile)
        for name, expected in (("pool_mode", "null"), ("isolation_level", "READ COMMITTED")):
            value = getattr(self, name)
            _require(type(value) is str and value == expected)
        for value, expected in ((self.max_connections, 1), (self.max_overflow, 0),
                                (self.automatic_retries, 0)):
            _integer(value, expected, expected)
        _require(type(self.read_only) is bool and self.read_only)
        for name in ("authority_record_id", "tenant_id", "login_name", "home_database",
                     "expected_role_oid", "binding_generation", "credential"):
            _require(getattr(self, name) == getattr(self.profile, name),
                     WorkerErrorCode.AUTHORITY_MISMATCH)


@runtime_checkable
class ReviewedWorkerAuthority(Protocol):
    def reviewed_target(self) -> TrustedWorkerTarget:
        """Trusted bootstrap only; never implement from a web/job DTO or GUC."""
        ...


@dataclass(frozen=True, slots=True)
class TransactionWorkerPrincipal:
    """Transaction-scoped observations, not a reusable authentication token.

    C1 validates association only. C2 must source observations from PostgreSQL,
    prevent escape/reuse and enforce deadlines; no clock/session exists here.
    """
    target: TrustedWorkerTarget
    transaction_id: str
    observed_tenant_id: str
    observed_login_name: str
    observed_current_user: str
    observed_role_oid: int
    observed_generation: int
    credential_epoch: str
    started_monotonic_ns: int
    deadline_monotonic_ns: int
    isolation_level: str = "READ COMMITTED"
    read_only: bool = True

    def __post_init__(self):
        _require(type(self.target) is TrustedWorkerTarget)
        _uuid(self.transaction_id)
        _uuid(self.credential_epoch)
        _identifier(self.observed_tenant_id, r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
        _identifier(self.observed_login_name, r"[a-z][a-z0-9_]{0,62}")
        _identifier(self.observed_current_user, r"[a-z][a-z0-9_]{0,62}")
        _integer(self.observed_role_oid, 1, 2**32 - 1)
        _integer(self.observed_generation, 1, 2**63 - 1)
        _require((self.observed_tenant_id, self.observed_login_name, self.observed_current_user, self.observed_role_oid,
                  self.observed_generation, self.credential_epoch) ==
                 (self.target.tenant_id, self.target.login_name, self.target.login_name, self.target.expected_role_oid,
                  self.target.binding_generation, self.target.credential.credential_epoch),
                 WorkerErrorCode.AUTHORITY_MISMATCH)
        _integer(self.started_monotonic_ns, 0, 2**63 - 1)
        _integer(self.deadline_monotonic_ns, 1, 2**63 - 1)
        _require(0 < self.deadline_monotonic_ns - self.started_monotonic_ns <=
                 self.target.bounds.transaction_timeout_ms * 1_000_000)
        _require(type(self.isolation_level) is str and self.isolation_level == "READ COMMITTED" and
                 type(self.read_only) is bool and self.read_only,
                 WorkerErrorCode.TRANSACTION_MISMATCH)
