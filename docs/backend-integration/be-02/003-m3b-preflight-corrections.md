# M3-B owner-review corrections before PostgreSQL execution

Baseline reviewed by owner: `8608294912b34a597b9d35eb8230d14530d4e96a`. This focused correction preserves that history and the accepted synchronization; it does not redesign M3-A or qualify a running database boundary. Work remains solely in the isolated `feat/be-02-m3b-integration` checkout.

## 1. Correct policy syntax and independent inventories

`binding_owner` now ends with `USING (true) WITH CHECK (true);`. The invalid `WITH CONSTRAINT ck_kwb_10 CHECK` clause is removed. The original broad CHECK-naming operation confused an RLS WITH CHECK with a table CHECK. SQLAlchemy text compilation did not parse PostgreSQL grammar and did not catch it.

Expected native table constraints are now an explicit frozen `REGISTRY_CHECK_NAMES` manifest: **ck_kwb_1 through ck_kwb_9**. `verify_registry_check_inventory()` checks only the names returned by native table reflection. `verify_registry_policies()` separately checks owner/self RLS policy names, roles, command, permissive status and expressions. No ck_kwb_10 is expected or introduced. Focused regressions lock the policy clause, exact nine names, unexpected/missing names and independent policy rejection; unrelated SQL/comment text cannot manufacture a table constraint.

## 2. Focused PostgreSQL SQL review

| Area | Reviewed result / execution limit |
| --- | --- |
| Policy definitions | Correct CREATE POLICY grammar; separate owner/self and restrictive policies; all 14 restricted relations and worker column grants unchanged. Both USING/WITH CHECK still bind tenant to authenticated scope and the context. |
| Registry constraints | Nine named CHECKs, existing PK/UQ and two NO ACTION FKs retained; no data/retention changes. Native table reflection and RLS inventories are independent. |
| Role transitions | Existing explicit migration-owner -> private owner -> helper owner transitions retained; temporary CREATE/REFERENCES revoked; migration still rejects superuser/BYPASSRLS and simulated SET ROLE identity. |
| Guards/helper | No authority or state semantics changed. SERIALIZABLE-only provisioning, generation/active limits, terminal immutability, fixed search_path, argument-free SECURITY DEFINER helper and original session_user identity retained. |
| Catalog calls | Reviewed pg_has_role SET/USAGE, table/column privilege/OID signatures and PostgreSQL-18 MAINTAIN privilege; normal verification still does not read privileged control/HBA catalogs. Operator control identity and backend proof remain separate. |
| Reflection/normalization | Existing native FK schema reflection, explicit column/type/signature metadata and narrow alias/typecast normalization retained. No arbitrary extra-policy exemption or invented constraint. Actual driver/deparser outputs remain a PostgreSQL gate. |
| Native constraint inventory | Exact expected nine named table constraints; separate FK/UQ/index/validated status and policy checks. Inventory checks are not a claim of full hostile-administrator semantic attestation. |

