# Batch 1B merchant identity

The implementation starts from published `cec8b51ff2dd55c02a81dadecf593db012b87b37` on `feat/product-integration`. Local and upstream heads matched and the worktree was clean. The baseline reproduced 444 Python tests, ten isolated release scenarios with zero unauthorized effects, restricted-role PostgreSQL Phase 2 and Phase 3 checks, and 40 Phase 4B checks on disposable PostgreSQL 18.7. All three historical hosted workflows reported success on the same commit, with twelve qualification jobs and deployment skipped.

Batch 1B retains the canonical gateway, persistent owner sessions, V3 presentation and Phase 1–4B authorization. Registration moves from immediate tenant creation to a browser-bound pending challenge. Verification is the sole public password-signup path to tenant creation and key eligibility. Existing owners retain their password login and show an explicit legacy verification status. Federated authentication uses an immutable provider subject and the same persisted owner session. Matching email strings cannot link accounts.

A forward revision adds the pre-authentication records and preserves 001–004. Transactional mail shares the existing encrypted outbox. Mail and Google transports require explicit configuration. The local fixture captures synthetic mail for deterministic browser tests. Hosted migrations, provider credentials, real delivery, pushes and deployments require owner approval.

- [Authentication architecture](authentication-architecture.md)
- [Email ownership verification](email-verification.md)
- [Transactional email](email-delivery.md)
- [Google OIDC](google-oauth.md)
- [Database migration and hosted proposal](database-migration.md)
- [HTTP contracts and OpenAPI](api-contracts.md)
- [Security qualification](security-qualification.md)
- [V3 integration](frontend-integration.md)
- [Linux and Windows developer setup](developer-setup.md)
- [Manual acceptance and owner approvals](manual-acceptance-checklist.md)
- [Qualification results](qualification-report.md)
- [Changed-file inventory](changed-files.txt)
