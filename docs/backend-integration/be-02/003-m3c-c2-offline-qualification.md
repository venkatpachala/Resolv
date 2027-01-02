# M3-C C2 reference adapter — offline qualification, native execution pending

2027-01-02. Branch feat/be-02-m3b-integration. **Owner review required**.
This is offline-testable C2 preparation, not native authentication or production
qualification. No database, HBA, role, credential, grant or migration was changed.

## 1. Separate scoped history and implemented inventory

- Baseline aa778499c05cae93e3e488b7ffc17cbf6083c53e preserves accepted C1 code and
  earlier M3-B publication/qualification records.
- `7d54397`: [pure endpoint correction](003-m3c-c1-endpoint-correction.md), 122
  focused passes before adapter implementation, and [security follow-up review](003-m3c-security-followup-review.md).
- `f6d4bfefb5b83797864193e817b28083cd8a77a0`: offline-testable NullPool adapter and
  its 69 DBAPI-double tests. No application/worker entry point invokes it.
- The documentation-only commit containing this report and the native plan,
  identified in the handoff. None of these commits was pushed.

| New/changed file | Purpose |
|---|---|
| controlplane/knowledge_processing/worker_security.py | Version2 target with required exact reviewed TCP profile; no database/client dependency or auto-selection. |
| tests/platform/test_knowledge_worker_session_contracts.py | Updated pure association/import tests and explicit exclusions of sockets, old pin, old host ports and unknown options. |
| db/knowledge_worker_session.py | Explicit trusted bootstrap, actual SQLAlchemy NullPool with offline-injected driver, fresh read transactions, bounded metadata projection, detached result and fail-closed rollback/physical-close path. |
| tests/platform/test_knowledge_worker_sessions.py | 69 actual NullPool + DBAPI-double cases, not simulated native catalog evidence. |
| Three review/plan documents plus this report under docs/backend-integration/be-02 | Endpoint correction, security follow-ups, proposed native plan and actual offline outcomes. |

No dependency or frozen lock change. No historical migrations001–008, policy,
helper/guard, verifier, attestation collector/capsule, source lifecycle, frontend
or provider implementation changed. Canonical M1/M2 source/artifact authority and
fingerprint semantics remain unchanged.

## 2. Trusted bootstrap and transport

WorkerSessionFactory accepts only trusted bootstrap authority/resolver objects and
an explicit nonempty tuple of reviewed profiles (bounded to32). It checks exact
profile membership and association, not a caller DSN, endpoint or options mapping.
No default profile, native environment selector or admin fallback exists.

The corrected profile is worker loopback TCP/SCRAM, not the administrative Unix
socket. It targets host 55434 into a separately proposed namespace server55433;
it refuses the preserved M3-B pin and host ports55433/55432/5432. Its exact new
cluster/OID/epoch association must come from owner-reviewed provisioning, not a
unit-test pin, worker pg_control query or runtime administrator callback.

Matching configuration/port/OID is not cryptographic production server identity.
The local endpoint/proxy remains trusted operator infrastructure; TLS, external
poolers and production server identity are not qualified. Profiles are not
self-authenticating bearer tokens and are not accepted from processing/API DTOs.

Bootstrap/import creates no connection. On each explicit read, the resolver
supplies an opaque capability and the driver receives a transient secret value.
No secret enters the target/result/pool URL, SQL text, exception or log. The
adapter drops credential/password references after opening; Python string memory
zeroization is not guaranteed. The concrete production secret store/lifetime is
not implemented by the protocol or the test double.

Native default connection uses fixed host+hostaddr/db/login, require_auth SCRAM,
no SSL/GSS fallback on this local-only profile, passfile=/dev/null and internally
constructed bounded startup options. It refuses ambient PG* variables instead of
reading their values or changing the owner's environment. Driver import is lazy.
Local libpq accepted the require_auth option through parsing only; no connection
or SCRAM exchange was attempted.

## 3. Read transaction and detached bounded output

1. Validate the requested table against unchanged 008 WORKER_COLUMNS; caller SQL,
   filters, columns, credentials and tenant overrides are not accepted.
2. Acquire the factory's one-slot semaphore with finite admission wait within the
   operation deadline. NullPool has no idle reuse, overflow, pre-ping or retry.
