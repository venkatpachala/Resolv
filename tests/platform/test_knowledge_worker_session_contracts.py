"""C1 pure association/configuration tests; no native-session qualification."""
from dataclasses import FrozenInstanceError, asdict, replace
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from controlplane.knowledge_processing.worker_security import (
    CredentialReference, ReviewedLocalWorkerProfile, ReviewedWorkerAuthority, SafeWorkerDiagnostic,
    TransactionWorkerPrincipal, TrustedWorkerTarget, WorkerContractError,
    WorkerCredential, WorkerErrorCode, WorkerResourceBounds, WorkerSecretResolver,
    safe_worker_diagnostic,
)


REF = "00000000-0000-4000-8000-000000000001"
EPOCH = "00000000-0000-4000-8000-000000000002"
AUTHORITY = "00000000-0000-4000-8000-000000000003"
TX = "00000000-0000-4000-8000-000000000004"


def bounds(**changes):
    return replace(WorkerResourceBounds(100, 65536, 4096, 1000, 5000, 2000, 250), **changes)


def profile(**changes):
    return replace(ReviewedLocalWorkerProfile(TX, AUTHORITY, "7000000000000000001",
        "resolv_be02_m3_fresh", "m3-tenant-b", "resolv_m3f_b1", 12345, 1,
        CredentialReference(REF, EPOCH)), **changes)


def target(**changes):
    return replace(TrustedWorkerTarget(AUTHORITY, "m3-tenant-b", "resolv_m3f_b1",
                   "resolv_be02_m3_fresh", 12345, 1, CredentialReference(REF, EPOCH), bounds(), profile()),
                   **changes)


def principal(**changes):
    return replace(TransactionWorkerPrincipal(target(), TX, "m3-tenant-b", "resolv_m3f_b1",
                   "resolv_m3f_b1", 12345, 1, EPOCH, 1_000_000, 5_001_000_000), **changes)


def test_valid_contracts_are_deeply_frozen_and_copy_revalidates():
    for value in (bounds(), target(), target().credential, principal(),
                  SafeWorkerDiagnostic(WorkerErrorCode.CANCELLED)):
        key = next(iter(type(value).__dataclass_fields__))
        with pytest.raises(FrozenInstanceError):
            setattr(value, key, None)
        assert replace(value) == value
        assert not hasattr(value, "__dict__")
    assert bounds().scan_row_limit == 101
    with pytest.raises(WorkerContractError):
        replace(target().credential, reference_id="not-reviewed")


@pytest.mark.parametrize("name,bad", [
    ("max_records", 0), ("max_records", 101), ("max_records", True),
    ("max_result_bytes", 65537), ("max_row_bytes", 65537),
    ("max_result_bytes", "1024"), ("max_row_bytes", 0),
    ("admission_wait_ms", 0), ("admission_wait_ms", 1001),
    ("transaction_timeout_ms", 5001), ("statement_timeout_ms", 2001),
    ("statement_timeout_ms", float("nan")), ("lock_timeout_ms", 251),
    ("lock_timeout_ms", 1.0), ("transaction_timeout_ms", float("inf")),
])
def test_strict_resource_caps(name, bad):
    with pytest.raises(WorkerContractError):
        bounds(**{name: bad})


@pytest.mark.parametrize("changes", [
    {"max_result_bytes": 32, "max_row_bytes": 33},
    {"transaction_timeout_ms": 1000}, {"statement_timeout_ms": 100},
])
def test_aggregate_configuration_consistency(changes):
    with pytest.raises(WorkerContractError):
        bounds(**changes)


@pytest.mark.parametrize("name,bad", [
    ("tenant_id", ""), ("tenant_id", "tenant\n"), ("tenant_id", "é"),
    ("tenant_id", "a" * 65), ("tenant_id", "../tenant"),
    ("login_name", "venkat"), ("login_name", "resolv_m3u_b1"),
    ("login_name", "resolv_m3f_"), ("login_name", "resolv_m3f_b1\n"),
    ("home_database", "postgres"), ("home_database", "resolv_be02_lab"),
    ("expected_role_oid", 0), ("expected_role_oid", 2**32),
    ("expected_role_oid", True), ("binding_generation", 0),
    ("binding_generation", 2**63), ("binding_generation", "1"),
    ("authority_record_id", ""), ("authority_record_id", "0" * 32),
    ("authority_record_id", "00000000-0000-0000-0000-000000000000"),
    ("credential", {"reference_id": REF, "credential_epoch": EPOCH}),
    ("bounds", asdict(bounds())), ("contract_version", True),
    ("contract_version", 1), ("profile", "production"),
    ("pool_mode", "queue"), ("max_connections", 2), ("max_overflow", 1),
    ("automatic_retries", 1), ("automatic_retries", False),
    ("isolation_level", "REPEATABLE READ"), ("read_only", False), ("read_only", 1),
])
def test_authority_and_admission_profile_reject_unreviewed_values(name, bad):
    with pytest.raises(WorkerContractError):
        target(**{name: bad})


