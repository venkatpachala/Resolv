# M3-B operator attestation: isolated execution outside the private home

Scope: resolve the owner-reported collector launch failure at reviewed commit `1ca44afbb1769661addc1c4f7de0557d80581d89`. The owner reports dedicated cluster `resolv_be02_m3`, PostgreSQL 18.7/pgvector 0.8.1, port 55433, system identifier **7725449361572733740**, already provisioned. Do not repeat cluster/database/role creation. No migration 008 execution or qualification stage is authorized by this procedure.

## Diagnosis

Inspection found:

- `/home/venkat` is `venkat:venkat`, mode **0750**. OS user `postgres` (uid 102, group postgres/ssl-cert) is not in group venkat and cannot traverse it.
- `.venv/bin/python` is a symlink to `/home/venkat/.local/share/uv/python/cpython-3.12-linux-x86_64-gnu/bin/python3.12`, ultimately Python **3.12.16** under the same private home. The interpreter executable is 0755, but its ancestor is inaccessible.
- `PYTHONPATH=/home/venkat/projects/D2C-be02-m3b` cannot solve that traversal failure; source imports are inaccessible too. Copying only the interpreter/symlink is insufficient because its runtime/stdlib and venv base remain under that home.
- The globally traversable `/usr/bin/python3` is **3.14.4**. Its system environment has no SQLAlchemy/psycopg2, so simply changing the command to system Python would produce missing-dependency failures.

No chmod/ACL/group membership change to the home, checkout or existing venv is appropriate. Do not use `sudo -E`, run the collector as venkat with privileged DB grants, or install packages globally to work around it.

## Minimal operator capsule

PR 40 correction: the export pin now includes the `lo_creat` denial manifest.
The collector implementation and owner-supplied cluster pin are unchanged.
Prior 1ca44af evidence below records the original launcher qualification; it
does not qualify the corrective export or live PostgreSQL execution. Create a
new capsule path for the corrective revision; preserve existing capsules. CI
requires full Git history to export the immutable blobs and lockfile.

`evaluation/prepare_m3b_attestor.py` exports exactly three immutable Git blobs from corrective revision **4b4074a**, not an arbitrary current working tree: `db/__init__.py`, `db/knowledge_worker_security.py`, `db/knowledge_worker_attestation.py`. It exports reviewed-lock wheel hashes for only SQLAlchemy 2.0.51, psycopg2-binary 2.9.12, greenlet 3.5.3 and typing-extensions 4.16.0, plus a manifest, checksums and an isolated runner. No migration, application model/session, worker/test client, credential or `.env` file is copied.

The owner installs this public-code snapshot into a new **root-owned, non-worker-writable** directory under `/opt`, with a dedicated venv made using the accessible system interpreter and `--copies`. Install only locked binary wheels; download them unprivileged, then install offline into this venv as root. This avoids executing a user-writable source tree or a user-home interpreter as postgres. Python `-I` ignores PYTHONPATH, user-site and the caller's working directory; the runner adds only its own verified root-owned `src` directory. It refuses non-isolated invocation or source/dependency mismatches.

The collector's exact SQL, port/database/socket, identity/pin checks, bounded operator timeouts, report schema and freshness contract are unchanged. Python 3.14 import compatibility is a separate operator-environment check; this is not a change to the application's Python 3.12 environment. Source and dependency provenance are recorded in the capsule manifest.

### 1. Prepare privately as venkat — no sudo or PostgreSQL operation

Run from the owner's existing interactive WSL Bash terminal. The four small dependency downloads contain no models. `env -i` keeps the downloader independent of exported worker credentials and pip/Python overrides.

```bash
set -euo pipefail
set +x
cd /home/venkat/projects/D2C-be02-m3b
OP_REVIEWED=4b4074af512483c3727328fee96232b6400bcb1d
OP_STAGE=$(mktemp -d /tmp/resolv-m3b-attestor.XXXXXXXX)
/usr/bin/python3 evaluation/prepare_m3b_attestor.py --output "$OP_STAGE/bundle"
env -i PATH=/usr/bin:/bin LANG=C.UTF-8 /usr/bin/python3 -m venv "$OP_STAGE/downloader"
env -i PATH=/usr/bin:/bin LANG=C.UTF-8 \
  "$OP_STAGE/downloader/bin/python" -I -m pip download \
  --disable-pip-version-check --no-cache-dir --only-binary=:all: --no-deps --require-hashes \
  --dest "$OP_STAGE/wheels" -r "$OP_STAGE/bundle/requirements.txt"
```