3. Authenticate a fresh physical login. Reject a non-idle inherited transaction;
   set READ COMMITTED READ ONLY before the first statement. Startup settings
   already request read-only/RLS and bounded server timeouts.
4. Observe current_user=session_user, exact home DB/internal server port, own
   role OID/flags/connection limit, RLS and transaction mode. No privileged
   cluster-control query is used.
5. Query argument-free worker_scope_v1 freshly (LIMIT2, exactly one row required).
   Match tenant/OID/generation to the immutable target/credential epoch and create
   an internal transaction-bound principal. It never escapes as a bearer token.
6. Set transaction-local tenant context and bounded remaining timeouts with
   parameters. Verify returned tenant context. Do not use web ORM session hooks.
7. Select exactly the metadata manifest with parameterized tenant and limits.
   A server named cursor fetches one row at a time with max_records+1 sentinel.
   The projection first bounds total source-text octets before JSON construction,
   then exact JSON octets before transfer. Oversize is a NULL error sentinel,
   never a WHERE clause silently hiding a record.
8. Before parsing/appending each bounded row, check row count, UTF-8/wire bytes,
   aggregate result budget and deadline. Reject malformed shapes, wrong tenant,
   incomplete/oversized results without releasing partial data. All projected
   metadata values are text/null, returned as nested immutable tuples, not ORM
   objects, cursors, lazy iterators or a live principal.
9. Close cursors, explicitly rollback and physically close through NullPool on
   success/failure. Release no result until cleanup and final deadline checks pass.
   If cursor close, rollback or physical close is uncertain, permanently poison
   this factory so it cannot create a later connection. No reset/repair/retry.

MetadataReadResult exposes table, columns, rows and encoded_bytes. The byte budget
includes the compact fixed table/column/result envelope and bounded wire-row JSON
plus separators; no unlimited result is fetched before validation. More rows than
fit produces incomplete_result; row/aggregate oversize produces oversized_result.
This reference API intentionally offers no partial pagination or processing loop.

The single-admission guarantee is per factory/process. Trusted bootstrap must own
one factory per credential profile/epoch; this is not distributed admission across
independent processes or hostile clients. The independent server role cap remains
part of native/operator qualification. Poisoning requires operator reconciliation;
recreating a factory is not an authorized workaround for unknown backend cleanup.

## 4. Failure/deadline/redaction boundaries

All external Exception values are reduced to fixed safe diagnostics; raw details,
str/repr, args and chains are not returned/logged. Physical close errors are caught
before SQLAlchemy pool logging can render a raw driver exception. Acquisition or
connection errors do not retry. Cleanup errors deny output and poison the factory.

Deadline checks occur around connect, execute, fetch and before result delivery,
including after cleanup. Requested libpq connect timeout and server statement/
transaction limits complement cooperative checks, but an in-flight blocking driver
call cannot be forcibly interrupted by this C2 path. Actual libpq timeout rounding,
network interruption and physical backend disappearance need native evidence.
No hard real-time or uninterruptible-IO termination guarantee is claimed. C3
cancellation, QueuePool and DISCARD ALL reuse are absent.

A running cursor/query retains its statement snapshot. A later transaction must
freshly authenticate/query binding; no instantaneous revocation of an in-flight
statement is promised. No runtime pg_signal_backend or administrative callback.

## 5. Actual tests and retained iterations

| Run | Result |
|---|---|
| Pure configuration correction before adapter | 122 passed in 1.51s. |
| Initial adapter+contract draft | 184 passed in 1.97s; additional failure cases followed. |
| Expanded collection attempt | Refused before tests because one1025-character fixture expanded past portable test-ID length. Short explicit IDs fixed the test label, preserving the assertion. |
| Final focused corrected profile+adapter | **191 passed in 1.31s**, zero failed/skipped. 122 pure cases +69 DBAPI-double cases. |
| First full offline adapter tree | 1,765 passed/104 gated skips, 71.10s; then review strengthened poisoning after uncertain cleanup. |
| Final full frozen offline tree | **1,765 passed,104 gated skips**, 11,885 warnings, **73.82s**. |
| Frozen environment/lock/syntax/whitespace | Environment dry-run checked 126 packages, would make no changes; lock check194 packages, AST and diff checks passed. |

Commands used env -i with only reviewed PATH/HOME, PYTHON_DOTENV_DISABLED=1 and
UV_PROJECT_ENVIRONMENT=/home/venkat/projects/D2C-backend-integration/.venv, then:

