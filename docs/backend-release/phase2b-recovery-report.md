# Phase 2B synthetic staging recovery

Status: **PASS** for an actual logical export and isolated local restore. Owner separately approved the disposable local PostgreSQL17 database. No source/staging database was overwritten; no additional remote database or paid recovery feature was provisioned.

Command: `uv run --frozen python -m evaluation.recover_supabase_phase2b --project-ref ivoguqhmqfpjaobhardk --authorize-synthetic-export-restore`.

Source: resolv-staging ivoguqhmqfpjaobhardk, postgres17.12, database postgres, verify-full session pooler. Administrator credential was used only for explicitly authorized export/count inspection; ordinary runtime and source security tests use resolv_app. Target: approved container resolv-phase2b-restore,127.0.0.1:55433, database d2c_phase2b_restore. Actual restored server: **17.12 (Debian 17.12-1.pgdg13+1)**. Image digest is recorded in postgres17-image.json.

| Check | Expected | Actual/status | Evidence/limitation |
|---|---|---|---|
| Target safety | Exact approved container/bind/database, no existing tables | PASS | restore-environment.json; target guard in recover_supabase_phase2b.py |
| Source safety | Only synthetic tenant anchors | PASS, all10 tenant ids have p2b_ prefix | source counts/recovery.json; initially empty schema and auth/storage0 |
| Export | Actual pg_dump17 custom archive, verify-full | PASS, **178,053 bytes**, **22.607s** | private ignored archive; not an export of managed schemas |
| Restore | Separate database, source preserved | PASS, **0.396s** | actual pg_restore; not just archive inspection |
| Row counts | Every application table matches source | PASS, all38 tables | recovery.json source_counts |
| Knowledge/provenance | Same active pointers/revisions/content digests and case tenant/session/customer/provenance tuples | PASS | exact source/target comparisons |
| Restricted role | NOSUPERUSER/NOBYPASSRLS; missing context zero rows; own rows visible/foreign hidden | PASS | restored local resolv_app, no superuser isolation claim |
| Migration replay | Ordered ledger remains001/002/003; schema verification | PASS | administrator replay; restricted application schema check |
| Startup | Real app production validation/schema/health | PASS, health200/db ok | recovery.log; in-process ASGI startup, no deployment |
| Active retrieval | Authorized active versions only, positive hits | PASS, **5 hits** | actual retriever against restored DB |
| Supabase hosted PITR or hosted second-project restore | Requires distinct provider recovery scope | NOT EXECUTED | no production/provider disaster-recovery guarantee |
| External object storage restoration | Separate storage recovery scope | NOT EXECUTED | DB-backed policy PDF/text restored; no Supabase Storage introduced |

Archive: `/home/venkat/projects/D2C-backend-release/artifacts/backend-release/staging/phase2b-staging-synthetic.dump`; SHA256 `70ec3c3e1dc53aa9b906d582326ae4b3b9cc5f02cff7529ed8dde613aaa486d5`. It is Git-ignored and mode0600. It contains synthetic credentials/records and should remain private. The public-schema archive may include the existing helper definition; the actual restore list includes only migration-owned application objects, excluding provider helper rls_auto_enable. Managed auth/storage/realtime/vault data and event triggers are not restored or modified.

Representative restored counts: tenants10, sessions29, cases29, messages16, interactions6, knowledge_documents6, versions10, snapshots10, contents9, workflow_runs3, workflow_steps4, outbox14, attachments10, ledger3. Full counts are in recovery.json. No payment rows or tenant provider connections exist. The source is retained, including previous synthetic qualification attempts.

Archive size/timings are for this small fixture. They do not establish production RTO/RPO, failover guarantees, backup retention or a fully qualified Supabase disaster-recovery service. Local restore transport is the approved local Docker connection; remote staging connections retain verify-full throughout.
