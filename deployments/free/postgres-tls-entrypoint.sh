#!/bin/sh
set -eu
# Bind mounts stay read-only. Install a private copy readable by PostgreSQL only.
mkdir -p /run/resolv-postgres
chmod 700 /run/resolv-postgres
chown postgres:postgres /run/resolv-postgres
install -m 600 -o postgres -g postgres /run/resolv-db-cert/server.key /run/resolv-postgres/server.key
install -m 644 -o postgres -g postgres /run/resolv-db-cert/server.crt /run/resolv-postgres/server.crt
exec docker-entrypoint.sh postgres \
    -c ssl=on \
    -c ssl_cert_file=/run/resolv-postgres/server.crt \
    -c ssl_key_file=/run/resolv-postgres/server.key
