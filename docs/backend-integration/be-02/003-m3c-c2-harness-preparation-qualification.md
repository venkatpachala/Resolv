# C2 native harness preparation — offline qualification and owner boundary

2027-01-02. **PREPARED, NOT NATIVE-QUALIFIED.** No provisioning/startup, worker
activation, migration, native test, credential creation or privileged install ran.
Branch feat/be-02-m3b-integration. Initial clean HEAD98d03ec is preserved.

## Acceptance and exact source history

- `ba6a532`: [separate owner acceptance](003-m3c-c2-offline-acceptance.md) of original
  corrected C1 at7d54397 and offline C2 adapter f6d4bfe, limited to their prior scope.
- `640be07f9f3d6450cd18f3006a476d23e127ea26`: namespace-local profile admission,
  new-resource-only operator/client harness, complete native inventory capture,
  committed-source capsule exporter, offline tests and prepared N0–N7 module.
- Documentation-only commit containing this report, explicit namespace decision,
  superseding notice and executable owner runbook, identified in the handoff.

No accepted historical migration/security definition, root capsule or qualification
record was rewritten. M3-B databases, credentials, fixtures and original owner
diagnostic remain preserved. New harness/runtime-guard changes are review candidates;
prior offline acceptance does not silently accept or natively qualify them.

## Design decision and exact executable owner instructions

[Namespace-local clients](003-m3c-c2-namespace-decision.md) replace the proposed
host proxy. No host listener/forwarding service or route is needed. The existing
forwarded profile is retained without a default change; the new explicit mode
requires namespace device/inode and host-namespace distinction, checked before
secret resolution or connection creation. Ordinary worker code uses no privileged
catalog or runtime administrator callback. Operator source runs from an immutable
root-owned capsule; clients run as venkat with CapEff/CapPrm zero after setns.

The [owner runbook](003-m3c-c2-native-runbook.md) contains exact commands for read-only
preflight, committed-source export/install, new namespace/PGDATA/start/setup,
interactive passwords, fresh attestation delivery, independent migration/seed,
controlled enablement, complete manual CHECK/index approval, each native stage,
scoped revocation/NOLOGIN/snapshot/stop and retention. **Those mutable commands
remain unauthorized.** No script automatically runs the sequence.

Root-only actions have a fixed phase allowlist, explicit acknowledgement,
root-owned source/hash checks, namespace/path/inode/pin checks and fixed resource
identities. No arbitrary SQL/command/DSN or automatic reset is accepted. Resource
collisions and partial setup stop; no role/password is recreated to obtain a pass.
Worker defaults remain2s/250ms/5s, with no ALTER ROLE SET overrides forbidden by008.
Longer operator timeouts apply only to separately authenticated operator/migration
connections, not server defaults or workers.

## Complete implementation inventory

| Path | Responsibility |
|---|---|
| controlplane/knowledge_processing/worker_security.py | Additive namespace-local exact profile mode; prior forwarded mode remains explicit. |
| db/knowledge_worker_session.py | Unprivileged inode guard before secret/connection use; existing read-only/bounded adapter behavior preserved. |
| evaluation/c2_native_support.py | Bounded duplicate-aware private JSON, receipt/namespace/client-UID/capability/source checks, fresh evidence validation, exact profile reconstruction, native CHECK/index inventory and independent owner engine. |
| evaluation/c2_operator.py | Read-only preflight and future pinned create/start/setup/password/enable/disable/attest/inventory/snapshot/preserve/stop phases. No import-time operation. |
| evaluation/c2_native_client.py | Future explicit owner migration, synthetic fixture seed, manual review/credential capture and tombstone-preserving cleanup; no runtime worker loop. |
| evaluation/prepare_c2_native_capsule.py | Committed file allowlist export + manifest; declared empty generated package init; no sudo/install/download. |
| tests/platform/test_c2_native_harness.py |22 offline tests: profiles, namespace mismatch, transport, privilege drop, collisions, JSON/file handling, approval gate, capsule export and import/collection inertness. |
| tests/platform/test_knowledge_worker_sessions_postgres.py |76 prepared native cases across explicit N0–N7 stages, all skipped in normal runs. |
| Four new documents + superseding notice in original native proposal | Acceptance, transport decision, executable runbook and this qualification record. |

