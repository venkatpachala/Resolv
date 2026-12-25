#!/usr/bin/env bash
set -Eeuo pipefail
root=/opt/d2c
[[ -L "$root/current" ]] || exit 0
release=$(readlink -f "$root/current")
export D2C_CONFIG_DIR="$root/shared" D2C_RELEASE=${release##*/} D2C_PROJECT=d2c_free
compose=(docker compose -p d2c_free --profile inference -f "$release/deployments/free/compose.yml")
# Avoid disrupting an in-progress deployment.
exec 9>/var/lock/d2c-free-deploy.lock
flock -n 9 || exit 0
for service in api frontend ollama; do
    id=$("${compose[@]}" ps -q "$service")
    [[ -n $id ]] || { echo "Missing service: $service" >&2; exit 1; }
    status=$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$id")
    if [[ $status == unhealthy ]]; then
        echo "Restarting unhealthy $service" >&2
        if [[ $service == api ]]; then "${compose[@]}" restart worker; fi
        "${compose[@]}" restart "$service"
    fi
done
"${compose[@]}" exec -T api python -c \
    "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=5)"
