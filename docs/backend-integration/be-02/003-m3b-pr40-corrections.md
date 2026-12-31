# PR 40 integration corrections

These corrections preserve accepted M1/M2 history and historical migrations
001–007. They do not qualify M3-B's PostgreSQL runtime boundary.

## Ordinary migration and startup

The application migration and verification target defaults to
`007_knowledge_processing_ownership`. Revision 008 remains registered, but requires
an explicit `through_revision='008_knowledge_worker_security'` in the qualified
pilot harness. The CLI exposes `--through-revision` for explicit targeting; this
does not authorize running it against an existing environment.

Default verification rejects a database carrying 008 instead of silently
ignoring its altered security policies. Pilot qualification explicitly verifies
008. Ordinary production startup remains verification-only; it neither provisions
private pilot roles nor installs extensions. Do not enable the pilot worker in
an ordinary deployment.

## Large-object capability

`pg_catalog.lo_creat(integer)` is an alternate creation entry point. It is now
included in the operator revocation inventory and the effective callable-routine
verifier. A prepared PostgreSQL negative test expects `42501` for
`SELECT pg_catalog.lo_creat(-1)`. This server-side gate has **not** been executed
in this correction pass. Previously provisioned pilot databases need the owner's
reviewed additional routine revocation before qualification; no local ACLs were
changed here. Regenerate the reviewed operator capsule for the corrected source
revision rather than using a capsule exported before this fix.

## Initial portable verification

The focused pilot opt-in, migration lifecycle, worker security definition and
preflight correction suites passed: **50 tests**. SQLite proves migration dispatch
and ledger behavior, not PostgreSQL privileges or RLS. Database qualification,
worker execution, serving activation and deployment remain disabled.

## CI checkout and PostgreSQL prerequisites

Three jobs running the capsule tests used shallow checkouts, so the pinned
historical Git object could not be read. Those jobs now fetch full history.
The exporter still reads only pinned Git blobs and fails closed with an explicit
error if history is missing. It never substitutes unreviewed worktree files.
The corrected capsule source pin is `4b4074af512483c3727328fee96232b6400bcb1d`.

The disposable PostgreSQL services and fresh-volume Compose manifests use
`pgvector/pgvector:0.8.1-pg16` (same PostgreSQL major version). CI installs the
extension explicitly as its fixture administrator before invoking migrations.
For fresh Compose volumes only, the existing operator init script installs it
before application migration. Migration 006 and its operator-only prerequisite
remain unchanged. No application runtime gets extension-install authority.

Existing volumes do not rerun init scripts. Operators must back up and review
their PostgreSQL 16 image/extension upgrade and install pgvector >=0.8.1 in
`public` before applying 006; these changes neither execute that operation nor
authorize a deployment or volume deletion. Migration 008 is excluded from the
ordinary Compose path.

The PostgreSQL fixture's blanket `ALL TABLES` grants would undo 007's read-only
sidecar permissions. Grants now enumerate model tables excluding the six
processing sidecars, and grant only SELECT on the migration ledger. The phase 3
report records the default 007 ledger rather than claiming pilot 008 execution.

Capsule, CI prerequisite and existing deployment configuration checks passed:
**27 tests**. The selected image manifest was verified at the public registry;
this is not evidence of container execution or server migration qualification.

Full local regression after both corrections: **965 passed, 80 skipped** in
49.68 seconds. The gated PostgreSQL suites remained disabled, including the new
large-object negative case. `uv lock --check --offline`, shell syntax and diff
whitespace checks passed. No hosted database, local PostgreSQL database,
credential or worker state was changed. The preserved owner diagnostic file
retains SHA256 `c762f2d5f3f03526017294b8d892653f177d764a70a9a1341097343668e5d636`.

The deterministic release gate also passed: **901 passed, 80 skipped**, all ten
scenarios passed, and `unauthorized_side_effect=0`. HTTP/provider goldens,
multi-turn provider goldens and external retrieval qualification were not
enabled. GitGuardian incident classification requires separate workspace access;
this code correction does not suppress its three historical false-positive
incidents.
