# BE-02.03 M3-C C1 — pure-contract qualification for owner review

Status: **IMPLEMENTED AND OFFLINE-QUALIFIED; OWNER ACCEPTANCE PENDING**.
Implementation commit: `5d7da8ad37328f25314493ce6c34554ec4af0ca4`.
Date: 2027-01-01. Branch: `feat/be-02-m3b-integration`.
No C1 implementation or local synchronization commit has been pushed.

## 1. Authorized prerequisites and provenance

The [C0/C1 decision](003-m3c-c0-decisions.md) controls this increment. First the
sixteen accepted M3-B commits were published and the remote SHA verified as
`ad59eaa58afd7ad5b1dd7055f5686895da40a954`. Then main `9cb2f43` was merged normally
in local merge `5ad46cdb6f23ed0afd15db1e9d243f8fea11f248`, without conflicts.
The [separate combined qualification](003-m3c-main-sync-qualification.md) passed
1,574/104 full Python, 306 focused API/identity and all eight browser cases
**before C1 code was written**. Accepted M3-B evidence is unchanged.

Subsequent local commits:

- `1746a47`: publication/synchronization results and separate tracked-DB hygiene note.
- `db3c998`: owner C0 decisions and C1-only authorization.
- `5d7da8a`: pure contract implementation and focused tests.
- The documentation-only commit containing this report, identified in the handoff.

No database was queried by C1. The owner-created pilot DBs, terminal identities,
credentials, M3-B ledgers, grants and historical source/migration files were not
modified. The original untracked diagnostic file retains its accepted SHA256.

## 2. Exact implemented inventory and interfaces

| File | Responsibility |
|---|---|
| `controlplane/knowledge_processing/worker_security.py` | Standard-library-only frozen contracts, strict configuration/association validation, protocols and fixed safe diagnostics. |
| `tests/platform/test_knowledge_worker_session_contracts.py` | 107 pure positive/negative/clean-process cases; no PostgreSQL connections or mocked native-catalog claims. |

No dependency or lockfile change. No `db/knowledge_worker_session.py`, session
factory, connection/pool, database repository or runtime adapter is implemented.
Existing M1/M2 DTOs, fingerprints, manifests and package import behavior are unchanged.

| Type | Exact contract content / purpose |
|---|---|
| `CredentialReference` | Canonical nonzero UUID strings `reference_id`, `credential_epoch`; no secret value, environment selector, path or URL. |
| `WorkerResourceBounds` | Explicit integer record/result-byte/row-byte, admission-wait and transaction/statement/lock-timeout caps; no implicit operational defaults. |
| `TrustedWorkerTarget` | Reviewed `authority_record_id`, tenant/login/home DB, expected role OID/generation, credential reference and bounds. Version 1; closed local-pilot endpoint/profile and C1 admission settings. |
| `ReviewedWorkerAuthority` | Trusted bootstrap protocol returning a reviewed target; no implementation, invocation, web route or environment lookup. Structural conformance does not authenticate authority. |
| `WorkerSecretResolver` | Protocol `resolve(reference) -> WorkerCredential`; not invoked or implemented in C1. |
| `WorkerCredential` | Opaque non-DTO capability protocol `reveal_for_connection() -> str`. Actual acquisition, lifetime and connection use remain C2 review/implementation work. No secret instance is held by any DTO. |
| `TransactionWorkerPrincipal` | Target + transaction UUID, observed tenant/session login/current user/OID/generation, epoch and explicit monotonic start/deadline. Observed values must match the target exactly. |
| `WorkerErrorCode`, `WorkerContractError`, `SafeWorkerDiagnostic` | Closed error codes and immutable message catalog; fixed messages without interpolated input or driver detail. |
| `safe_worker_diagnostic(error)` | Returns only allowlisted code/message; never renders raw str/repr/args/cause/traceback. Unrecognized or damaged errors become operation_failed. |

All data contracts are frozen/slotted dataclasses with strict post-init validation;
constructor keywords reject unknown fields. Nested values must be exact canonical
contract types rather than dictionaries or opaque resolver/secret objects.
`dataclasses.replace` reruns validation. No extensible options map, custom endpoint,
caller tenant override or credential-bearing URL is admitted.

