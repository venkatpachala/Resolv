#!/usr/bin/env bash
# Generate a private, host-local TLS trust anchor for the Compose `db` hostname.
set -Eeuo pipefail
umask 077
config=${1:?Pass the existing host configuration directory}
test -f "$config/app.env"
target="$config/db-tls"
if [[ ! -e $target ]]; then
    work=$(mktemp -d "$config/.db-tls.XXXXXX")
    trap 'rm -f -- "$work/server.key" "$work/server.crt"; rmdir -- "$work" 2>/dev/null || true' EXIT
    openssl req -x509 -newkey rsa:3072 -noenc -sha256 -days 365 \
        -subj /CN=db -addext 'subjectAltName=DNS:db' \
        -keyout "$work/server.key" -out "$work/server.crt" 2>/dev/null
    chmod 644 "$work/server.crt"
    chmod 600 "$work/server.key"
    mv -T -- "$work" "$target"
    trap - EXIT
fi
test -s "$target/server.key"
[[ $(stat -c %a "$target/server.key") == 600 ]] || { echo 'PostgreSQL TLS key must have mode 600' >&2; exit 1; }
openssl verify -CAfile "$target/server.crt" -verify_hostname db "$target/server.crt" >/dev/null