def test_upgrade_profile_has_its_own_home_identity():
    t = target(login_name="resolv_m3u_b1", home_database="resolv_be02_m3_upgrade",
               profile=profile(login_name="resolv_m3u_b1", home_database="resolv_be02_m3_upgrade"))
    assert t.home_database.endswith("upgrade")


@pytest.mark.parametrize("field", ["password", "api_key", "database_url", "endpoint",
                                      "tenant_override", "options", "secret"])
def test_unknown_or_secret_fields_are_not_contract_members(field):
    # No flexible **options/mapping expansion exists. Values never enter a DTO.
    with pytest.raises(TypeError):
        TrustedWorkerTarget(**{**asdict(target()), field: "sensitive-sentinel"})
    with pytest.raises(TypeError):
        CredentialReference(REF, EPOCH, **{field: "sensitive-sentinel"})


@pytest.mark.parametrize("value", ["/tmp/credential", "env:WORKER_PASSWORD", "https://secret.test",
    "postgresql://name:masked@host/db", "not-a-secret-store", True,
    "00000000-0000-0000-0000-000000000000", REF.upper().replace("0001", "ABCD")])
def test_reference_cannot_be_a_path_endpoint_environment_selector_or_secret(value):
    with pytest.raises(WorkerContractError):
        CredentialReference(value, EPOCH)


@pytest.mark.parametrize("field,value", [
    ("observed_tenant_id", "m3-tenant-a"), ("observed_login_name", "resolv_m3f_a1"),
    ("observed_current_user", "venkat"), ("observed_role_oid", 12346),
    ("observed_generation", 2), ("credential_epoch", AUTHORITY),
])
def test_principal_requires_exact_scope_and_credential_epoch(field, value):
    with pytest.raises(WorkerContractError) as exc:
        principal(**{field: value})
    assert exc.value.code is WorkerErrorCode.AUTHORITY_MISMATCH


@pytest.mark.parametrize("changes", [
    {"transaction_id": ""}, {"started_monotonic_ns": True},
    {"started_monotonic_ns": -1}, {"deadline_monotonic_ns": 0},
    {"deadline_monotonic_ns": 1_000_000}, {"deadline_monotonic_ns": 5_001_000_001},
    {"deadline_monotonic_ns": 2**63}, {"observed_role_oid": True},
    {"read_only": False}, {"read_only": 1}, {"isolation_level": "SERIALIZABLE"},
])
def test_transaction_association_and_lifetime_bounds(changes):
    with pytest.raises(WorkerContractError):
        principal(**changes)


def test_transaction_identity_is_explicit_not_a_cached_bearer():
    assert principal().transaction_id != principal(transaction_id=REF).transaction_id
    with pytest.raises(WorkerContractError):
        principal(target=target(binding_generation=2, profile=profile(binding_generation=2)))


def test_ambient_authority_and_secrets_do_not_change_contracts(monkeypatch):
    expected = target()
    for key in ("DATABASE_URL", "PGUSER", "PGPASSWORD", "PGHOST", "PGPORT",
                "TENANT_ID", "APP_TENANT_ID", "OPS_SESSION_SECRET"):
        monkeypatch.setenv(key, "sensitive-sentinel")
    assert target() == expected
    assert principal().target == expected


def test_invalid_secret_shaped_inputs_have_fixed_errors():
    with pytest.raises(WorkerContractError) as exc:
        target(tenant_id="sensitive-sentinel\n")
    assert "sensitive-sentinel" not in str(exc.value) + repr(exc.value)
    assert safe_worker_diagnostic(exc.value).code is WorkerErrorCode.INVALID_CONFIGURATION


@pytest.mark.parametrize("code", list(WorkerErrorCode))
def test_safe_diagnostics_use_only_reviewed_codes_and_messages(code):
    error = WorkerContractError(code)
    value = safe_worker_diagnostic(error)
    assert value.code is code and value.message == str(error)
    assert error.args == (value.message,)
    assert set(asdict(value)) == {"code"}


def test_exception_projection_never_renders_raw_values_or_chains():
    class PoisonError(Exception):
        def __str__(self):
            raise AssertionError("must not render a raw exception")

        def __repr__(self):
            raise AssertionError("must not render a raw exception")

    for error in (PoisonError("sensitive-sentinel"), ValueError("sensitive-sentinel")):
        error.__cause__ = RuntimeError("sensitive-sentinel")
        diagnostic = safe_worker_diagnostic(error)
        assert diagnostic.code is WorkerErrorCode.OPERATION_FAILED
        assert "sensitive-sentinel" not in repr(diagnostic) + diagnostic.message
    with pytest.raises(TypeError):
        WorkerContractError("sensitive-sentinel")
    with pytest.raises(WorkerContractError):
        SafeWorkerDiagnostic("sensitive-sentinel")
    damaged = WorkerContractError(WorkerErrorCode.CANCELLED)
    del damaged.code
    assert safe_worker_diagnostic(damaged).code is WorkerErrorCode.OPERATION_FAILED


