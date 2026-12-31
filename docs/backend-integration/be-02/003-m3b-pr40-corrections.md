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
