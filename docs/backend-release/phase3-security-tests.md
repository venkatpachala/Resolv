# Phase 3 executed security tests

Commands run from the backend workspace with its locked isolated environment. Local integration uses POSTGRES_TEST_ADMIN_URL set privately to the dedicated disposable d2c_test container; URLs/role passwords are intentionally omitted here.

| Command / check | Expected | Actual | Evidence |
|---|---|---|---|
| Preflight `uv run --frozen pytest -q -rs` | Accepted228 baseline | PASS228,0 failed;6.64s | evidence/phase3/baseline-pytest.log |
| Preflight `uv run --frozen python -m evaluation.release_gate` |179 scoped +10 scenarios | PASS179,10 scenarios; pytest4.74s; HTTP/multi/retrieval skipped | baseline-release-gate.log |
| Preflight `uv run --frozen python -m evaluation.check_postgres_phase2` | Restricted-role actual PG pass | PASS; stored counts checked | baseline-postgres.log |
| Final `uv run --frozen pytest -q -rs` | All tests pass | PASS340;0 failed/skipped/xfail/xpass;14.06s | full-suite.log; latest rerun recorded in qualification |
| Final `uv run --frozen python -m evaluation.release_gate` | Scoped regression + deterministic scenarios | PASS291 +10; unauthorized_side_effect=0; pytest12.17s | release-gate.log; optional HTTP/multi/retrieval NOT EXECUTED |
| `uv run --frozen python -m evaluation.check_postgres_phase2` | Existing RLS/provenance/transaction regression | PASS actual restricted-role PG16 | postgres-phase2-regression.log |
| `uv run --frozen python -m evaluation.check_postgres_phase3` | Security races/rollback/roles | PASS8 groups, including persisted separate-process ops lockout | postgres-security.json and .log; per-group durations |
| `POSTGRES_QUALIFICATION_OUTPUT_DIR=docs/backend-release/evidence/phase3/migration-recovery uv run --frozen python -m evaluation.qualify_postgres_phase2a` | Fresh/upgrade/replay/recovery | PASS to004, independent engines; restore into separate allocated DB | migration-recovery/postgres-qualification.json and migration-recovery.log |
| `uv run --frozen python -m evaluation.profile_phase3_auth` | Bounded auth measurement without model IO | PASS local auth only;21 statements,3 transactions,3 checkouts | auth-profile.json |
| `uv run --frozen python -m evaluation.inventory_phase3_routes` | Enumerate nested FastAPI routes / schema |124 registrations; reviewed family map | phase3-route-inventory.json; phase3-openapi.json |
| Hosted Phase3 migration/RLS/PG17 security | Separate owner approval first | NOT EXECUTED | phase3-database-changes.md |
| Real browser frontend CSRF flows | Coordinated client implementation | NOT EXECUTED | phase3-api-contracts.md |
| Real SMTP / Shopify / Stripe / paid AI | Prohibited in phase | NOT EXECUTED | deterministic doubles only |

## Assertions and actual scope

- New deterministic API tests exercise owner/ops domain separation, revoked/expired/disabled sessions, logout replay, owner password lifecycle, reset single-use/expiry/unknown tokens, rollback/retry, generic recovery response, safe fixed redirects, session fixation, production CSRF, trusted/untrusted CORS, private evidence ownership, intake replay conflicts, encrypted one-time keys and adversarial graph/tool authority fields.
-87 parameterized private route registrations deny anonymous access before DTO validation; this is not87 independent successful product journeys. Existing API and lifecycle suites retain resource/tenant ownership regressions. Complete positive/negative permutations for every route are not claimed.
- Actual PG8 groups: two concurrent resets yield one success/one invalid; reset transaction fault rolls back and retry works; five atomic failed ops attempts persist lock and separate-process correct login denial; parallel revocations stay revoked; parallel rotations leave one active key; competing intake decisions yield200/409; merchant cannot resume ops pause and rollback preserves audit/state; runtime role is NOSUPERUSER/NOBYPASSRLS, missing tenant context hides pauses, audit mutation is denied.
- Existing PG Phase2 suite rechecks handoff/reply/order intake/quota/evidence/approval races, parent associations, tenant isolation, pool context and version activation. The migration/recovery suite runs fresh,001/002 upgrades, replay, transaction rollback/retry, concurrent migration engines, persisted TEST process restart, active-only retrieval, backup/restore/counts/startup. Synthetic databases are retained with unique local prefixes; source databases are not overwritten.
- The new security tables in the backup drill contain zero credential/session events in the general Phase2 fixture. Restoring a populated Phase3 credential/audit dataset is NOT qualified by that drill; add this to the approved staging/recovery extension.
- Column-scoped restricted-role ACL tests additionally deny session actor substitution, reset account reassociation and owner email changes.
- No tests are deleted to force a green result. The old8-attempt429 merchant assertion was replaced by a stronger V3 five-attempt persisted-lock assertion with generic401 and Retry-After. The old widget sandbox-positive test now correctly uses supervisor authority and has separate widget-denial regression coverage. Migration tests assert the exact ordered current revision list, not a loose count.

Earlier debugging attempts found the stale migration count, locked-login HTTP contract mismatch, reset outbox provenance-at-commit, session issuance/reset race and private-evidence route-family exception. Corrections preserve the new security assertions. Debug logs are retained separately; final evidence alone determines the reported PASS.
