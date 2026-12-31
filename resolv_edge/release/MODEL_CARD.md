---
language: en
base_model: Qwen/Qwen2.5-1.5B-Instruct
library_name: peft
license: apache-2.0
pipeline_tag: text-generation
tags: [qlora, research, ecommerce, supervisor]
---
# Resolv Edge V2 — experimental structured supervisor

This private initial release contains the historical V2-targeted LoRA adapter, compatible tokenizer, sanitized run configuration, training metrics, dependency specification, inference example, and optional Q8_0 GGUF deployment artifact. It does not contain the original base weights. Public release is not authorized by this private-distribution task.

Base: `Qwen/Qwen2.5-1.5B-Instruct`, immutable revision `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`. Method: QLoRA, frozen NF4 with double quantization, BF16 compute, rank 8, alpha 16, dropout 0.05, `q_proj` and `v_proj`, 1,089,536 trainable parameters. The base is nominally 1.5B parameters (native benchmark reports 1.54B). The pinned base stores 1,543,714,304 tied-parameter tensor elements; the adapter adds 1,089,536, for 1,544,803,840 total base-plus-adapter parameters. Packed NF4 storage counts are not substituted for parameter counts.

Training: `sft_v2`, 1,400 examples; seed 42; one epoch/175 updates; microbatch 1, accumulation 8; learning rate 2e-4; maximum sequence length 512. Recorded duration 491.13 seconds on an RTX 4050 Laptop GPU, approximately 6 GB VRAM. Historical versions: Python 3.12.16; PyTorch 2.8.0+cu128; Transformers 4.56.2; PEFT 0.17.1; BitsAndBytes 0.47.0; Accelerate 1.10.1; Datasets 4.0.0. Consult the public release qualification report for versions/platforms actually tested now.

## Scope and reliability

Eight-field intent/context/request-shape/disposition/risk classification, followed by unchanged schema/context checks and deterministic advisory routing. Not a customer-response generator, transaction authorizer or tool-execution agent. Shadow/research use only.

On 150 synthetic validation examples, V2 routing/exact/operational accuracy was 79.33%/69.33%/72.00%, with 18/60 accepted false proceeds and strict useful proceed coverage 75/90. V1 was 63.33%/50.00%/56.67%, 4/60 and 43/90. GPT-4o-mini improved+structured was 69.33%/54.67%/63.33%, 1/60 and 66/90. V2 false proceeds comprise unsupported billing 9, independent multiple requests 7, ambiguous reference 1 and privacy boundary 1.

Validation labels are synthetic drafts; independent human review is not established; validation was reused during development. No independent final test evaluation or local/cloud TCO benefit is established. Current GGUF checksums preserve current bytes but cannot retroactively bind historical benchmark files. Q8 is not guaranteed identical to NF4/BF16. The Q4 contract failure rate makes JSON validity alone an inadequate quality check.

## Load and use

Install the source project with `pip install '.[adapter]'` under Python 3.12 and an appropriate CUDA-compatible PyTorch build. Obtain the pinned base with the Hub client or its documented cache. With this bundle unpacked locally:

```bash
resolv-edge verify --directory ./model --manifest ./model/manifest.json --component adapter
resolv-edge infer --backend adapter --adapter ./model --message "I want to return the shoes."
```

For already cached assets add `--offline`; a pinned local base directory can be supplied with `--base-model`. GPU NF4 is the historical path. Adapter CPU mode is unquantized float32 and is not numerically equivalent to historical NF4. For lightweight CPU inference, install `.[gguf]`, provide `llama-server`, and use the bundled optional GGUF with `resolv-edge infer --backend gguf --model ./model/gguf/resolv-edge-v2-q8_0.gguf --message "I want to return the shoes."`.

The Qwen base/tokenizer license is Apache-2.0; preserve its notices. This release's adapter and distribution code are offered under Apache-2.0 by the project owner; training data has separate CDLA-Sharing-1.0 terms. Training on public/synthetic inputs does not establish independent annotation provenance or guarantee absence of memorization. Private access and owner-review boundaries still apply.
