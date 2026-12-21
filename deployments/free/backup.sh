#!/usr/bin/env bash
# Encrypted local backup. Copy ciphertext and recovery keys off-host separately.
set -Eeuo pipefail
umask 077
[[ $EUID == 0 ]] || { echo 'Run backup with sudo.' >&2; exit 1; }
root=/opt/d2c
release=$(readlink -f "$root/current")
[[ $release == "$root/releases/"* ]] || exit 1
export D2C_CONFIG_DIR="$root/shared" D2C_RELEASE=${release##*/} D2C_PROJECT=d2c_free
recipient=$(cat "$D2C_CONFIG_DIR/backup-recipient")
mkdir -p "$root/backups"
exec 9>/var/lock/d2c-free-backup.lock
flock -n 9 || exit 0
stamp=$(date -u +%Y%m%dT%H%M%SZ)
target="$root/backups/$stamp.dump.age"
temporary="$target.partial"
trap 'rm -f -- "$temporary"' EXIT
docker compose -p d2c_free -f "$release/deployments/free/compose.yml" \
    exec -T db pg_dump -U d2c_migrator -d d2c -Fc \
    | age --encrypt --recipient "$recipient" --output "$temporary"
test -s "$temporary"
mv -- "$temporary" "$target"
sha256sum "$target" > "$target.sha256"
# Only this dedicated folder's encrypted backups expire; never touch DB volumes.
find "$root/backups" -maxdepth 1 -type f \( -name '*.dump.age' -o -name '*.dump.age.sha256' \) \
    -mtime +7 -delete
echo "Encrypted backup created: $target"
