> Phase2A update: actual local PostgreSQL qualification now passed; see [current results](phase2a-qualification.md). Statements below describing unexecuted PostgreSQL reflect the earlier Phase2 audit. Supabase remains unconnected.

# Recovery evidence

PostgreSQL backup/restore: NOT EXECUTED. pg_dump/pg_restore and a suitable PostgreSQL server are unavailable. Supabase recovery: NOT EXECUTED; no staging project. No recovery-time or disaster-recovery guarantee.

A bounded SQLite-only synthetic smoke DID execute: `uv run --frozen python -m evaluation.sqlite_recovery_smoke`. It creates two synthetic tenants, LIVE/TEST sessions/cases, waiting workflow state and text policies; backs up source into a distinct file, restores into a third file, compares all row counts and parent relationships, verifies active document pointers and TEST provenance, then starts schema/retrieval verification in a new Python process. Source is never overwritten. Temporary files are discarded after measurement; sanitized sizes/durations/counts are in evidence/phase2/sqlite-recovery.json. This does not test PostgreSQL RLS, pg_dump, SMTP, provider recovery or a real restore environment.

## Required PostgreSQL drill after owner infrastructure setup

Use local 0600 pg_service/credential files so commands contain service names rather than passwords. Both source and target must be separately named disposable synthetic databases. The source must be dedicated d2c_test; example target d2c_restore. Never run pg_restore --clean against the source.

```bash
psql 'service=resolv_phase2_source' -Atc 'select current_database(), current_user;'
psql 'service=resolv_phase2_restore' -Atc 'select current_database(), current_user;'
# Confirm source d2c_test and distinct empty target d2c_restore before proceeding.
time pg_dump --dbname='service=resolv_phase2_source' --format=custom --no-owner --no-acl --file=synthetic-phase2.dump
wc -c synthetic-phase2.dump
time pg_restore --dbname='service=resolv_phase2_restore' --no-owner --no-acl --exit-on-error synthetic-phase2.dump
```

Record source/target PostgreSQL versions, size and timings. Run migrations with target migration role; re-establish target app grants/default privileges because --no-acl omits them. Compare table counts, session/case/workflow parents, LIVE/TEST/LEGACY records, active document pointers and content digests. Run restricted-role RLS/pool tests and production schema/startup checks against the restored target through an explicitly guarded restore runner; the existing checker intentionally refuses d2c_restore. No restore runner result is claimed here.

Current PDFs, normalized chunks and evidence bytes live in database blobs, so they are covered by DB dumps. Server vault/signing secrets and any future external objects require separate authorized backup procedures; no secrets copied in this phase. Encrypted tenant credentials cannot be recovered from DB alone without the separately managed vault key. Validate role/sequence ownership, triggers, RLS and app grants after restore. Provider external effects are not reversed by restoring a database.
