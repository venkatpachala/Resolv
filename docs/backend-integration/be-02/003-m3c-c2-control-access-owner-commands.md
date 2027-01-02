# C2 existing-cluster ACL repair — owner commands

**REVIEW ONLY. Do not execute until the scoped correction is approved.**
This block ends before PostgreSQL startup, database setup or native tests.
Use the existing owner terminal; no passwords are requested through chat or put
in arguments. `sudo` authenticates interactively as required.

## 1. Verify and export the committed correction

Keep existing `C2_CAPSULE`, credentials and evidence variables unchanged. The
creation capsule and receipt continue to identify `cc3ba8e`.

```bash
cd /home/venkat/projects/D2C-be02-m3b
C2_ACCESS_SHA=c9e36454cd4c5b8deb13ac052e0d598327905499
C2_CREATION_SHA=cc3ba8ed854b7eee1336ff6402a86e82588e60bd
C2_PIN=7726123599513313618
C2_RECEIPT_SHA256=1bfd868857d97eed4d3092d38fbb8711e89d92ed65103e8e049a813a9e0a2320
C2_PY=/home/venkat/projects/D2C-backend-integration/.venv/bin/python
C2_OPERATOR_PY=/opt/resolv-m3b-attestor-4b4074af512483c3727328fee96232b6400bcb1d/venv/bin/python
git cat-file -e "$C2_ACCESS_SHA^{commit}"
git merge-base --is-ancestor "$C2_ACCESS_SHA" HEAD
git diff --exit-code "$C2_ACCESS_SHA" -- evaluation/c2_control_access.py \
  evaluation/c2_operator.py evaluation/prepare_c2_native_capsule.py
umask 077
mkdir -p "$HOME/.local/state/resolv-c2-preparation"
C2_ACCESS_STAGE=$(mktemp -d "$HOME/.local/state/resolv-c2-preparation/access.XXXXXXXX")
"$C2_PY" -m evaluation.prepare_c2_native_capsule \
  --revision "$C2_ACCESS_SHA" --output "$C2_ACCESS_STAGE/source"
C2_ACCESS_CAPSULE=/opt/resolv-c2-native-$C2_ACCESS_SHA
```

Stop on any unexpected result. The exporter reads committed allowlisted files;
the separate new destination must not exist. Installation changes only this new
capsule. The recursive ownership/mode operations below are confined to its newly
created source tree, never the live control tree, PGDATA, old capsule or home.

```bash
sudo mkdir -m 755 "$C2_ACCESS_CAPSULE" &&
sudo cp -R "$C2_ACCESS_STAGE/source/." "$C2_ACCESS_CAPSULE/" &&
sudo chown -R root:root "$C2_ACCESS_CAPSULE" &&
sudo find "$C2_ACCESS_CAPSULE" -type d -exec chmod 0555 {} + &&
sudo find "$C2_ACCESS_CAPSULE" -type f -exec chmod 0444 {} +
```

If interrupted, stop for inspection. Do not overwrite/reinstall an existing capsule.

## 2. Inspect, apply the exact ACLs, independently verify

No namespace entry or database connection is needed for these filesystem actions.
Each invocation verifies capsule hashes, root authority, receipt pin/digest/source,
namespace inode, PGDATA inode, ownership and current ACLs. The fixed pin avoids
trying to read the protected receipt prematurely as venkat.

```bash
c2_access() {
  sudo /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin \
    "$C2_OPERATOR_PY" -I -B \
    "$C2_ACCESS_CAPSULE/evaluation/c2_control_access.py" "$@" \
    --pin "$C2_PIN" --receipt-sha256 "$C2_RECEIPT_SHA256" \
    --source-commit "$C2_CREATION_SHA"
}
( set -o noclobber
  c2_access inspect > "$C2_ACCESS_STAGE/before.json"
)
```

Inspect the saved JSON first: only the known root-owned `0700` parent, private
postgres-owned socket and unchanged receipt should be present. Unexpected ACLs
are a stop condition. After reviewing that result, the sole live correction is:

```bash
( set -o noclobber
  c2_access repair --ack C2-TRAVERSAL-ONLY > "$C2_ACCESS_STAGE/repair.json"
)
```

Stop on any error, including partial ACL application. Do not continue to verify
as though repair succeeded or retry automatically. On success:

```bash
( set -o noclobber
  c2_access verify > "$C2_ACCESS_STAGE/verified.json"
)
"$C2_PY" -c 'import hashlib,json; p="/run/resolv-c2/receipt.json"; b=open(p,"rb").read(); assert hashlib.sha256(b).hexdigest()=="1bfd868857d97eed4d3092d38fbb8711e89d92ed65103e8e049a813a9e0a2320"; assert json.loads(b)["system_identifier"]=="7726123599513313618"; print("venkat receipt read and pin verified")'
sha256sum "$C2_ACCESS_STAGE/before.json" "$C2_ACCESS_STAGE/repair.json" \
  "$C2_ACCESS_STAGE/verified.json"
```

The helper executes OS-identity access probes as both postgres and venkat using
the protected operator Python, with no SQL. Receipt bytes/mtime and all inode
identities stay unchanged. Evidence files above inherit `0600` under a `0700`
private staging directory. Keep them outside Git. Do not publish raw output.

## 3. Stopping and later resumption

Return the access verification result for review. **Do not run create, initdb,
start, setup, passwords, migrations, enablement or native tests in this block.**
No restart or startup retry is automatic.

For the later separately reviewed client resumption, retain the original
`cc3ba8e` capsule and select a separate clean detached checkout at that same
creation revision. Its client guard intentionally rejects the newer correction
HEAD. A future owner step can create such a checkout with `git worktree add
--detach <new-unused-path> cc3ba8ed854b7eee1336ff6402a86e82588e60bd`; do not change
the receipt source or loosen the guard. Run client commands from that checkout
only after the startup/resumption sequence has been reviewed. Existing host
clusters, M3-B fixtures and all credential state remain outside this correction.
