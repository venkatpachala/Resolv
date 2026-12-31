# BE-02.03 M2 owner acceptance

Recorded 2026-12-31. Accepted implementation: **`ee42902c6f418028ace232199e45ed270d14168e`**, branch `feat/be-02-knowledge-infrastructure`.

The owner accepts M2 for **local persistence and database infrastructure qualification only**, subject to every limitation in the original [M2 qualification record](003-m2-qualification.md). That original evidence is retained unchanged; this is a separate acceptance record.

## Independently reproduced by the owner

- M1 regression: **87 passed in 1.92 seconds**.
- M2 focused qualification: **105 passed in 5.98 seconds**.
- Repeatable PostgreSQL qualification: **8 passed, 2 deselected in 3.49 seconds**.
- Independent TCP runtime authentication passed; both `current_user` and `session_user` returned `resolv_be02_m2_runtime`.
- Migration ledgers: `resolv_be02_lab` at 005, `resolv_be02_schema_test` at 006, `resolv_be02_m2_fresh` and `resolv_be02_m2_upgrade` at 007.

These are owner-reported independent executions, not new runs performed while recording this document. The **two initial fresh/upgrade migration gates were not independently rerun by the owner**. Their implementation-stage evidence remains in the original report; the two deselections are not additional owner passes. The owner did not report a fresh full-regression execution; retain the implementation-stage 902 passed / 21 gated skips separately.

Initial owner-side authentication failures resulted from disposable credential configuration. Resetting the disposable runtime password resolved them. No implementation, schema or privilege changes were required. No password or credential value is recorded here.

## Retained limitations and boundaries

- Context-scoped RLS and an independently authenticated login do not establish authenticated tenant binding: a SQL caller can select its tenant GUC. M3 security review remains required.
- Sidecars remain runtime read-only; controlled schema-owner fixtures are not worker authority. No enqueue/claim/provider dispatch/accounting/readiness/completion/success/publication execution is enabled.
- Canonical SQL checks are structural; trusted codecs enforce duplicate-aware bounded parsing, exact canonical DTO reconstruction and fingerprint verification. Privileged SQL can bypass codec admission.
- Original M1 float32 binary hashes remain authoritative. Only explicitly qualified signed-zero differences are allowed; persisted read-back verification stays pending. No real embedding quality is qualified.
- Resource and storage ceilings remain provisional; synthetic compression/payload evidence is not production capacity, memory, latency or throughput qualification.
- Existing unowned 006 artifacts remain preserved, immutable and unadopted. Purge/lifecycle integration is required before production worker enablement.
- Production credentials/pooling, deployment, hosted databases, Windows/container behavior and existing ingestion routes are unqualified by this acceptance. All other documented M1/M2 limitations remain in force.

BE-02.02 and M1 acceptance remain separately recorded in [002-acceptance.md](002-acceptance.md) and [003-m1-acceptance.md](003-m1-acceptance.md). This record changes no historical qualification claim.

## Next authorization

The owner authorizes **M3 design and review documentation only**, documented in [003-m3-worker-security-design.md](003-m3-worker-security-design.md). No M3 runtime implementation, migration execution, role provisioning, worker enablement, M4–M9 implementation, external provider call, frontend contract change, push, merge or deployment is authorized by this acceptance.
