#!/bin/bash
# Render free plan: web and mail/background worker in one container.
# Web exit ends the container (Render restarts it); a worker exit only restarts the worker.
export PUBLIC_APP_URL="${PUBLIC_APP_URL:-${RENDER_EXTERNAL_URL:-}}"

worker_loop() {
  trap 'kill -TERM "$child" 2>/dev/null; exit 0' TERM
  while :; do
    python -m controlplane.worker & child=$!
    wait "$child"
    echo "worker exited with status $?; restarting in 10s" >&2
    sleep 10 & child=$!
    wait "$child"
  done
}

uvicorn gateway.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers \
  --forwarded-allow-ips="${TRUSTED_PROXY_IPS:-127.0.0.1}" & web=$!
worker_loop & worker=$!
trap 'kill -TERM "$web" "$worker" 2>/dev/null' TERM INT

wait "$web"; status=$?
while kill -0 "$web" 2>/dev/null; do wait "$web"; status=$?; done
kill -TERM "$worker" 2>/dev/null; wait "$worker" 2>/dev/null
exit "$status"
