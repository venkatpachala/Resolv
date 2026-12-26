#!/usr/bin/env bash
set -euo pipefail
: "${LLAMA_CPP_DIR:?Set LLAMA_CPP_DIR to a local llama.cpp checkout}"
python_bin="${PYTHON_BIN:-python}"
export_dir="artifacts/resolv-edge/exports/resolv-edge-v2-dequantized-merged-bf16"
gguf_dir="artifacts/resolv-edge/exports/gguf"
quantizer="$LLAMA_CPP_DIR/build/bin/llama-quantize"
test -f "$export_dir/export_manifest.json"
test -f "$LLAMA_CPP_DIR/convert_hf_to_gguf.py"
test -x "$quantizer"
mkdir -p "$gguf_dir"
for variant in bf16 q8_0 q6_k q4_k_m; do
  if [[ -e "$gguf_dir/resolv-edge-$variant.gguf" ]]; then
    echo "Refusing to overwrite $gguf_dir/resolv-edge-$variant.gguf" >&2
    exit 1
  fi
done
"$python_bin" "$LLAMA_CPP_DIR/convert_hf_to_gguf.py" "$export_dir" \
  --outfile "$gguf_dir/resolv-edge-bf16.gguf" --outtype bf16
for quant_type in Q8_0 Q6_K Q4_K_M; do
  variant="${quant_type,,}"
  "$quantizer" "$gguf_dir/resolv-edge-bf16.gguf" \
    "$gguf_dir/resolv-edge-$variant.gguf" "$quant_type"
done
