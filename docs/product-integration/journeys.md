# Browser acceptance journeys

The pinned merged plan supplies the 15 E identifiers and stage groups. It does not contain the original 15 detailed acceptance scripts. This table makes each planned journey runnable from the available 69-feature list, 50-workflow checklist and V3 screens. These are foundation mappings for owner review. API-only steps and compatibility-page coverage do not qualify a V3 workflow. The original 50 workflow labels and statuses are preserved in the [source checklist](source/workflow-checklist.md).

| ID | Required browser journey | Features / source workflows | Foundation status |
|---|---|---|---|
| E01 | Register, rejected duplicate, login, reset, revoke and expire in separate contexts | M01–M07, X05 / A1–A5, F4 | V3 pending signup, OTP paste, resend, duplicate, login, lockout, expiry, captured recovery and password change pass in Chromium. Restricted-role OTP, concurrent reset and session revocation pass in PostgreSQL. Google provider doubles pass. Real consent and inbox receipt remain pending |
| E02 | Use a separate storefront, open widget, return after refresh, expire and reopen | S01–S03 / S1.1, S1.6 | Source S01–S05 baseline passed. Canonical V3 widget pending |
| E03 | Ask policy question, follow up, check cited source, render abstention and buffered responses | S03–S06, X01 / S1.1, S1.3 | Compatibility cited answer and persisted history passed. V3 pending |
| E04 | Submit handoff, claim, reply from merchant, receive in shopper and resolve | S07–S08, M16–M22 / C2–C5, S1.2 | Canonical HTTP handoff/reply passed in browser contexts. V3 screens pending |
| E05 | Save profile and resume onboarding, import three sources, confirm policy, restore version | M09–M10, M13, M23–M30 / B1, B2, B5, D1–D6 | Section 2 profile/resume and Section 3 actual V3 draft review, text/PDF/synthetic-page import, explicit publication, stale editing, history, restore/delete/undo and tenant denial passed locally. Restricted PostgreSQL cross-process CAS/dedup and rollback passed. Semantic coverage, unanswered curation and live website/model quality remain unqualified |
| E06 | Run TEST follow-up and reset, accept Test, skip/detect install, activate without financial access | M11–M14, M31, M33 / B3, B4, E1, E2 | Canonical Test acceptance and activation ran. V3 experience, detection and restart pending |
| E07 | Check dashboard/settings, rotate test key, pause merchant, enforce ops pause | M15, M32, M38–M40, O04 / C1, F1, F5, G1, O3.2, O3.3 | One-time compatibility key reveal and Section 2 V3 home, Brand & widget and preview passed. Full dashboard and pause qualification remain in Batch 8 |
| E08 | Ops sign in, review brand and order-check request while merchant is denied | M34, O01–O05 / E3, O1.1–O4.1 | Canonical security and decision regressions pass. Ops V3 browser pending |
| E09 | Connect synthetic providers, order verification and evidence, no financial effect | M35–M37, S09–S12 / F2, F3, S1.4, S1.5 | Pending provider mocks and V3 screens |
| E10 | Cover widget busy, offline, rate-limit, timeout, pause and duplicate retry states | S05, X01–X02 / S1.3 | Source baseline passed. V3 integration states pending |
| E11 | Parallel merchant ownership and replay, shopper isolation and reload | M18–M22, S08 / C2–C5 | Backend regressions included in suite. V3 multi-context browser and fresh PostgreSQL pending |
| E12 | Test phone/desktop, keyboard/focus, live announcements and reduced motion | X04, X07 / G2, S1.6 | V3 desktop/mobile landing, verification and auth keyboard/dialog smoke pass. App-wide accessibility pending |
| E13 | Inspect documentation, auth and privacy boundaries, safe telemetry and packaged assets | M07, X05–X08 / A4, G2 | Foundation packaged and scanned. Full product release gate pending |
| E14 | Restart worker, recover lease, inspect delivery/retry, review ops intake and traces | X03, O06–O09 / O4.2–O7.1 | Full product worker/ops journey pending |
| E15 | Re-run acceptance matrix against migration-first release, PostgreSQL and native Windows | X04–X08, O08 / O6.1 | Local baseline complete. Remote matrix, container and final product qualification pending |


## Section 3 qualification scope

The five-test Chromium run includes the canonical merchant/shopper regression, two onboarding tests, the new knowledge lifecycle workflow and the authentication suite. Authentication's deliberate source-limit exhaustion runs last. The source-category inventory is descriptive; it does not mark semantic topics as safely covered. Website content uses a deterministic transport in the disposable fixture. See [Batch 3 report](batch3/qualification-report.md) and [manual acceptance](batch3/manual-acceptance-checklist.md). No Section 4 implementation or publication is included.