Review used [PostgreSQL 18 CREATE POLICY grammar](https://www.postgresql.org/docs/18/sql-createpolicy.html), [timeout semantics](https://www.postgresql.org/docs/18/runtime-config-client.html), [privilege inquiry functions](https://www.postgresql.org/docs/18/functions-info.html), and [backend activity identity fields](https://www.postgresql.org/docs/18/monitoring-stats.html). No server SQL parser or PostgreSQL execution was used. Manual review, Python compilation and placeholder compilation are not native qualification.

## 3. Separate bounded time profiles

Worker defaults remain **2s statement / 250ms lock / 5s transaction**. No worker privileges, role flags or global limits are weakened. A new read-only gate asserts these ordinary connection defaults.

- Migration, complete catalog verification and operator provisioning: statement 60s, lock 45s, idle-in-transaction 30s, transaction 180s. Migration futures have a 240s outer bound.
- Operator attestation/lifecycle/backend certification: statement 30s, lock 10s, idle 30s, transaction 120s, subprocess 150s outer bound.
- Test-only multi-query negative inventories, prepared statements and deliberate old-snapshot coordination: statement 15s, lock 5s, idle 30s, transaction 90s. The 10s barrier no longer exceeds an inherited 5s transaction/idle allowance.

Profiles are explicit connection/session settings, not ALTER ROLE or cluster-default changes. Long profiles are used only by qualification connections needing them. The qualification preflight rolls back its short identity query before waiting on an operator subprocess, so a normal worker connection is not held in an idle transaction during certification. Exceeded bounds remain measured test failures; no retry removes guards or adds privileges.

## 4. Same-cluster identity and operator calls

The collector CLI now requires `--expected-system-identifier` and rejects a mismatch before HBA collection. The bounded collector still connects only as postgres to the explicit new Unix socket/port-55433/postgres database. Its report must match the separately pinned `M3B_CLUSTER_ID`.

Every `operator_sql()` call — login/expiry update, termination or read-only proof — establishes bounded settings, checks current/session user, database, port and control-system identifier, then runs the requested SQL on the **same psql session**, with ON_ERROR_STOP. Each process has fixed socket/port/user/database arguments. Invalid pins, missing acknowledgment, stale/malformed evidence or failed operator guards fail closed; no fallback connection or role is attempted.

To link actual migration/reader connections to that pinned server without administrative grants, the test-only checkout preflight uses an unpredictable connection marker in application_name plus the backend PID. The reader supplies only its own identity/PID. The independently pinned operator must see the exact PID+marker+login+home database in pg_stat_activity. A wrong server or PID reused on another cluster cannot satisfy that marker proof. The read transaction ends before this administrative lookup. Termination also filters the current activity row by the exact PID, marker, login and home database, rather than terminating a potentially reused PID alone. This is a qualification harness check, **not M3-C production pool/session code**, and gives workers no pg_control_system, HBA or monitoring privilege.

## 5. Exact staging and safe reruns

The [updated owner runbook](003-m3b-provisioning.md) supersedes its former one-command whole-file instruction. Explicit `M3B_STAGE` is required before any test connection or operator process; unclassified gates fail closed. Refresh administrative evidence before a stage if it is older than 15 minutes; preserve older evidence files and never silently repin.

Order after separately authorized provisioning/execution: **migration -> bindings -> read-only -> negative -> tamper -> lifecycle**. Migration/bindings/lifecycle are one-shot and refuse incompatible state. Read-only uses persistent B1/unbound fixtures and no lifecycle mutation. Negative gates attempt only denied/rolled-back operations; full A1-positive coverage must precede lifecycle. Tamper gates are repeatable rolled-back administrative DDL, explicitly not read-only. After lifecycle, rerun the negative stage with `-k 'not test_20 or b1'`, because A1 is intentionally revoked. Do not delete tombstones or reset credentials/expiry to make a one-shot gate repeatable.

No stage command has been executed here. Staging is operational qualification preparation, not a new runtime feature or architecture approval loop. The planned next owner-authorized action remains provisioning followed directly by PostgreSQL qualification.

## 6. Executed checks and preserved scope

Executed from this checkout with the existing frozen interpreter, no dependency installation:

```bash
/home/venkat/projects/D2C-backend-integration/.venv/bin/python -m pytest tests/platform/test_knowledge_worker_preflight_corrections.py tests/platform/test_knowledge_worker_security.py tests/platform/test_knowledge_worker_security_postgres.py -q
/home/venkat/projects/D2C-backend-integration/.venv/bin/python -m pytest tests/platform/test_knowledge_worker_security_postgres.py --collect-only -q
/home/venkat/projects/D2C-backend-integration/.venv/bin/python -m pytest -q
```

- Focused: **41 passed, 58 PostgreSQL gates skipped**, 2.60s. Operator/subprocess and DBAPI preflight regression tests use mocks; no sudo/process/server connection executes in them.
- Collection: **58 PostgreSQL cases** (one additional ordinary-worker timeout check). Collection is not execution.
- Full suite: **954 passed, 79 skipped, 48.47s**. Skips comprise 21 existing PostgreSQL gates and the 58 current M3-B gates; none ran against a server.

Review artifacts are under ignored `artifacts/m3b-preflight-corrections/`, including focused/full logs, collection and diffs. Historical implementation/qualification records are retained as historical evidence; this record supersedes only current preflight/staging instructions. No migration 001–007 file, original checkout/diagnostic, developer database or existing port-55432 resource was changed. No PostgreSQL connection/provisioning/migration, M3-C/M4–M9, source payload, worker execution, provider/embedding execution, purge/readiness/activation, push/merge/deployment occurred.

One focused correction commit contains these changes. Stop for owner review before provisioning or PostgreSQL execution.