No dependency/lock change, QueuePool, DISCARD ALL reuse, C3 cancellation, worker
polling, provider call, source access, API/frontend/Shopify/policy execution or
M4–M9 change. Namespace/container privileges never reach a worker DB identity.

## Native proof matrix — collected, not executed

| Stage | Cases | Prepared evidence |
|---|---:|---|
| N0 |2| Independent owner/schema verification, exact approved native inventories. |
| N1 |56| A/B x two home DBs x fourteen allowlisted metadata projections, zero adapter commits and explicit rollback. |
| N2 |2| Independent SCRAM, wrong-password reason, Unix HBA rejection, wrong actual OID/generation/tenant scope, forged context, unbound scope, exact42501 forbidden operations and worker short defaults. |
| N3 |2| Native row sentinel, UTF-8/JSON escaping, server oversize sentinel, computed aggregate byte bound and complete result/error semantics. |
| N4 |8| Actual statement timeout, transaction-timeout reason, lock timeout and interruption of only the test-owned TCP socket. |
| N5 |2| Single admission/no overflow, fresh login/backend each read. |
| N6 |2| One-shot NEW a3 revocation, retained tombstone and next transaction denial; no in-flight instantaneous-revocation claim. |
| N7 |2| Actual backend disappearance, no residual worker sessions, inventory preservation, zero commit-attempt counters. |

Enabled execution requires new receipt/pin, source commit, exact namespace, dropped
capabilities, private profile/secret files, reviewed-inventory SHA and fresh separate
administrative attestation (<15min). Wrong/missing evidence fails before connections.
A separate refresh does not regenerate profiles/epochs. N6 refuses replay after
revocation; no cleanup/reactivation is used to rerun it. Driver wrappers measure
real DBAPI commit calls/SQL commit attempts without adding runtime admin callbacks.

The complete inventory captures all fifteen protected relations, native CHECK
expressions/flags and every index's full definition, uniqueness/null semantics,
keys/predicates/expressions/INCLUDE, validity/readiness, operator classes/collations
and storage metadata. Explicit operator review is mandatory; capture is not
approval. Current CHECK/index production-verifier gaps and legacy A/B WITH CHECK
follow-ups remain mandatory at C4/applicable write-authority gates. No historical
DDL or policy is changed to satisfy a future test.

## Actual offline results and limits

| Executed preparation check | Result |
|---|---|
| Focused existing contracts/adapter + new harness | **213 passed in2.78s**:122 prior contracts+69 adapter doubles+22 new offline harness cases. |
| Final full frozen offline regression | **1,787 passed,180 skipped**,11,885 warnings,75.45s. Skips include104 existing gates + all76 new native cases. |
| Native collection only | **76 collected in0.03s**; no fixtures/connections executed. |
| Enabled collection/import audit | Passed in offline test with socket/subprocess effects denied; explicit enable flag did not execute fixtures. |
| Read-only tool/environment preflight | Required executables found; PostgreSQL18.7 reported, vector control present; no proposed namespace/path collision. No capability/provisioning test. |
| Real committed-source export smoke | Hashes of committed640be07 source and generated init verified in PRIVATE staging; existing root-owned operator Python ran -I/-B preflight **as venkat**, no root install or privileged phase. |
| Syntax/lock/environment | Eight Python sources parsed; Bash runbook blocks passed bash -n; uv lock --check --offline passed; frozen environment dry-run126 packages/would make no changes. |

An intermediate offline test run had17 passes/1 failure from a misplaced test-only
index-digest assertion referencing an undefined local. It was moved back into its
intended test without weakening the assertion. That terminal result is retained
as historical activity; no saved raw failure transcript is invented. Subsequent
focused runs passed. An earlier full pass1783/180 preceded four new UID/capability
negative cases; final results above are the current tree.