If a compatible locked wheel is unavailable, stop. Do not relax hashes, install an sdist/compiler toolchain or substitute package versions silently. The staging directory is private, contains no worker passwords and is not an operator execution location.

### 2. Install a fresh, root-owned capsule — filesystem operations only

These commands are limited to the new versioned `/opt` directory. Refuse an existing destination; inspect/reuse a previously verified capsule rather than overwrite it. No existing home/checkout/venv permissions are changed.

```bash
OP_ROOT="/opt/resolv-m3b-attestor-$OP_REVIEWED"
sudo test ! -e "$OP_ROOT"
sudo test ! -L "$OP_ROOT"
sudo install -d -o root -g root -m 0755 \
  "$OP_ROOT" "$OP_ROOT/src" "$OP_ROOT/src/db" "$OP_ROOT/wheels"
sudo install -o root -g root -m 0644 \
  "$OP_STAGE/bundle/requirements.txt" "$OP_STAGE/bundle/manifest.json" \
  "$OP_STAGE/bundle/SHA256SUMS" "$OP_STAGE/bundle/run_attestation.py" "$OP_ROOT/"
sudo install -o root -g root -m 0644 "$OP_STAGE/bundle/src/db/"*.py "$OP_ROOT/src/db/"
sudo install -o root -g root -m 0644 "$OP_STAGE/wheels/"*.whl "$OP_ROOT/wheels/"
(cd "$OP_ROOT" && /usr/bin/sha256sum -c SHA256SUMS)
sudo /bin/sh -c 'umask 022; exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=C.UTF-8 /usr/bin/python3 -m venv --copies "$1/venv"' _ "$OP_ROOT"
sudo /bin/sh -c 'umask 022; root=$1; exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=C.UTF-8 "$root/venv/bin/python" -I -m pip install --disable-pip-version-check --no-cache-dir --no-index --find-links "$root/wheels" --only-binary=:all: --no-deps --require-hashes -r "$root/requirements.txt"' _ "$OP_ROOT"
namei -l "$OP_ROOT/venv/bin/python"
sudo -u postgres /bin/sh -c 'cd /; exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=C.UTF-8 "$1/venv/bin/python" -I "$1/run_attestation.py" --check-imports' _ "$OP_ROOT"
```

The last command opens **no database connection**. It verifies all staged file digests, dependency versions and imports under the actual postgres OS identity. Stop if any component remains inaccessible or user-writable; do not broaden unrelated permissions. Root installs only public, hash-pinned package/code files, never worker credentials. No privileged network package download is needed.

### 3. Generate fresh read-only attestation and hand it to venkat

Use the owner-supplied pin literally. Do not derive a new pin from an unexpected server. The collector independently checks postgres current/session user, postgres database, port 55433 and this system identifier before collecting metadata.

```bash
export M3B_CLUSTER_ID=7725449361572733740
OP_UID=$(id -u)
OP_GID=$(id -g)
OP_EVIDENCE=$(sudo mktemp -d /var/tmp/resolv-m3b-evidence.XXXXXXXX)
sudo chmod 0711 "$OP_EVIDENCE"
sudo install -d -o postgres -g postgres -m 0700 "$OP_EVIDENCE/operator"
sudo -u postgres /bin/sh -c 'cd /; umask 077; root=$1; pin=$2; output=$3; exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=C.UTF-8 "$root/venv/bin/python" -I "$root/run_attestation.py" --expected-system-identifier "$pin" --output "$output"' \
  _ "$OP_ROOT" "$M3B_CLUSTER_ID" "$OP_EVIDENCE/operator/report.json"
# Execute only after the collector above exits successfully.
sudo install -o "$OP_UID" -g "$OP_GID" -m 0600 \
  "$OP_EVIDENCE/operator/report.json" "$OP_EVIDENCE/report.json"
export M3B_CLUSTER_ATTESTATION="$OP_EVIDENCE/report.json"
M3_PY=/home/venkat/projects/D2C-backend-integration/.venv/bin/python
"$M3_PY" - <<'PY'
import json, os
from pathlib import Path
from db.knowledge_worker_attestation import validate_attestation
report = json.loads(Path(os.environ['M3B_CLUSTER_ATTESTATION']).read_text())
validate_attestation(report, expected_system_identifier=os.environ['M3B_CLUSTER_ID'])
print('Fresh pinned operator attestation validated; migration 008 has not been invoked')
PY
```

