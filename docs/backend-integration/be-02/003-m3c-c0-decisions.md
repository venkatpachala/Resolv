# M3-C C0 — owner architecture approval and C1-only authorization

Owner decision recorded 2027-01-01 after formal M3-B acceptance. This is separate
from [M3-B acceptance](003-m3b-owner-acceptance.md) and the
[new combined synchronization evidence](003-m3c-main-sync-qualification.md).

The owner approved the [M3-C architecture](003-m3c-session-design-review.md) with
these controlling decisions:

- Start with NullPool and bounded single admission. QueuePool belongs only to C3,
  one connection/zero overflow per immutable credential epoch.
- Operator authority supplies tenant, login, home DB, expected role identity and
  generation. Caller processing input and ambient web identity confer no authority.
- Secret values stay outside DTOs, manifests, logs and exception messages.
- C2 must freshly authenticate scope for every read transaction, use READ COMMITTED
  READ ONLY and transaction-local tenant context, and implement no hidden retry.
- Metadata results must be detached/immutable, with row/byte bounds enforced during
  retrieval, not after an unlimited fetch. Incomplete/oversized results are errors.
- DISCARD ALL remains a candidate requiring native qualification. Unknown reset
  state requires physical discard; late cancellation must not reach another checkout.
- Review CHECK-expression, index-definition and legacy RLS follow-ups before C2.
  Resolve applicable security gaps before C4 without modifying accepted historical
  migrations. This approval neither fixes nor waives those follow-ups.
- New isolated native resources need separate approval; terminal M3-B fixtures,
  bindings, credentials and databases must remain unchanged.
- Production TLS, external poolers and production performance remain excluded.

## Authorized sequence and actual gate

The owner authorized publishing only the accepted sixteen-commit M3-B history,
then a normal local merge of reviewed main, followed by combined frozen offline,
focused API and browser qualification. The
[synchronization record](003-m3c-main-sync-qualification.md) records successful
publication and the passing combined gate before C1 code was written.

Only C1 pure contracts, protocols, safe error rules, immutable configuration,
resource limits and offline tests are authorized. No C2 connection/transaction
admission, pools, worker execution, registry mutation, source access, provider call,
migration, grant change or C4/M4–M9 implementation is authorized.

M3-C implementation commits remain local for owner review. No push of these
unreviewed commits, merge into main, deployment or PostgreSQL qualification rerun
is authorized. C1 passing tests are not owner acceptance of C1 or qualification
of authentication, persistence, pooling, cancellation or live resource limits.
