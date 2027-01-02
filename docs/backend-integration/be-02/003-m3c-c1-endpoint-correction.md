# C1 endpoint/profile correction — separate review record

2027-01-02. Owner review of candidate `5d7da8a` accepted pure-contract scope but
identified a genuine configuration defect: worker credentials use loopback TCP
and SCRAM; Unix sockets are administrative transport and existing HBA rejects
worker socket authentication. No HBA/database/credential/migration change is made.

Target contract version 2 replaces default socket/M3-B endpoint selection with a
required immutable `ReviewedLocalWorkerProfile`. It binds the exact authority
record, cluster pin, home database, tenant, login, role OID, generation and
credential reference/epoch. Target claims must equal that complete association.
The runtime must receive an explicit operator-reviewed allowlist of profiles;
construction alone is no authentication proof and no profile is auto-selected.

The closed C2 candidate is worker TCP 127.0.0.1:55434, SCRAM only, into a separately
isolated cluster whose internal PostgreSQL port is 55433. The old system identifier
7725449361572733740 and ports 55433/55432/5432 as client destinations are rejected.
The new real cluster pin/OIDs/epochs do not exist yet and must come from separately
authorized operator provisioning and observation, never a worker catalog query.
Synthetic unit-test pins are not executable native configuration or approved
provisioning. Worker access cannot fall back to admin sockets, DSNs, environment
selectors or arbitrary options. Admin observation remains a separate future plan.

The isolated cluster must retain internal database names/role prefixes required by
unchanged migration 008; different names or a different internal port cannot pass
its reviewed preflight/helper. Reusing those *names* in a physically separate
cluster is not access to the preserved M3-B DBs. The native resource and attestation
plan must prove isolation before any execution is authorized.

The local transport is trusted through reviewed host/operator authority; a pin in
configuration or a returned server port is not independent cryptographic production
server authentication. No production TLS/pooler claim follows.

Focused regression after correction: **122 passed in 1.51s**. This includes exact
profile association, wrong role/epoch/authority, socket/host/port rejection,
preserved-cluster exclusion and absence of default selection. No database opened.
A pure local libpq parse accepted require_auth=scram-sha-256; this is option syntax
only, not successful SCRAM authentication. Existing M1 fingerprints are unchanged.

The original C1 qualification and code remain in Git history. This is a reviewed
correction, not relabeling its 107 cases as a native result. Configuration shapes
are internal and have no existing web/job/API consumers.
