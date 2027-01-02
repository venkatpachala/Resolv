# C2 qualification transport — namespace-local client decision

2027-01-02. Explicit successor to the prior host55434 forwarding proposal.

Selected: PostgreSQL AND qualification clients run inside the new resolv_c2 network
namespace. Only loopback is enabled. There is no veth, host listener or forwarding
process. Root enters the namespace, then runuser drops to venkat for migration,
bootstrap and worker tests; client CapEff/CapPrm must both be zero. Operator DB
inspection runs separately as postgres with the root-owned capsule.

This is simpler and lower privilege than a root-owned host proxy: it removes the
forwarder process, extra endpoint, listener lifecycle and forwarding/PID proof.
Migration008's internal server port55433, home names and role prefixes remain
unchanged in separate PGDATA. The existing host namespace's resources are not
reachable through the new loopback endpoint.

The endpoint change is **explicit and additive**, not a silent default update:
ReviewedLocalWorkerProfile retains the accepted forwarded TCP mode on55434. The
new namespace-loopback-tcp-scram mode requires explicit port55433, fixed namespace
name, exact namespace device/inode AND independently recorded host namespace
identity; they must differ. Missing/forged namespace evidence denies before secret
resolution or driver calls. No arbitrary host/socket/DSN/options are admitted.

The worker uses only unprivileged namespace filesystem metadata; it neither reads
root PID1 namespace links (which may be inaccessible) nor privileged PostgreSQL
control catalogs. Runtime has no administrator callback. The operator receipt
supplies the new exact cluster pin; this is trusted local bootstrap, not production
TLS/server authentication. Accepted forwarded mode remains explicitly selectable
by trusted bootstrap but is **forbidden by the new native harness**.

Historical proposal and qualification records remain in Git; the old proxy plan
is superseded for native execution. Native provisioning/execution remains pending
owner authorization. The [executable runbook](003-m3c-c2-native-runbook.md) is the
sole new proposed route; never reuse the old M3-B operator launcher/stage gates.
