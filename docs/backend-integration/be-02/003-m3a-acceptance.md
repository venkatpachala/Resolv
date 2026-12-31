# BE-02.03 M3-A owner acceptance

Owner acceptance recorded 2026-12-31 against M2 implementation `ee42902c6f418028ace232199e45ed270d14168e` and the separately reviewed [M3-A specification](003-m3a-security-specification.md) / [decisions](003-m3a-decisions.md).

Accepted as architecture/security specification for **local pilot qualification only**, not an implemented security boundary or production readiness. The owner authorizes M3-B in controlled increments: documentation commits and backup; isolated upstream merge preserving accepted history; combined baseline regressions before implementation; additive security migration/verifier and focused tests; prepared PostgreSQL gates and exact provisioning instructions. PostgreSQL provisioning/startup, roles and execution of 008 remain unauthorized until owner action or separate authorization.

Implementation refinements required: explicit INHERIT FALSE / SET TRUE ownership transitions; generation 3 and subsequent controlled rotations; specified issuance isolation and concurrency/stale-snapshot safety; exact registry FK/tombstone purge blockers; separate database-local verification from privileged cluster/HBA attestation. Original reviewed documents/qualification evidence remain unchanged; refinements and actual outcomes are recorded separately in M3-B documentation.

Preserve all accepted implementation SHAs, historical migrations 001–007, existing qualification databases, developer database and owner's untracked diagnostic. Local synchronization is authorized on a new isolated integration branch using a merge commit; no rebase, forced rewrite, push, main merge or deployment. Migration collision/substantive contract conflict requires owner decision.

No worker execution/polling, enqueue/claim/lease/fencing execution, source-payload access, providers/embedding execution, accounting, readiness/finalization, purge implementation, activation, frontend contract change, M3-C or M4–M9 implementation is authorized. Stop after M3-B for owner review before provisioning/PostgreSQL execution or next milestone.