### Closed configuration and provisional caps

- Only `m3-local-pilot-v1`, Unix socket `/var/run/postgresql`, port 55433 and expected
  system identifier `7725449361572733740` are admitted as reviewed configuration.
- Home databases are exactly the two reviewed pilot names, with matching m3f/m3u
  login prefixes. Login names use bounded ASCII identifiers, tenant IDs the bounded
  existing identifier convention; role OIDs are 1..2^32-1 and generations 1..2^63-1.
- NullPool profile, max_connections=1, max_overflow=0, automatic_retries=0,
  READ COMMITTED and read_only=True are fixed. These are assertions for future
  admission, not an active pool or transaction configuration.
- Records 1..100, total result bytes 1..65,536, row bytes 1..total; admission wait
  1..1,000ms, transaction 1..5,000ms, statement 1..min(2,000,transaction), lock
  1..min(250,statement). All fields are required. Bool/float/string coercion fails.
- `scan_row_limit = max_records + 1` describes a bounded overflow sentinel for C2.
  C2 must also stream/project and enforce row/byte caps while retrieving, and reject
  incomplete/oversized results; C1 performs no retrieval and proves no such limit
  enforcement on a server. Hidden retries are disallowed, not implemented.
- Principal deadline must be positive relative to its explicit monotonic start and
  no later than the configured transaction cap. No wall clock is read, no freshness
  or transaction lifecycle is proven and no principal is accepted as a bearer token.

These caps are provisional local test configurations, not production defaults,
performance measurements or a hostile-client resource sandbox. New isolated native
resources/profiles require separate authorization, never automatic use of preserved
M3-B terminal fixtures or arbitrary endpoints.

## 3. Trust boundary, errors and secrets

**A constructor is not authentication.** A syntactically valid authority UUID and
scope claim can be fabricated by Python callers. The future runtime must obtain
configuration from reviewed operator authority and independently authenticate and
freshly query scope in each read transaction; no current route/job DTO consumes
these contracts. Ambient web identity, tenant context and environment variables
are not read by C1. No schema changes or permission checks are simulated.

The secret reference is an identifier, not secret material. Operator/bootstrap and
the future resolver must preserve that distinction; syntax cannot prove a UUID is
never mistakenly used as a secret by an external caller. Resolver conformance is
an interface assertion, not permission or a secret-store implementation.

Error codes distinguish invalid_configuration, authority_mismatch,
transaction_mismatch, deadline_exceeded, admission_exhausted, secret_unavailable,
incomplete_result, oversized_result, cancelled, connection_unusable and
operation_failed. Their fixed messages carry no caller detail. Raw external
exceptions must be projected through safe_worker_diagnostic at future boundaries;
logging raw exceptions or exc_info is forbidden by the contract. This helper does
not globally sanitize a caller's logger or third-party driver output.

Constructor unknown-field TypeErrors must likewise be projected at boundaries;
no user-configured error strings/details are accepted. The sole credential-shaped
URI in tests is an explicit synthetic invalid-reference case, with noncredential
placeholder content, rejected before DTO creation. No real token/password is in
code, tests or docs. No passwords, secrets or provider capabilities are resolved.

## 4. Actual offline qualification

| Execution | Result |
|---|---|
| Initial focused C1 run | 105 passed in 1.43s; then two additional redaction/ambient-state cases were added. |
| Final focused C1 run | **107 passed in 0.93s**, zero failed/skipped. |
| Expanded C1 + existing M1 contract/embedding/isolation suites | **194 passed in 1.82s**, zero failed/skipped. |
| Full frozen offline suite with C1 | **1,681 passed, 104 gated skips**, 11,885 warnings, 64.11s. |
| Syntax/AST, diff whitespace, pure import and diagnostic/source preservation | Passed. No dependency additions or existing security/migration changes. |

Tests ran against the exact source bytes committed as `5d7da8a`, before committing
those bytes. The full-suite growth is 107 cases over the combined-main 1,574-pass
baseline. Counts do not reuse the accepted 1,556-pass M3-B baseline or claim new
native evidence. Existing native PostgreSQL gates were skipped, not rerun.

