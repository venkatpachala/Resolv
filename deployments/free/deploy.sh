#!/usr/bin/env bash
# Run on the Linux VM after uploading an exact, CI-verified Git archive.
set -Eeuo pipefail
umask 077
[[ $EUID == 0 ]] || { echo 'Run the deployment with sudo.' >&2; exit 1; }
sha=${1:-}
[[ $sha =~ ^[a-f0-9]{40}$ ]] || { echo 'A full commit SHA is required.' >&2; exit 1; }
root=/opt/d2c
release="$root/releases/$sha"
[[ -f "$release/deployments/free/compose.yml" ]] || { echo 'Release archive is missing.' >&2; exit 1; }
exec 9>/var/lock/d2c-free-deploy.lock
flock -w 30 9 || { echo 'Another deployment is active.' >&2; exit 1; }
export D2C_RELEASE=$sha D2C_CONFIG_DIR="$root/shared" D2C_PROJECT=d2c_free
[[ -f "$D2C_CONFIG_DIR/app.env" ]] || { echo 'Initialize host secrets first.' >&2; exit 1; }
free_kb=$(df -Pk "$root" | awk 'END {print $4}')
(( free_kb >= 8 * 1024 * 1024 )) || { echo 'At least 8 GB free disk is required for a release.' >&2; exit 1; }
previous=$(readlink -f "$root/current" 2>/dev/null || true)
compose=(docker compose -p d2c_free --profile inference -f "$release/deployments/free/compose.yml")
rollback() {
    trap - ERR
    echo 'Deployment failed. Database volumes and migrations are preserved.' >&2
    if [[ $previous == "$root/releases/"* && -f "$previous/deployments/free/compose.yml" ]]; then
        export D2C_RELEASE=${previous##*/}
        # Never run old migrations or restore a database automatically.
        rollback_services=(api worker edge)
        if docker compose -p d2c_free --profile inference -f "$previous/deployments/free/compose.yml" config --services | grep -qx frontend; then
            rollback_services+=(frontend)
        fi
        docker compose -p d2c_free --profile inference -f "$previous/deployments/free/compose.yml" \
            up -d --no-build --no-deps "${rollback_services[@]}" || true
        echo 'Previous application images requested; inspect readiness before resuming traffic.' >&2
    fi
    exit 1
}
trap rollback ERR
bash "$release/deployments/free/provision-db-tls.sh" "$D2C_CONFIG_DIR"
"${compose[@]}" config --quiet
"${compose[@]}" build api
"${compose[@]}" up -d --wait --wait-timeout 900
"${compose[@]}" exec -T api python -c \
    "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=5)"
hostname=$(awk -F= '$1 == "APP_HOST" {print $2}' "$D2C_CONFIG_DIR/edge.env")
curl --fail --silent --show-error --retry 8 --retry-delay 5 --retry-all-errors --max-time 20 \
    "https://$hostname/" >/dev/null
ln -sfn "$release" "$root/current.next"
mv -Tf "$root/current.next" "$root/current"
printf '%s\n' "$sha" > "$root/active-release"
echo "Deployed release $sha. Public HTTPS, API, database and worker checks passed."
