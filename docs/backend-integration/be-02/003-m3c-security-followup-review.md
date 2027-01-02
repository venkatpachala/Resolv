# M3-B follow-up review before metadata-only C2

2027-01-02. Source-only security review; no database queries, policies, grants or
historical migration edits. Applies only to preparation of read-only metadata C2.

| Finding and exact current check | C2 classification | Required later gate |
|---|---|---|
| Registry CHECK inventory: verify_registry_check_inventory verifies ck_kwb_1..9 names, plus validation status, but not exact native CHECK expression identity. Guard/helper definitions, native columns/FKs, uniqueness and role permissions are separately verified. | Does not block offline adapter work. Metadata admission may proceed only on newly approved native resources with separately captured/reviewed exact CHECK definitions; current verifier alone is not that attestation. Any changed constraint is an execution stop. Workers have no registry DML. | Exact native CHECK-expression manifest and rollback tamper qualification before C4; required before any new write/lifecycle authority. Do not edit 008. |
| Index coverage: registry tenant/state index checks name/columns/nonunique; 007 partial unique checks look for state words and named columns. Complete predicates, operator classes, expressions, included columns, validity/readiness and additional indexes are not exhaustively compared. | Does not block offline work. Missing/changed uniqueness can undermine lifecycle integrity or yield duplicate scope; C2 rejects zero/multiple/mismatching scope. New native preflight must capture and review the complete index inventory, not infer it from old passes. | Strict native manifest/tamper tests before C4; stronger uniqueness review before any write authority. Unexpected expression/function/permission-bearing index drift blocks native execution. |
| Four legacy policies: guarded USING A; WITH CHECK B is tenant equality without the explicit missing-context guard. Ten newer tables use A/A. verify_policies explicitly preserves those families. | Read-only SELECT uses USING A plus restrictive worker binding, not WITH CHECK. No DML is exposed by C2. Therefore this distinction is not a blocker for metadata-only C2 under independently verified effective read-only privileges. | Separate canonical application/write-authority review of missing/empty/forged GUC and INSERT/UPDATE behavior before expanding writes or C4 acceptance. Any policy change needs an additive reviewed migration; never rewrite historical definitions. |

These are incomplete drift-detection coverage, not demonstrated new SQL injection
or tenant-read bypasses. They remain real review obligations and are not waived by
M3-B acceptance. Assumptions are trusted operator provisioning, exact source/schema
review, immutable helper/guard definitions, independent per-login authentication,
no worker owner/admin/DDL membership and unchanged restrictive RLS/allowlist.
A privileged malicious schema owner is not neutralized by a runtime facade.

C2 independently checks current/session login, own role OID/flags, home database,
transaction mode and fresh exact scope, sets only transaction-local tenant context
and selects the existing allowlist with a parameterized tenant predicate. It has
no worker DML or privileged operator callback. This limits metadata exposure; it
cannot prove all future registry lifecycle semantics or harden unrelated app DML.

No new verifier hardening is implemented here. Native qualification must first
approve an isolated resource/profile and operator evidence contract, including
manual complete CHECK/index review or separately authorized verifier additions.
C4 security acceptance and any later write authority are blocked until the applicable
follow-ups are resolved and independently qualified. No automatic remediation.