The clean-process probe denies db/SQLAlchemy/psycopg2/gateway/identity/provider
imports, socket effects, subprocesses, environment mutation and filesystem writes.
It imports and constructs the pure contracts with no service secrets. Additional
cases cover poisoned ambient authority variables, exact primitive types, finite
bounds, cross-field constraints, unknown fields, authority/principal mismatches,
role switching, epoch/generation changes, deadline boundaries, deep immutability,
UUID/name normalization, protocol noninvocation and exceptions whose str/repr raise.
Offline validation is not native SQL catalog, authentication or RLS qualification.

### Reproduction commands

From this checkout, reuse the verified frozen Python 3.12.16 environment:

```bash
UV_PROJECT_ENVIRONMENT=/home/venkat/projects/D2C-backend-integration/.venv uv sync --frozen --offline --dry-run
UV_PROJECT_ENVIRONMENT=/home/venkat/projects/D2C-backend-integration/.venv uv run --frozen --offline --no-sync python -m pytest tests/platform/test_knowledge_worker_session_contracts.py -q --disable-warnings
UV_PROJECT_ENVIRONMENT=/home/venkat/projects/D2C-backend-integration/.venv uv run --frozen --offline --no-sync python -m pytest tests/platform/test_knowledge_worker_session_contracts.py tests/platform/test_knowledge_processing_contracts.py tests/platform/test_knowledge_processing_embeddings.py tests/platform/test_knowledge_processing_isolation.py -q --disable-warnings
UV_PROJECT_ENVIRONMENT=/home/venkat/projects/D2C-backend-integration/.venv uv run --frozen --offline --no-sync python -m pytest tests -q --disable-warnings
```

Executed commands used env -i, an allowlisted PATH/HOME, the explicit environment
above and PYTHON_DOTENV_DISABLED=1. No owner credential variables were passed to
subprocesses or altered in the owner's terminal. Every test uses existing isolated
fixtures. No native configuration variables or attestation file are needed for C1.

## 5. Source and private evidence integrity

| Committed source | SHA256 |
|---|---|
| `controlplane/knowledge_processing/worker_security.py` | `d8d871c0d38673a6b5a6a596f3f374beda3fe1c2fa3e42f0183dcf196493d1fb` |
| `tests/platform/test_knowledge_worker_session_contracts.py` | `729366a8fbe2ceb127c5626a84d3e0fbfc6960d9d326813e3f7ade9c797f2e70` |

Private group: `~/.local/state/resolv-m3c-qualification/resolv-m3c-sync.JGGuBCEX`.
Files are mode 0600 under a mode-0700 directory; raw output stays outside Git.

| Private log | Bytes | SHA256 |
|---|---:|---|
| `c1-expanded.txt` | 260 | `28a7f309ac6e742808fb6ac08242ca4a48579d335289ed0957eba7523a29f736` |
| `c1-focused-final.txt` | 180 | `422311c4721afc52a4d869cfdd1d8adc05ea595349620707798918252b22bb8d` |
| `c1-focused-first.txt` | 180 | `b6e2fc76acc9348118e6754cb69aaefa4bf13264db7cd624b1f2d158463ed20d` |
| `c1-full-offline.txt` | 2061 | `080a72a89618f8a1ae0377befb130db0389a2122e307f59ade0ff2d4c535110f` |

## 6. Owner review boundary and required next decisions

C1 acceptance is pending. Review the implementation and pure-contract limitations
before authorizing any C2 work. No active connections, pools, transaction admission,
actual bounds enforcement, cancellation/reset, worker loop, registry mutation,
source access, embeddings/providers, migration/grant changes, purge, readiness or
serving activation are implemented. M1/M2 canonical persistence remains unchanged.

Before C2, review the recorded CHECK-expression, index-definition and legacy RLS
follow-ups; resolve applicable security gaps before C4 without modifying accepted
historical migrations. Actual secret lifetime/redaction, fresh authenticated scope,
streaming projection/bounds and rollback/physical close require C2/native evidence
on separately approved isolated resources. DISCARD ALL and QueuePool remain C3
qualification candidates, not available runtime features.

Remote integration remains at the published M3-B SHA. Main is unchanged. The normal
local merge and all C0/C1/report commits await owner review and are not pushed.
No M4–M9, production qualification, deployment or new database access is authorized.