```bash
uv sync --frozen --offline --dry-run
uv run --frozen --offline --no-sync python -m pytest tests/platform/test_knowledge_worker_sessions.py tests/platform/test_knowledge_worker_session_contracts.py -q --disable-warnings
uv run --frozen --offline --no-sync python -m pytest tests -q --disable-warnings
```

Tests cover fourteen-table projection/parameterization, strict identity/role/mode,
empty/multiple/foreign/stale scope, per-read login, SQL failures, secret/bootstrap
failures, environment rejection, single-slot contention, row/UTF-8/aggregate limits,
malformed results, empty completion, deadline/late-connect checks, disposal,
cleanup poisoning and clean-process inert import. Actual NullPool is exercised
with offline DBAPI doubles; no native provider/catalog/security conclusion follows.
The 104 gated skips remain unexecuted native/optional coverage. No browser rerun
was necessary for these isolated backend changes; earlier browser evidence is not
relabeled as execution on this adapter.

## 6. Security review and native blockers

The [source-based follow-up review](003-m3c-security-followup-review.md) preserves
CHECK-expression/index verification gaps and legacy A/B policies. None is silently
fixed or waived. New native resources require exact operator CHECK/index review;
C4 and any write authority require the applicable security gaps resolved with
independent qualification, without rewriting historical migrations.

The [native plan](003-m3c-c2-native-plan.md) proposes an isolated loopback namespace,
new PGDATA/admin socket/roles/credentials, unchanged 008 prerequisites, new system
pin, exact operator profiles and positive/negative native matrix. Nothing was
provisioned. New actual pin/OIDs/secrets, namespace-aware attestation transport,
full drift review, test harness and owner execution approval remain prerequisites.
Existing M3-B databases/terminal fixtures are not a fallback test environment.

No QueuePool, DISCARD ALL reuse, C3 cancellation, worker loop, registry mutation,
source payload access, embedding/provider dispatch, financial/policy execution,
purge, readiness, activation or M4–M9 is implemented. No push/main merge/deployment.

## 7. Integrity and private evidence

| Source | SHA256 |
|---|---|
| `controlplane/knowledge_processing/worker_security.py` | `21f7ec032f9d46869eaf2deb3ff3e50042073e4606be16d5037689e68a22ed83` |
| `db/knowledge_worker_session.py` | `c73843d86990ae85d0cb6a2eab0bdaf8ba3660f99deec5922d5ed22a65566875` |
| `tests/platform/test_knowledge_worker_session_contracts.py` | `af784570cfe35897854515fb66bb37d1908a3e6e0715b58f4850db0a109473ff` |
| `tests/platform/test_knowledge_worker_sessions.py` | `4a11e9a2769115c490531dcca73a426e5557a99a331863d09a7a865a0a6ea56f` |

Private logs: `~/.local/state/resolv-m3c-qualification/resolv-m3c-c2.xlHIblwB`.
Mode 0600 files under 0700 directory; no raw logs, attestation or secrets in Git.
Hashes are integrity observations, not independently signed evidence.

| Private file | Bytes | SHA256 |
|---|---:|---|
| `focused-cleanup-final.txt` | 260 | `fa1460f72d55ac54af95f73c79e19c63a93d0a27929ed9b81ca7b1ec65a9e525` |
| `focused-final.txt` | 248 | `9914c5f3f6e18ffcb9505cba9293ab01cca5a8f3232da8921bc9e86790994d07` |
| `focused-first.txt` | 260 | `4e2e52dfcd83bf5c2eb311aa4c267a9c0f04eb3aafd631b7234c8da568cd4725` |
| `focused-rerun.txt` | 260 | `bac17b8430529d4a047b6d37d2a6082288c0aff2950777405c162bb8e618c649` |
| `full-cleanup-final.txt` | 2141 | `6e9238e8109f5a256696c0d32f98d49e223d70be5c6124e47efbffcbacb0b8e1` |
| `full-offline.txt` | 2141 | `c41853d3da9b416d59c6d3da977f860e45677f2ae9b014667e5b9d1089d32352` |

Stop for owner review. C2 native execution and all further implementation remain
unauthorized. Accepted history, original worktrees/diagnostic, existing credential
environment, port5432/55432/55433 databases and historical qualification records
remain preserved. This report establishes offline behavior only.
