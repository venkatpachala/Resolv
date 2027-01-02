# M3-B owner acceptance — DRAFT FOR REVIEW

Historical draft preserved unchanged below. The subsequent explicit owner decision
is recorded separately in [final owner acceptance](003-m3b-owner-acceptance.md).

**Status: NOT ACCEPTED. Owner approval pending.** Prepared 2027-01-01.
No approval, signature or acceptance date is inferred from successful stage logs.

Candidate implementation: `3140a5f73f292be0f3b2402e6f0846386d835468`,
`feat/be-02-m3b-integration`.

## Proposed scope of acceptance

Local PostgreSQL pilot database security infrastructure only: migration 008,
protected immutable tenant/login binding registry, helper-owner separation,
metadata-only column grants and restrictive RLS, native schema verification,
operator attestation, staged migration/upgrade/security/lifecycle/tamper evidence.

The owner reports all planned stages passed. The
[closure report](003-m3b-final-qualification.md) and
[derived evidence index](003-m3b-closure-evidence-index.json) distinguish:

- 81 distinct current cases with saved successful log identities.
- One additional owner-reported fresh-migration case without an available raw
  transcript; no rerun is requested to fill that provenance gap.
- One original upgrade case superseded by the successful guarded resumption.
- Repeated attestation/post-revocation/tamper runs, not additional unique cases.
- The post-revocation A1 visibility case intentionally deselected, not a pass.
- Latest offline suite: 1,556 passed / 104 gated skips at the candidate revision.

## Decisions required before recording acceptance

- [ ] Review scope and exact evidence reconciliation, including transcript gap.
- [x] Owner authorized the final-state plan; execution passed on both databases.
- [ ] Review the [completed final-state results](003-m3b-final-state-results.md).
- [ ] Review preserved CHECK-expression/index drift and legacy WITH CHECK follow-ups.
- [ ] Retain snapshot-bounded revocation, credential scaling, metadata exposure,
  purge incompatibility and other limitations from the closure report.
- [ ] Confirm that M3-C design approval and implementation authorization are separate.

## Exclusions that remain after any future acceptance

No production readiness, hosted DB deployment, high availability, pooler or
production TLS qualification. No production session manager, worker loop, payload
access, provider/embedding execution, claims/leases/fences, accounting,
finalization/readiness, serving activation, purge implementation, Shopify,
financial execution or frontend work. No M4–M9 authorization.

Do not delete/reset databases, reactivate identities, remove tombstones or
discard earlier failure records to obtain a cleaner checkpoint. Existing
qualifications remain version-specific and private raw evidence stays outside Git.

## Approval fields — deliberately unfilled

- Owner decision: **pending**.
- Acceptance date: **pending**.
- Accepted implementation SHA: **pending owner confirmation**.
- Final-state verification decision/result: **owner authorized; execution PASSED
  on both pilot databases, 2027-01-01; final acceptance review pending**.
- Explicit retained conditions/follow-up owners: **pending**.
- M3-C implementation authorization: **not granted by this record**.

Only a subsequent explicit owner decision may turn this draft into an acceptance
record. A local documentation commit, successful logs or completion of the design
proposal does not constitute approval.