def test_protocols_are_interfaces_only_and_secrets_are_never_stored_in_dtos():
    calls = []

    class Capability:
        def reveal_for_connection(self):
            calls.append("reveal")
            return "sensitive-sentinel"

    class Resolver:
        def resolve(self, reference):
            calls.append("resolve")
            return Capability()

    class Authority:
        def reviewed_target(self):
            return target()

    assert isinstance(Capability(), WorkerCredential)
    assert isinstance(Resolver(), WorkerSecretResolver)
    assert isinstance(Authority(), ReviewedWorkerAuthority)
    assert calls == []  # Structural conformance does not resolve/reveal anything.
    assert "sensitive-sentinel" not in json.dumps(asdict(target()))
    with pytest.raises(WorkerContractError):
        target(credential=Capability())


def test_import_and_contract_execution_are_clean_process_and_service_independent():
    root = Path(__file__).resolve().parents[2]
    script = r'''
import importlib.abc, sys
class DenyServices(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        denied=('db','sqlalchemy','psycopg2','dotenv','httpx','requests','openai',
                'torch','langchain','gateway','identity','socket','urllib.request')
        if any(fullname==x or fullname.startswith(x+'.') for x in denied):
            raise AssertionError('forbidden service dependency')
sys.meta_path.insert(0, DenyServices())
def audit(event,args):
    if event.startswith('socket.') or event in ('subprocess.Popen','os.system','os.putenv','os.unsetenv'):
        raise AssertionError('forbidden external effect')
    if event=='open':
        mode,flags=args[1],args[2]
        if (isinstance(mode,str) and any(c in mode for c in 'wax+')) or (isinstance(flags,int) and flags & (1|2|64|512|1024)):
            raise AssertionError('forbidden file write')
sys.addaudithook(audit)
from controlplane.knowledge_processing.worker_security import *
ref=CredentialReference('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002')
b=WorkerResourceBounds(1,128,64,100,5000,2000,250)
p=ReviewedLocalWorkerProfile('00000000-0000-4000-8000-000000000004','00000000-0000-4000-8000-000000000003','7000000000000000001','resolv_be02_m3_fresh','tenant','resolv_m3f_b1',123,1,ref)
t=TrustedWorkerTarget('00000000-0000-4000-8000-000000000003','tenant','resolv_m3f_b1','resolv_be02_m3_fresh',123,1,ref,b,p)
assert t.bounds.scan_row_limit==2
assert safe_worker_diagnostic(RuntimeError('sensitive-sentinel')).code is WorkerErrorCode.OPERATION_FAILED
assert not any(x=='db' or x.startswith('db.') for x in sys.modules)
print('pure worker contracts passed')
'''
    result = subprocess.run([sys.executable, "-c", script], cwd=root,
        env={"PATH": os.defpath, "PYTHONPATH": str(root), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "pure worker contracts passed"


@pytest.mark.parametrize("field,value", [
    ("transport", "unix"), ("host", "/var/run/postgresql"), ("host", "localhost"),
    ("host", "169.254.169.254"), ("port", 55433), ("port", 55432),
    ("port", 5432), ("port", True), ("server_port", 5432),
    ("system_identifier", "7725449361572733740"), ("system_identifier", "0"),
    ("system_identifier", "18446744073709551616"),
    ("home_database", "resolv_be02_lab"), ("login_name", "resolv_m3f_a0"),
])
def test_worker_profiles_exclude_admin_transport_and_preserved_cluster(field,value):
    with pytest.raises(WorkerContractError):
        profile(**{field:value})


@pytest.mark.parametrize("field,value", [
    ("expected_role_oid",12346), ("binding_generation",2), ("tenant_id","other"),
    ("authority_record_id",REF), ("credential",CredentialReference(AUTHORITY,REF)),
])
def test_target_requires_exact_operator_profile_association(field,value):
    with pytest.raises(WorkerContractError) as exc:
        target(**{field:value})
    assert exc.value.code is WorkerErrorCode.AUTHORITY_MISMATCH


def test_no_default_profile_or_arbitrary_connection_options():
    data = {k:getattr(target(),k) for k in type(target()).__dataclass_fields__ if k!='profile'}
    with pytest.raises(TypeError):
        TrustedWorkerTarget(**data)
    for extra in ('dsn','socket_directory','options','sslmode'):
        with pytest.raises(TypeError):
            ReviewedLocalWorkerProfile(**{**asdict(profile()),extra:'unreviewed'})
