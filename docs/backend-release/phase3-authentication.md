# Phase 3 authentication

| Credential | Principal / derivation | Permitted category | Explicit exclusions |
|---|---|---|---|
| None | Anonymous | Login/signup/recovery, safe widget config/session issuance, public content/health | Staff, customer-owned history, ops |
| d2c_owner cookie | Persisted owner ID -> account tenant | Owner browser; merchant desk/knowledge and authorized legacy routes | Global ops; arbitrary client tenant selection |
| d2c_ops cookie | Separate persisted ops domain, configured OPS_USER | Operations-only review/pause/session routes | Tenant supervisor credential is not interchangeable |
| Authorization: Bearer tenant key | Hashed key -> tenant, role, test/live mode | Widget transport or supervisor staff routes according to role | Widget cannot invoke staff/sandbox promotion/provider metadata; no ops |
| Authorization: Session opaque value | Persisted customer capability -> tenant/customer_ref | Own shopper conversation/session/challenge/evidence submission | Other customers, merchant private evidence download, staff/ops |
| d2c_session cookie | Same customer capability, browser origin controls | Authorized shopper transports | Does not verify orders or grant merchant authority |
| Test widget key | Server assigns TEST provenance and mock tools | Test entry points only under existing compatibility contract | Cannot request live provenance or external effects |
| Runtime / migration DB roles | Separate private configuration | Service queries / ordered DDL respectively | Never exposed as an HTTP role or to frontend |

Authentication proves a credential; tenant membership and resource ownership are separate predicates. Customer order verification is separate persisted backend state. Graph output and claimed email/order numbers cannot establish verification.

Owner passwords: `identity/accounts.py:19`. New hashes use versioned `pbkdf2$600000$salt$digest`; legacy 120k format remains verifiable. Signup creates tenant/key/account transactionally; duplicate insertion rolls back. Unknown users take a dummy password verification path. Shared OPS_PASSWORD owner fallback was removed. Ops uses configured OPS_USER/OPS_PASSWORD and persistent domain-separated sessions; no new multi-user ops account-management claim.

Credential precedence: route family first (`security/principals.py:7`); staff uses existing `controlplane/http.py` resolution; owner-only and ops routes reject an Authorization header rather than accepting mixed-domain authority. Widget-origin requests strip owner/ops cookies before tenant discovery. Do not send mixed credentials. Each route and source location is enumerated in phase3-route-inventory.json and phase3-rbac-matrix.md.

New API-key issuance/reveal uses encrypted vault storage and a ten-minute one-time reveal window. Rotation serializes on the tenant and revokes prior keys of the relevant class. This intentionally breaks repeated plaintext reveal behavior. Historical pre-existing plaintext reveal data is not silently erased or reclassified. Keys remain manually rotated long-lived credentials; no automatic lifetime or complete team lifecycle is claimed.


Scope: local synthetic qualification only. Phase3 hosted migration/grants and frontend integration have NOT been executed. Financial/provider/SMTP execution remains disabled.
