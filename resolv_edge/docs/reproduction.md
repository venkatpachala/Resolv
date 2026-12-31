# Resolv Edge V2: external reproduction

Resolv Edge is a research/shadow supervisor, not an autonomous transaction agent. The model predicts eight fields; unchanged application code validates and routes them. V2 improved historical task scores but accepted 18/60 false proceeds. Do not grant authority or execute merchant tools from model output.

## Five-minute path after prerequisites

The short path assumes Python 3.12, a compatible `llama-server`, sufficient disk space and download bandwidth. Compiling native dependencies and downloading weights may take longer. This guide does not promise a five-minute cold installation on every platform.

```bash
git clone https://github.com/venkatpachala/resolv-edge-slm.git
cd resolv-edge-slm
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install '.[gguf,test]'
resolv-edge doctor
resolv-edge info
```

`doctor` reports optional dependencies without importing the ML training stack. `info` shows only verified artifact repository IDs/revisions, or an explicit unavailable status. It does not invent upload URLs.

### Obtain artifacts

The [V2 model](https://huggingface.co/Venkatpachala/resolv-edge-v2) and [V1/V2 dataset](https://huggingface.co/datasets/Venkatpachala/resolv-edge-dataset-v2) are **public and ungated**. No Hugging Face account, token, login or owner access grant is required. Anonymous repository and manifest access was verified on 2026-12-26; the existing immutable revisions and all artifact checksums are unchanged. Download directly:
```bash
resolv-edge download model --component gguf
resolv-edge download dataset
```

Downloads use immutable Hub revisions, an explicit packaged allowlist and SHA-256 verification. They do not overwrite different local files. `--offline` permits already cached Hub files only. `--repo OWNER/REPOSITORY --revision FULL_40_CHARACTER_COMMIT` can select a compatible mirror, but its bytes must still match the trusted manifest. A moving `main` revision is rejected.

For an already acquired local bundle, unpack the model folder to `artifacts/resolv-edge/models/resolv-edge-v2-targeted/adapter/` and the dataset folder to `artifacts/resolv-edge/data/`, or use arbitrary local paths with the options below. No Google Drive upload/link is implied by the fallback instructions.

```bash
resolv-edge verify --directory artifacts/resolv-edge/models/resolv-edge-v2-targeted/adapter --manifest resolv_edge/release/model-manifest.json --component gguf
resolv-edge verify --directory artifacts/resolv-edge/data --manifest resolv_edge/release/dataset-manifest.json
```

The model bundle contains the adapter/tokenizer and optional `gguf/resolv-edge-v2-q8_0.gguf`; the dataset bundle contains V1/V2 train and shared validation, metadata, schemas, licenses and lineage. The held-out 200-example test is not released. JSONL release derivatives add only a licensing notice; historical source bytes remain unchanged and have different, preserved hashes.

The immutable artifact cards retain their initial private-release wording as historical evidence. Current public availability is recorded in the registry and this guide; visibility changed without modifying the frozen artifact commits.

### CPU GGUF inference

Provide a compatible llama.cpp `llama-server` on `PATH`, or set `LLAMA_SERVER` to its executable. The historical runtime was b13678. Verified upstream release assets are at `https://github.com/ggml-org/llama.cpp/releases/tag/b13678`; choose the correct operating system/CPU/CUDA asset and keep its adjacent libraries. A release asset's existence is not a guarantee that its libc or GPU requirements match your machine.

The CPU release archive actually checked in this qualification has SHA-256 `8b2d4ac1c4d03bf7b31e847bc091919c155cc63f5ec5f1d0d744651b6c680316` (24,821,060 bytes):

```bash
curl -fL https://github.com/ggml-org/llama.cpp/releases/download/b13678/llama-b13678-bin-ubuntu-x64.tar.gz -o llama-cpu.tar.gz
echo '8b2d4ac1c4d03bf7b31e847bc091919c155cc63f5ec5f1d0d744651b6c680316  llama-cpu.tar.gz' | sha256sum -c -
mkdir -p runtime
tar -xzf llama-cpu.tar.gz -C runtime
export LLAMA_SERVER="$PWD/runtime/llama-b13678/llama-server"
resolv-edge infer --backend gguf --message "I want to return the shoes."
```

This binary was tested on x86-64 Linux under WSL, not native Windows/macOS. Keep the adjacent libraries. Check actual host storage before downloads; a WSL filesystem free-space figure can exceed physical Windows host free space.

On Linux/WSL, an alternative is to build the pinned source with a compiler and CMake:

```bash
git clone --branch b13678 --depth 1 https://github.com/ggml-org/llama.cpp.git vendor/llama.cpp
cmake -S vendor/llama.cpp -B vendor/llama.cpp/build -DGGML_CUDA=OFF
cmake --build vendor/llama.cpp/build --config Release --target llama-server -j 2
export LLAMA_SERVER="$PWD/vendor/llama.cpp/build/bin/llama-server"
resolv-edge infer --backend gguf --message "I want to return the shoes."
```

Compilation was not rerun as part of release qualification; consult the qualification report for the binary actually tested. GGUF defaults to CPU offload layers zero; `--gpu-layers 99` requests GPU offload when the binary supports it. The wrapper starts a localhost-only child server, disables prompt caching, requests greedy output, and closes the child when the command ends.

Custom paths work without downloads:

```bash
resolv-edge infer --backend gguf --model ./model/gguf/resolv-edge-v2-q8_0.gguf --llama-server ./runtime/llama-server --message "What is your return policy?"
resolv-edge chat --backend gguf --model ./model/gguf/resolv-edge-v2-q8_0.gguf --context-json '{"active_intent":"return","pending_action":"confirm_return"}'
```

In chat, enter `/quit` to exit. History is bounded; the illustrative session may retain the accepted primary intent, but it never upgrades authentication or claims that an action was executed. Model context/intent mistakes remain possible.

### GPU adapter inference

Use a CUDA-compatible PyTorch build for your hardware. Historical packages are Python 3.12.16, torch 2.8.0+cu128, Transformers 4.56.2, PEFT 0.17.1, BitsAndBytes 0.47.0, Accelerate 1.10.1 and Datasets 4.0.0. The adapter extra excludes Datasets/TensorBoard and other training dependencies:

```bash
python -m pip install '.[adapter,test]'
resolv-edge download model --component adapter
```

Obtain the pinned public base into a local directory (this is a model download, not paid inference):

```bash
hf download Qwen/Qwen2.5-1.5B-Instruct --revision 989aa7980e4cf806f80c7fef2b1adb7bc71aa306 --local-dir ./base-qwen
resolv-edge infer --backend adapter --adapter ./artifacts/resolv-edge/models/resolv-edge-v2-targeted/adapter --base-model ./base-qwen --offline --message "I want to return the shoes."
resolv-edge infer --backend adapter --base-model ./base-qwen --offline --context-json '{"active_intent":"return","pending_action":"confirm_return"}' --message "Yes, please."
```

CUDA uses the historical NF4/double-quant/BF16 path. Adapter/tokenizer vocabulary and chat template are checked against the base. `--device cpu` loads the base in float32: it needs substantially more RAM and is not numerically equivalent to NF4; it is not the recommended lightweight CPU path. Do not confuse static checks with qualification of that unexecuted path.

### Local HTTP service

```bash
resolv-edge serve --backend gguf --host 127.0.0.1 --port 8100
# Or: resolv-edge serve --backend adapter --base-model ./base-qwen --offline
curl http://127.0.0.1:8100/ready
curl http://127.0.0.1:8100/v1/supervisor/predict \
  -H 'Content-Type: application/json' \
  -d '{"message":"I want to return the shoes.","context":{}}'
```

The API is unauthenticated localhost research tooling; do not expose it publicly. It reports `authoritative: false`, serializes generation, validates requests and predictions, and fails closed on fatal inference errors. A schema/context acceptance is not evidence of semantic correctness or authorization.

### Smoke, validation and saved-prediction replay

```bash
resolv-edge benchmark --smoke --backend gguf --output ./runs/gguf-smoke
resolv-edge benchmark --smoke --replay ./runs/gguf-smoke/predictions.jsonl --output ./runs/gguf-smoke-replay
resolv-edge benchmark --backend gguf --dataset ./artifacts/resolv-edge/data/sft_v2/validation.jsonl --output ./runs/validation
```

The three packaged smoke queries are explicitly documented development examples: a return request, an affirmation with active return intent, and a policy question. They are not held-out research data and contain no negative-risk coverage. `--smoke` results never establish production safety or reproduce a 150-example historical score.

The full validation command performs new local inference only when the external engineer chooses to run it; release qualification does not claim a new full-validation run. Use `--backend adapter --base-model ./base-qwen --offline` for the adapter path. Existing saved predictions can be supplied with `--replay`; their size, sample indices and gold objects must align. New outputs also bind a normalized request SHA-256; a hash mismatch is rejected. Legacy rows without request hashes are explicitly marked as indices/gold-only alignment and cannot independently exclude same-label request reordering. Replay loads no model and makes no API call. The score implementation is shared with the historical scripts.

Each new output directory contains `metrics.json` and `predictions.jsonl`. Metrics include operational decision accuracy and strict useful-proceed coverage alongside accepted false proceeds; a zero negative denominator is reported as unavailable, rather than as perfect safety. Saved replay latency refers to saved generation timings, not CPU replay duration. Existing directories are refused. Keep generated predictions in ignored local storage. The metrics identify live inference versus replay and development smoke versus supplied validation. Requests rejected by validation are not free correct abstentions.

```bash
python -m pytest
python -m evaluation.summarize_results --check
```

Research-only installation is `pip install '.[research,test]'`. The legacy `experiment` extra remains an alias. Historical developer scripts remain available, but a historical raw train-hash check is not interchangeable with the separately versioned notice-bearing release data. Use the unified CLI for the released artifact workflow.

## Platforms and troubleshooting

- **Linux/WSL:** see the release report for the exact tested WSL/Linux CPU, GPU, binary and Python environments. WSL GPU inference requires the working host NVIDIA driver and compatible CUDA libraries.
- **Windows native:** the lightweight Python CLI and native llama.cpp can be used with Windows executable paths; activation is `.venv\Scripts\Activate.ps1`. Native Windows, macOS, ARM and container workflows are not qualified unless explicitly listed in the report. WSL is the tested Windows-host route.
- **Memory:** historical training used a 6 GB laptop GPU; that is not a promise for every serving configuration. Q8 weights alone are about 1.53 GiB, plus KV cache, runtime and process memory. Budget several GB of system RAM (8 GB is a practical starting point). Adapter CPU float32 weights alone need over 6 GB, plus activations/runtime. Qualify your own hardware.
- **Public download 401/403 or network error:** verify the public repository ID, immutable revision and network/proxy settings. No access grant is required. To avoid sending stale cached credentials, use `HF_HUB_DISABLE_IMPLICIT_TOKEN=1 resolv-edge download model --component gguf`. Do not bypass checksum validation.
- **Checksum mismatch:** do not bypass the check or overwrite historical files. Confirm manifest/revision and use a clean download destination.
- **Missing `llama-server` or shared libraries:** preserve the native release's libraries, use the correct platform build, and set `LLAMA_SERVER`/`--llama-server` explicitly.
- **CUDA/BF16 or bitsandbytes errors:** verify the driver and torch CUDA build. Use the GGUF CPU route when CUDA is unavailable; do not claim the NF4 path passed from a CPU-only check.
- **Context validation:** a known active intent is required for continuation/switch. Authentication, pending action, case type or history alone is insufficient. The validator was not weakened to match old tests.
- **Invalid/incorrect output:** an expected research failure, not proof of a broken JSON parser. Inspect accepted prediction and operational errors; the released V2 remains unreliable for autonomous forwarding.