The new parent directory is root-owned/traversable; the operator subdirectory is postgres-only. The handed-off report is venkat-owned mode 0600. Only these new evidence paths receive permission changes. The JSON contains role/membership/ACL/HBA/identity metadata, never password material. It remains trusted operator-delivered evidence, not a signed/authenticating token. The unchanged collector refuses an existing output path. Preserve old reports; after 15 minutes, repeat section 3 with a **new** evidence directory, the same root-owned capsule and the same pin.

**Stop here for owner authorization.** Do not run the `migration`, `bindings`, `tamper` or `lifecycle` stages as part of resolving this launcher failure. No settings or records on port 55432 are involved.

## Credential handoff for later qualification

The six values already in the owner's WSL terminal are not in the agent/tool process environment. Keep them in that terminal; never paste them into chat or write them into the capsule, JSON report, tracked files, DSNs or shell history. Export by **name only**, with tracing off:

```bash
set +x
for OP_LOGIN in A1 A2 A3 A4 B1 UNBOUND; do
  OP_KEY="M3B_PASSWORD_RESOLV_M3F_$OP_LOGIN"
  if [[ -z ${!OP_KEY:-} ]]; then
    printf 'Missing credential variable: %s\n' "$OP_KEY" >&2
    exit 1
  fi
  export "$OP_KEY"
done
```

This checks presence without printing any value. A later `"$M3_PY" -m pytest ...` launched **directly as venkat from this same terminal** inherits the six exported variables. The reviewed harness reads each by exact login name and constructs a password-redacted SQLAlchemy URL. Do not use sudo to launch pytest, `sudo -E`, `env`/`printenv`, `declare -p`, shell tracing, credential-bearing command arguments or a dotenv export. A new terminal/process does not automatically inherit an unrelated terminal's variables. If execution later moves into an agent process, use its approved private secret injection mechanism rather than assuming access to the owner's shell.

The attestation commands deliberately use `env -i` and peer postgres authentication, so **none of those six credentials is passed to the operator collector**. Existing reviewed qualification-stage ordering and operator pin checks remain unchanged and require new explicit execution authorization.

## Qualification boundaries

The capsule exporter, reviewed-byte provenance, hash/closure checks, non-isolated/tampered-source rejection and no-connection import smoke are testable without PostgreSQL. Root installation, actual postgres-user import, live attestation and downstream server qualification must be reported separately after owner execution. The agent's sudo session is not the owner's terminal session; it must not claim the owner's operator-access result as its own execution evidence.

## Actual local checks for this correction

- POSIX path/ownership, postgres OS group membership and both interpreter resolutions inspected; no permissions changed.
- Four capsule regression tests passed: reviewed byte snapshot/minimal inventory/collision refusal, isolated import smoke, non-isolated refusal, source-tampering refusal and locked dependency-closure rejection (some assertions share a test).
- Combined capsule/security/preflight run: **45 passed**, 3.51 seconds, 8 existing warnings. No PostgreSQL gate was enabled.
- Full Python regression: **958 passed, 79 skipped**, 47.59 seconds. Skips remain 21 existing PostgreSQL gates plus 58 M3-B gates; none was run against a server.
- Downloaded only the four hash-pinned binary wheels into a private temporary directory. Offline installation and `--check-imports` succeeded under system **Python 3.14.4**, as venkat, in a separate private check venv. This qualifies import compatibility, not OS-postgres access or SQL/server behavior. The original application environment was untouched.
- Operator root installation, postgres-user smoke, live attestation generation, credential use and migration 008 remain **unexecuted by the agent**. The owner performs the staged commands above; the tool session's sudo credentials do not inherit the owner's interactive terminal authorization.
- Markdown links/fences and all Bash blocks pass syntax checks. Collector/security/SQL contract source remains byte-identical to reviewed 1ca44af; historical migrations and original checkout/diagnostic/developer DB fingerprints remain unchanged.

No administrative report was generated by this correction. No M3-C, PostgreSQL migration, role/privilege/configuration change, push, merge or deployment was performed.
