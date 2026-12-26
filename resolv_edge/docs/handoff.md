# Resolv Edge V2 — external engineer handoff

Source: [venkatpachala/resolv-edge-slm](https://github.com/venkatpachala/resolv-edge-slm). Authoritative development: [Resolv, feat/resolv-edge](https://github.com/venkatpachala/Resolv/tree/feat/resolv-edge).

Verified artifact distribution (**both public and ungated; anonymous downloads supported**):

- [Model: Venkatpachala/resolv-edge-v2](https://huggingface.co/Venkatpachala/resolv-edge-v2), immutable commit `e19167691ab960d4ee9e7c5bfcc8e29ff08bdb1b`.
- [Dataset: Venkatpachala/resolv-edge-dataset-v2](https://huggingface.co/datasets/Venkatpachala/resolv-edge-dataset-v2), immutable commit `875e5a8db3dc12422aec655771e445131cccdb8b`.

The model has 19 payload files plus `manifest.json` and `SHA256SUMS.txt`; the dataset has 17 payload files plus those two integrity files. Server-generated `.gitattributes` is additional. Every remote object matches the reviewed local allowlist. The packaged [registry](../release/registry.json), [model checksums](../release/model-manifest.json) and [dataset checksums](../release/dataset-manifest.json) bind these releases. The 200 held-out examples are excluded.

## CPU quick start

Prerequisites: Python 3.12, compatible x86-64 Linux/WSL, enough physical host disk space/RAM, and network access. No Hugging Face login or token is required. See [the complete guide](reproduction.md) for the tested pinned llama.cpp CPU download/hash, GPU alternative, memory/platform limits and troubleshooting.

```bash
git clone https://github.com/venkatpachala/resolv-edge-slm.git
cd resolv-edge-slm
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install '.[gguf,test]'
resolv-edge doctor
resolv-edge info
resolv-edge download model --component gguf
resolv-edge download dataset
# Set LLAMA_SERVER to the tested llama.cpp executable, keeping adjacent libraries.
export LLAMA_SERVER="$PWD/runtime/llama-b13678/llama-server"
resolv-edge infer --backend gguf --message "I want to return the shoes."
resolv-edge infer --backend gguf --context-json '{"active_intent":"return","pending_action":"confirm_return"}' --message "Yes, please."
resolv-edge chat --backend gguf
resolv-edge benchmark --backend gguf --smoke --output ./artifacts/runs/development-smoke
resolv-edge benchmark --smoke --replay ./artifacts/runs/development-smoke/predictions.jsonl --output ./artifacts/runs/replay
python -m pytest -q
python -m evaluation.summarize_results --check
```

The three packaged smoke examples are development checks, not representative validation or safety coverage. All commands use configurable local paths. Download defaults resolve the exact immutable public revisions above and verify SHA-256; no moving `main` model revision is used. Existing different files are not overwritten.

## Validation benchmark and API

```bash
resolv-edge benchmark --backend gguf --dataset ./artifacts/resolv-edge/data/sft_v2/validation.jsonl --output ./artifacts/runs/shared-validation
resolv-edge serve --backend gguf --host 127.0.0.1 --port 8100
# In another terminal:
curl http://127.0.0.1:8100/ready
curl http://127.0.0.1:8100/v1/supervisor/predict -H 'Content-Type: application/json' -d '{"message":"I want to return the shoes.","context":{}}'
```

Inspect each run's `metrics.json` and ignored local `predictions.jsonl`. The validation command performs new local inference when you choose to run it; this release does not claim a new full-validation measurement. Useful proceed coverage and accepted false proceeds must be read together. The API is localhost research tooling and returns advisory output with `authoritative: false`.

For the adapter, install `.[adapter]`, run `resolv-edge download model --component adapter`, obtain `Qwen/Qwen2.5-1.5B-Instruct` at revision `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`, and run:

```bash
hf download Qwen/Qwen2.5-1.5B-Instruct --revision 989aa7980e4cf806f80c7fef2b1adb7bc71aa306 --local-dir ./base-qwen
resolv-edge infer --backend adapter --base-model ./base-qwen --offline --message "I want to return the shoes."
```

The CUDA NF4 path was loaded in the existing historical ML environment. A separate fresh GPU installation was interrupted by host storage exhaustion and is not claimed as qualified. No additional Torch/CUDA installation was attempted after recovery. Authenticated metadata acquisition through the actual CLI and streamed adapter/validation/root-manifest checksums passed. A fresh multi-GB GGUF download was not repeated under the owner storage restriction. The clean lightweight CPU workflow and 45 unit tests passed; native Windows/macOS/ARM and CPU float32 adapter inference remain unexecuted.

## Public access verification

The owner made both repositories public after the initial private release. On 2026-12-26, repository metadata and the pinned manifest/checksum files were fetched without credentials. Both repositories are public and ungated; their current heads still equal the immutable commits above. All 19 model and 17 dataset payload entries match the original sizes/checksums and remote object identities. Only 9,322 bytes of manifest/checksum content were fetched; no model weights or dataset rows were downloaded.

No account, token or manual owner grant is required for the quick start. The immutable artifact cards still describe the initial private distribution; they were retained unchanged to preserve the existing revisions. Use the registry and this handoff for current availability. Previously documented clean GPU/platform and full cold-download qualification limits remain unchanged; this visibility update did not repeat model inference or full release qualification.

For offline use, retain the existing verified local artifacts and checksums. The dataset remains subject to CDLA-Sharing-1.0, including recipient redistribution rights.

## Reliability boundary

Historical V2 accepted false proceeds were 18/60, compared with V1's 4/60 and structured GPT-4o-mini's 1/60. Synthetic validation reuse and unestablished independent annotation review limit the results. A smoke-test pass is not production qualification. See [the qualification report](release-qualification.md) and [research findings](research-results.md).
