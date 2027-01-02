# C2 stopped-cluster traversal correction

2027-01-02. **Prepared for owner review; live repair and startup are not executed.**
Implementation: `c9e36454cd4c5b8deb13ac052e0d598327905499`.
This report supplements, rather than replaces, the original provisioning evidence.

## Failure and demonstrated cause

The owner reported PostgreSQL startup failing with:

```text
FATAL: could not open lock file "/run/resolv-c2/socket/.s.PGSQL.55433.lock": Permission denied
```

The reviewed creator called `Path.mkdir(mode=0o755)` for the control and socket
directories. That argument is filtered by the process umask. An offline regression
reproduces mode `0700` under umask `0077`. The original creation-process umask was
not recorded; the precise historical value is therefore not independently proven.
The demonstrated cause of the current failure is the root-owned `0700` parent:
postgres cannot traverse it, despite owning the child socket directory. The same
parent prevents venkat from reading the receipt or reaching the peer socket.

Read-only filesystem inspection found these basic ACLs and no default ACLs:

| Path | Owner | Mode | Device / inode |
| --- | --- | --- | --- |
| `/run/resolv-c2` | root:root | 0700 | 87 / 3237 |
| `/run/resolv-c2/socket` | postgres:postgres | 0700 | 87 / 3238 |
| `/run/resolv-c2/receipt.json` | root:root | 0444 | 87 / 3242 |
| `/run/resolv-c2/evidence` | postgres:postgres | 0700 | 87 / 3239 |
| `/var/lib/postgresql/resolv_c2_qualification` | postgres:postgres | 0700 | 2096 / 2592010 |

Both independently executed OS-identity probes reported no read/write/traverse
access to control, socket or receipt before correction. These are filesystem
observations, not PostgreSQL authentication evidence.

The preserved receipt identifies namespace inode `4026532222` on device `4`,
cluster `7726123599513313618`, and creation source
`cc3ba8ed854b7eee1336ff6402a86e82588e60bd`. Its SHA256 is
`1bfd868857d97eed4d3092d38fbb8711e89d92ed65103e8e049a813a9e0a2320`.
The failed startup does not authorize recreation, reinitialization or setup retry.

## Exact proposed access

Only three access ACLs change; no directory default ACL is introduced.

| Inode | Owner rights | Named postgres | Named venkat | Owning group / other | Mask |
| --- | --- | --- | --- | --- | --- |
| control | root rwx | --x | --x | --- / --- | --x |
| socket | postgres rwx | owner entry | --x | --- / --- | --x |
| receipt | root r-- | r-- | r-- | --- / --- | r-- |

Mode summaries become `0710`, `0710`, `0440` respectively. With POSIX ACLs,
the group mode bits display the ACL **mask**, not a grant to the owning group.
Neither named user may list or write the control directory. Venkat may traverse
but not list/write the socket directory. Postgres retains its owner access there.
Neither may modify the receipt. Evidence and PGDATA stay private `0700`, with no
new ACLs. Root retains administrative authority. Existing receipt checks reject
group/other write bits and accept `0440` without any guard change.

`getfacl`/`setfacl` executables are absent; `libacl.so.1` is available and was
tested successfully. The helper uses its typed fd-based APIs, so no package
installation or broad chmod fallback is required. Unsupported ACLs fail closed.

## Implementation and failure handling

- `evaluation/c2_control_access.py`: fixed-path inspect/repair/verify utility;
  immutable capsule guard; exact receipt digest/source/pin and namespace/PGDATA
  inode checks; owner/type/no-symlink checks; empty default ACL checks; exact
  prior ACL allowlist; fd-based ACL application and read-back; receipt byte,
  inode, owner and mtime preservation; independent postgres/venkat access probes.
- `evaluation/c2_operator.py`: future *new-resource* creation uses explicit
  private `0700` modes on newly created inodes and applies the same ACL policy
  before returning. It no longer depends on inherited umask for traversal.
- `evaluation/prepare_c2_native_capsule.py`: new exports include the helper.
- `tests/platform/test_c2_control_access.py` and the existing harness regression:
  mode/ACL, receipt guard, unexpected ACL rejection and identity access coverage.