Native SQL/catalog signatures, HBA parsing, ownership transitions, OS namespace
creation, SCRAM, timeouts and actual backend close remain **unexecuted**. Offline
mocks/static strings and parsed Bash are not proof those actions work on a server.
No actual new cluster pin/OIDs/passwords or approved runtime profile exists yet.
Tool availability does not prove elevated namespace capability. No paid provider,
model download, root operation or existing PostgreSQL connection occurred.

Native commands are isolated per stage and stop on discrepancies; no automatic
repair is authorized. Physical IO may outlast cooperative checks; libpq granularity
and retained statement/cursor snapshots remain limitations to measure. Bootstrap
owns one factory per credential epoch; distributed admission is not qualified.
Production TLS/server identity, poolers, performance and C3 remain excluded.

## Evidence and preservation

The original private67-file M3-B integrity index and frozen source/migration/capsule
hashes are checked separately; no old raw evidence is copied to Git. The owner
baseline diagnostic retains c762f2d5f3f03526017294b8d892653f177d764a70a9a1341097343668e5d636.
Only private preparation logs/source export were generated; no root capsule,
namespace, PGDATA, role, credential or database was installed/created.

| Source | SHA256 |
|---|---|
| `controlplane/knowledge_processing/worker_security.py` | `c967d4e537e9f15b5e61ae263cc9709f16803917e30733470cb55b87713378d4` |
| `db/knowledge_worker_session.py` | `001bbca9d40e08406a60bcf9119cd86b0743af6e3f1742fd966812003cb8c816` |
| `evaluation/c2_native_support.py` | `24a7d6b124dac56e96c36fe665b8ab21c96e24ff4a365dd724d3aead6bc8c870` |
| `evaluation/c2_operator.py` | `8985fb1abca52ab243a089814cebe2fe3e955a810b1bdc849332c54f391d8ed9` |
| `evaluation/c2_native_client.py` | `df32292e877687f7d8810fa9512665cdadc38897f9d1e669ccfb370565a2b9b8` |
| `evaluation/prepare_c2_native_capsule.py` | `035ad1c1f7dc03113ea48bc338aafb39986e7a04db725a61f0fe74625a393338` |
| `tests/platform/test_c2_native_harness.py` | `23a4a44e8b0647a21c1cb07ce6b56f21e3d678a49799257f67820ffc81383dae` |
| `tests/platform/test_knowledge_worker_sessions_postgres.py` | `c7faaed97d5d54ba0685897c2b4a6f0e2a936040e7e674313f6b359e17b1703d` |

Private group: `~/.local/state/resolv-m3c-qualification/resolv-c2-native-prep.vmdB0TvI`; mode0600 files
under0700 directory. Hashes attest local integrity, not independent signatures.

| Private file | Bytes | SHA256 |
|---|---:|---|
| `focused.txt` | 260 | `0ce6bc460af0e3d5a78c3aa19daafa349ad09d42dee47fd26fb3c12056a7d897` |
| `focused-final.txt` | 260 | `dffce3f3abec09c436e1ce237420f0f0438be8c2791f61f3ef18401462b6c08c` |
| `full-offline.txt` | 2301 | `a25bc90230fb7c76c3c40ac3d595230ff9432bc4814c90d538cc93aaef1cef1d` |
| `full-final.txt` | 2301 | `b0d2bff2bf1c1d03850a375f33a423546b71bd68a1dc0beaa4480891bbdb3648` |
| `preflight.json` | 637 | `3b87362d6a8915880058f2062e7f20a8aa62d4a2d3027aa74708e81fa5ff7cfb` |
| `native-collection.txt` | 8549 | `d74e9394ba1214df677169567d0ba6e4a4b322c548be98e64ffff094703e47fd` |
| `export-revision.txt` | 41 | `523281f6b5041adaa3b81cf95bb9a686fe521351d23696c6b323ad4c384a84a5` |

Stop for owner review. No push, main merge, deployment, native execution or further
implementation follows from this prepared harness or this report.
