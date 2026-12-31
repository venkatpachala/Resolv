#!/usr/bin/env bash
set -euo pipefail
: "${LLAMA_CPP_DIR:?Set LLAMA_CPP_DIR to a local llama.cpp checkout}"
variant="${1:-q8_0}"
case "$variant" in
  bf16|q8_0|q6_k|q4_k_m) ;;
  *) echo "Usage: bash serving/run_llamacpp.sh {bf16|q8_0|q6_k|q4_k_m}" >&2; exit 2 ;;
esac
exec "$LLAMA_CPP_DIR/build/bin/llama-server" \
  -m "artifacts/resolv-edge/exports/gguf/resolv-edge-$variant.gguf" \
  --host 127.0.0.1 --port 8200 -ngl 99 -c 1024 -np 1