Repair has an explicit acknowledgement and no startup, SQL, migration, credential,
HBA or cleanup action. It validates all input paths before changing any ACL.
Three ACL changes are not a filesystem transaction: a partial failure reports
the applied paths and stops, without automatic retry or restoring over concurrent
administrator changes. Pause other operators; preserve failure output for review.
No recursive chmod or permission changes to home, repositories or Python occur.

## Actual qualification

- Focused ACL/harness/contract/adapter tests: **230 passed in 1.81s**.
- Full frozen offline Python suite: **1,804 passed, 180 gated skips in 55.88s**.
- Native module collection: **76 tests collected in 0.02s**, none executed.
- Disposable root-owned fixture on the same `/run` filesystem: exact named ACLs
  applied and verified as postgres and venkat. Both read the fixture receipt
  without write access; postgres could write the fixture socket directory;
  venkat could only traverse it and could not access fixture evidence/PGDATA.
  Receipt inode/bytes remained equal. Only that newly created fixture was removed.
- Syntax and whitespace checks passed. No live repair, startup, SQL, migrations,
  N0–N7 tests or other native PostgreSQL execution occurred.

Private logs are retained under
`~/.local/state/resolv-m3c-qualification/c2-access-correction.6kgs3zg0/`:
`focused-final.txt`, `full-offline.txt`, `dual-identity-fixture.json`.
Raw evidence remains outside Git. This fixture exercise proves local ACL behavior,
not successful PostgreSQL startup, peer/SCRAM authentication or C2 acceptance.

Evidence SHA256:

| File | SHA256 |
| --- | --- |
| focused-final.txt | cb981de4b374f6c41fb88afdbe8af828536b07a9676777086c3eae6d67535a4f |
| full-offline.txt | f9ba6d3b2f856057e42748f735200800f1ffd77969ac9dfd302835d3e275f6f7 |
| dual-identity-fixture.json | 8a8d7f1a9b74c6abcc305fda03259d48f7456550f531bd75c6a3cda9de92d828 |

Reproduce the offline checks, with all native gates unset:

```bash
cd /home/venkat/projects/D2C-be02-m3b
env -i HOME=/home/venkat PATH=/home/venkat/.local/bin:/usr/local/bin:/usr/bin:/bin \
  UV_PROJECT_ENVIRONMENT=/home/venkat/projects/D2C-backend-integration/.venv \
  PYTHON_DOTENV_DISABLED=1 uv run --frozen --offline --no-sync python -m pytest \
  tests/platform/test_c2_control_access.py tests/platform/test_c2_native_harness.py \
  tests/platform/test_knowledge_worker_session_contracts.py \
  tests/platform/test_knowledge_worker_sessions.py -q --disable-warnings
env -i HOME=/home/venkat PATH=/home/venkat/.local/bin:/usr/local/bin:/usr/bin:/bin \
  UV_PROJECT_ENVIRONMENT=/home/venkat/projects/D2C-backend-integration/.venv \
  PYTHON_DOTENV_DISABLED=1 uv run --frozen --offline --no-sync python -m pytest \
  tests -q --disable-warnings
```

Preservation audit: all 12 frozen migration/security source hashes, all 67 indexed
historical private-evidence hashes, the owner's baseline diagnostic hash and all
six installed creation-capsule source hashes remain unchanged.

## Capsule and client compatibility

Never edit the installed `cc3ba8e` capsule, its manifest or the receipt. Install
a separate immutable repair capsule from the reviewed correction commit. Its
filesystem helper checks the **original** receipt source/digest, without replacing
them. The existing operator's receipt mode guard accepts the repaired ACL mode.
Existing HBA, migrations 001–008, security definitions and operator attestation
contract remain unchanged.

The original client independently requires a clean checkout whose HEAD equals
the receipt's creation source. A correction checkout must not masquerade as that
source. Later client operations should use a separate clean detached checkout of
`cc3ba8e`, reusing the existing Python environment; do not relax its source guard
or rewrite the receipt. That preparation and subsequent startup/setup are outside
this correction execution block.

See [exact owner repair commands](003-m3c-c2-control-access-owner-commands.md).
Stop after access verification for owner review. Native server behavior remains
unqualified; the namespace, PGDATA, receipt and existing host clusters are preserved.
