# M3-B populated upgrade: deferred tenant-context fixture failure

Reviewed baseline: `127df48a28b40e63a133df7093576662fbe80f50`.
Owner accepted the investigation and authorized a fixture correction and explicit
guarded resumption implementation. Native execution needs separate approval.

## Original failure and exact cause

The owner independently qualified the fresh gate, including injected rollback,
concurrent migration serialization, replay and verification. The separately run
`test_02_populated_007_upgrade_preservation_and_rollback` failed when the
`engine.begin()` block at line 172 committed:

```text
psycopg2.errors.RaiseException: invalid version parent
CONTEXT: PL/pgSQL function resolv_document_integrity() line 11 at RAISE
```

The original sequence was: commit migrations 001–006; begin one fixture
transaction; set transaction-local `app.tenant_id` to A; insert A's snapshot,
content, document with null active pointer, version, update active pointer, job,
index run, chunk and embedding; repeat for B, replacing the GUC; commit. The
snapshot ID equals the version ID, the version points to its own tenant's
document, and the active pointer names that snapshot/version. Insertion order
and synthetic relationship IDs are consistent.

Historical migration 003 defines `resolv_document_integrity()` as SECURITY
INVOKER, with no function-local configuration. Both document/version constraint
triggers are AFTER INSERT OR UPDATE, enabled, DEFERRABLE INITIALLY DEFERRED.
The version branch counts document/snapshot matches by version ID, document ID
and tenant. It raises the reported exception unless exactly one pair is visible.
The document branch similarly checks active-version identity and tenant.

Pending A events execute at commit under B's GUC. FORCE RLS hides A's parents
from `venkat`, which has neither superuser nor BYPASSRLS. The count is zero.
The local GUC remains effective during deferred checks; it has been overwritten,
not cleared too early. Current/session identity is `venkat` throughout the
fixture; the historical trigger does not elevate it. The failed session's GUC
cannot be recovered retrospectively, but its value follows from the source
sequence and the independently reported native failure.

The existing qualified M2 populated fixture explicitly runs `SET CONSTRAINTS ALL
IMMEDIATE` and then `SET CONSTRAINTS ALL DEFERRED` after each tenant. M3-B omitted
this flush. Apply that pattern after each complete graph, before changing tenant,
while retaining one atomic fixture transaction. Do not modify migrations,
integrity functions, RLS, foreign keys, worker grants or migration 008 verification.
No runtime defect is demonstrated by this synthetic multi-tenant transaction.

## Read-only inventory before correction

Observed 2027-01-01 about 09:26 UTC, from repeatable-read READ ONLY administrative
transactions, each guarded on database, port 55433 and system identifier
`7725449361572733740`. Each inspection ended with ROLLBACK. An independently
authenticated read-only venkat backend was matched by PID/database/unique nonce
against the administrator's pinned server. Native function, trigger, FK and
policy definitions confirmed the source analysis. No native write reproduction
was performed.

| Database | Exact ledger | State |
| --- | --- | --- |
| resolv_be02_m3_fresh | 001–008 | 57 tables; only schema_migrations populated (8 rows); private registry and 14 worker policies present |
| resolv_be02_m3_upgrade | 001–006 | 50 tables; only schema_migrations populated (6 rows); all 49 application tables empty; no 007 sidecars, private schema or worker policies |

Both have pgvector 0.8.1. Fresh ledger timestamp: 2027-01-01 09:20:38.947080;
upgrade ledger timestamp: 09:23:09.600075. The fixture transaction rolled back
without retained rows; 007 and 008 were never reached in the upgrade database.
The successful fresh gate must never be repeated. The unchanged upgrade gate
cannot resume because its NEW-empty-database assertion rejects committed 006.

## Approved correction and qualification boundaries

Provide a separate, explicitly acknowledged upgrade-resume stage. It must admit
only the pinned, independently authenticated upgrade database at exact 006,
verify its schema, exclude 007/008 objects and obtain administrative all-tenant
emptiness evidence. Hold migration serialization and relation locks across
preflight and fixture construction so concurrent writes cannot invalidate the
emptiness decision. Preserve normal test_02 admission and all original upgrade
preservation/rollback assertions.

Prepare separately staged native regressions on the empty 006 upgrade database,
with a commit rejection hook and unconditional rollback, administrative pre/post
comparison and no migrations. Cover the original failure, corrected flushing,
wrong tenant, missing parent, bad activation and complete rollback. Offline tests
must cover refusal of unexpected revisions, rows, schema/security drift, identity
and missing authorization. No native gate is authorized by this implementation
approval. Execution commands and measured offline results belong in the companion
correction runbook.

Keep the original fresh pass associated with its exact baseline and preserve the
failed upgrade attempt as evidence. A later upgrade pass must explicitly record
resumption from committed empty 006 at the correction revision, not claim a new
fresh migration. No reset, deletion, port-5432/55432 access, production access,
credential change, push, deployment or later milestone is authorized.
