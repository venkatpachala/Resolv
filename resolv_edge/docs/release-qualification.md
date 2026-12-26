# Resolv Edge V2 release qualification — 2026-12-26

> **Public availability update, 2026-12-26:** the owner subsequently made both Hugging Face repositories public and ungated. Anonymous metadata/manifest access and unchanged revisions/checksums were verified with lightweight checks. No full qualification was repeated. See [the current handoff](handoff.md) and [registry](../release/registry.json). The initial private-release qualification below remains a historical record; its access restrictions do not describe current availability.

## Scope and verdict

This qualifies the existing V2 research implementation and a private initial artifact distribution. D2C remains the authoritative development repository on `feat/resolv-edge`; `resolv-edge-slm` is its downstream public research distribution. No product-main merge, V3 work, retraining, paid inference or public Hugging Face release was performed.

The clean lightweight CPU workflow passes. Native adapter loading was exercised in the preexisting historical GPU environment. The separate clean GPU installation did not finish because the Windows host ran out of physical disk space. It was not recreated or reinstalled after recovery. An independent external engineer's access and full cold download are not claimed as completed.

| Workstream | Status | Qualification |
| --- | --- | --- |
| A — workspace/preflight | **PASS** | Expected development branch, owner/index changes, canonical GitHub redirect and migration/audit evidence verified. |
| B — context tests | **PASS** | Historical 21: 11 passed/10 failed. Four message assertions and six context expectations corrected; contract/context subset now 24 passed. |
| C — code reconciliation | **PASS** | Reviewed builder/status/evaluator/cost/result-integrity/GGUF-wrapper changes adopted in D2C; downstream uses compatibility imports, not parallel implementations. |
| D — model bundle | **PASS** | 19 allowlisted payload files plus manifest/checksums; adapter/tokenizer compatibility and pinned base verified; no full base/intermediate/optimizer weights. |
| E — dataset clearance | **PASS** | 17 payload files plus manifest/checksums; separately versioned notice-only derivative; historical inputs unchanged; held-out excluded. |
| F — reproduction docs/CLI | **PASS** | Split installation extras, diagnostics/download/verify/infer/chat/serve/benchmark/info, offline paths and real CLI examples. |
| G — research presentation | **PASS** | Preserved historical metrics, operational failure/coverage tradeoff and measurement/provenance limitations. |
| H — CPU clean runtime | **PASS** | Installed wheel, clean committed-source tests, official upstream CPU runtime, single-query/chat/live HTTP/error handling/smoke/replay. |
| H — native GPU smoke | **PASS** | Existing historical ML environment; three development examples only; separate from clean-environment qualification. |
| H — clean GPU runtime | **BLOCKED** | Initial dependency installation interrupted by physical Windows disk exhaustion; not resumed/reinstalled under owner storage constraint. |
| I — private model distribution | **PASS** | Private immutable Hub commit verified against exact allowlist and hashes. |
| I — private dataset distribution | **PASS** | Private immutable Hub commit verified against exact allowlist and hashes. |
| J — source push/CI | **PASS** | Research branch and standalone main pushed; initial D2C fixture-isolation CI failure corrected; final commit identities/checks are recorded in the owner report. |
| Self-service private access | **PARTIAL** | Local clean CPU workflow passed. External engineer credentials/access are not independently verified; personal private repositories do not provide automatic access to arbitrary accounts. |
| Authenticated bounded acquisition | **PASS** | Real clean-environment CLI downloads of allowlisted metadata at immutable private revisions; streamed adapter/validation/root-manifest SHA-256 verification without duplicate model storage. |
| Fresh full Hub download | **NOT EXECUTED** | No duplicate multi-GB artifact download/bundle was made after the storage incident. Remote allowlist/object-hash and bounded streaming verification are separate from a cold full download. |
| Independent held-out evaluation | **NOT EXECUTED** | Held-out bytes used only for integrity hashing; no semantic inspection, inference or development feedback. |
| V3/training/paid calls/public Hub release | **NOT EXECUTED** | Outside authorized release scope; no such actions performed. |

## Repository reconciliation and changes

The development branch began at `d278ab0d20cde0862cf0ccd59027e8e3f7ae9709`; standalone main began at `32fc2f06bd4525f617f70d3148917b870ceb5b8d`. The 40 recovered historical source/test files initially matched `83e5026d74f98b02160fc12d01cc413d5b63af90`. The product repository's old origin URL redirects to the verified canonical [Resolv repository](https://github.com/venkatpachala/Resolv); it was not silently repointed or reset.

Canonical source: `resolv_edge/` in D2C. Canonical runtime evidence: ignored `artifacts/resolv-edge/` in D2C. The public repository contains an equivalent package and thin legacy command wrappers. The current task synchronized reviewed source/docs/tests only, not the runtime artifact tree. Recovered standalone artifacts were preserved.

The context validator requires a known active intent for continuation/switch. Authentication, pending action, case type and recent history alone are insufficient. Corrected tests cover these boundaries and same-intent switch rejection. `contracts.py`, `validation.py` and `routing.py` remain byte-identical to the historical implementation; hashes are in [the frozen contract manifest](../release/contracts-frozen.json).

Other adopted fixes: declared dataset-builder CLI handling; honest `synthetic_draft` generator defaults; explicit adapter-evaluation dataset version; offline cost computation; benchmark result hash checking; GGUF/server wrappers. Model-independent historical scoring is shared with the unified CLI; 15 saved runs/2,250 predictions retained their historical flags, field scores, macro-F1 and risk metrics. Historical output files were not rewritten. An unfinished guardrail benchmark is excluded and is not represented as a qualified mitigation.

## Executed checks and environments

| Check | Result |
| --- | --- |
| Historical corrected contract/context subset | 24 passed |
| D2C release-scoped tests | 41 passed |
| Standalone tests, committed source and recovered GitHub clone | 45 passed |
| Historical report/table verifier | 77 JSON artifacts verified; tables consistent |
| Historical D2C artifact preservation | 363 files hashed; zero mismatches |
| Owner work outside approved paths | 564 D2C and 119 standalone preexisting files unchanged |
| Model/dataset manifest verification | 19 / 17 payload files; root manifests and checksum files additionally retained |
| Dataset schema/context/provenance checks | 2,700 SFT rows including duplicated shared validation; four metadata files/2,700 metadata rows scanned |
| Secret/staged/large-file/whitespace checks | Explicit file allowlists; no credentials, raw data/models or unrelated product files staged |

Tests emit one upstream Starlette/httpx deprecation warning. Initial D2C CI imported a backend-wide LangChain fixture despite installing only research dependencies; `--confcutdir=tests/resolv_edge` scopes the research run without modifying backend fixtures or weakening the validator. Corrected CI passes.

Clean lightweight environment: Python 3.12.16, Pydantic 2.14.4, Hugging Face Hub 0.36.2, FastAPI 0.168.5, Uvicorn 0.58.0; **Torch, Transformers, PEFT and BitsAndBytes absent**. The project was installed as a wheel; inference ran from an empty working directory with an explicit model/runtime path and isolated offline Hub cache, not an untracked source import.

Hardware/platform: x86-64 WSL Linux (`6.18.58.1-microsoft-standard-WSL2`, glibc 2.43), Intel Core i5-13450HX. The native GPU smoke used an RTX 4050 Laptop GPU (6,141 MiB). Historical ML versions were Python 3.12.16, torch 2.8.0+cu128, Transformers 4.56.2, PEFT 0.17.1, BitsAndBytes 0.47.0, Accelerate 1.10.1 and Datasets 4.0.0. Datasets is a historical research dependency, not a lightweight inference requirement. Native Windows, macOS, ARM, container workflows, CPU float32 adapter loading and a fresh clean GPU stack are **not qualified**.

The actually downloaded official CPU runtime is [llama.cpp b13678 Ubuntu x64](https://github.com/ggml-org/llama.cpp/releases/download/b13678/llama-b13678-bin-ubuntu-x64.tar.gz), 24,821,060 bytes, SHA-256 `8b2d4ac1c4d03bf7b31e847bc091919c155cc63f5ec5f1d0d744651b6c680316`. Its archive checksum matched the GitHub release asset digest. It needs adjacent libraries; a copied historical CUDA runtime is not treated as the same binary. Compilation of llama.cpp was not rerun.

## Newly executed smoke checks — not research accuracy

Three explicit development inputs: a return request, an affirmation with active return intent, and a return-policy question. No frozen held-out data or risk-negative cases were used.

| Runtime | Contract/context | Correct route | Exact match | Operational/useful proceed | p50 generation request |
| --- | --- | --- | --- | --- | --- |
| Native NF4 adapter, historical environment | 3/3 | 3/3 | 2/3 | Not calculated in that initial smoke output | 2.825 s |
| Official CPU GGUF Q8, clean lightweight environment | 3/3 | 3/3 | 2/3 | 2/3 | 4.920 s |

The smoke suite has zero gold non-proceed examples, so false-proceed safety rates are **unavailable**, not 0%. A successful load and valid JSON do not establish reliability. CPU smoke timings have a new, tiny-sample scope and do not replace historical GPU/HTTP benchmarks.

Single-query inference, interactive contextual inference, real local HTTP inference/readiness, invalid-request rejection and saved-prediction replay passed. Fatal backend failure and request-boundary handling also have deterministic unit coverage. Authenticated bounded network probes passed: the actual CLI obtained selected metadata from each private immutable revision, and streamed adapter/validation/root-manifest bytes matched their SHA-256 without a new on-disk model copy. Full cold GGUF acquisition was not repeated under the storage restriction. New prediction files include normalized request SHA-256; replay rejects mismatches. Legacy saved files lacking request hashes are explicitly weaker indices/gold-only alignment. Replay reports saved generation timings, not replay runtime.

## Model artifact inventory and identity

- Model: [Venkatpachala/resolv-edge-v2](https://huggingface.co/Venkatpachala/resolv-edge-v2), **private**, immutable revision `e19167691ab960d4ee9e7c5bfcc8e29ff08bdb1b`.
- Dataset: [Venkatpachala/resolv-edge-dataset-v2](https://huggingface.co/datasets/Venkatpachala/resolv-edge-dataset-v2), **private**, immutable revision `875e5a8db3dc12422aec655771e445131cccdb8b`.

Model payload total: 1,666,862,835 bytes. The manifest and checksum listing are additional small files. [Exact SHA-256 inventory](../release/model-manifest.json); [model card](../release/MODEL_CARD.md).

| Model payload path | Bytes |
| --- | ---: |
| `LICENSE` | 11,358 |
| `NOTICE.txt` | 1,060 |
| `QWEN-LICENSE.txt` | 11,343 |
| `README.md` | 4,078 |
| `adapter_config.json` | 860 |
| `adapter_model.safetensors` | 4,372,840 |
| `added_tokens.json` | 605 |
| `base_model_config.json` | 660 |
| `chat_template.jinja` | 2,507 |
| `gguf/resolv-edge-v2-q8_0.gguf` | 1,646,579,264 |
| `inference_example.py` | 535 |
| `merges.txt` | 1,671,853 |
| `requirements.txt` | 252 |
| `special_tokens_map.json` | 613 |
| `tokenizer.json` | 11,421,896 |
| `tokenizer_config.json` | 4,686 |
| `training_config.json` | 1,176 |
| `training_metrics.json` | 416 |
| `vocab.json` | 2,776,833 |

Model manifest SHA-256: `a7f563b7316b61981bb81642b008a42425bf2884e11421a865931d27820aab46`. Adapter SHA-256: `a0a4e9f9ede0d08fb39c5b39e4718caf361cdc891a384a55bbd34a7a950794ad`. Current Q8 GGUF SHA-256: `cb9de4acbd62154ddd4390687905637ef827f79fdfc65c44de2f3d45049fa9a8`.

The pinned base is `Qwen/Qwen2.5-1.5B-Instruct@989aa7980e4cf806f80c7fef2b1adb7bc71aa306`, verified against training configuration and cached assets. QLoRA: NF4/double quantization, BF16 compute, rank 8/alpha 16/dropout 0.05, `q_proj`/`v_proj`; 1,089,536 trainable adapter parameters. Base tied-parameter tensor elements: 1,543,714,304; base plus adapter: 1,544,803,840. V2 trained on 1,400 rows for 175 updates/one epoch, 491.13 seconds on the recorded 6 GB laptop GPU. The bundle contains sanitized training configuration and metrics, not optimizer/intermediate/full-base states. A local pinned base can be selected explicitly; tokenizer vocabulary/chat-template compatibility is checked before adapter use.

## Dataset release, licensing and lineage

V1 training 1,000; V2 training 1,400; shared validation 150, present under both version paths. The frozen 200-example held-out split is excluded. No review CSV, private failure ledger, customer conversation log or raw prediction file is released. [Dataset card](../release/DATASET_CARD.md); [exact payload checksums](../release/dataset-manifest.json).

| Dataset payload path | Bytes |
| --- | ---: |
| `LICENSE` | 11,216 |
| `NOTICE.txt` | 1,060 |
| `README.md` | 3,610 |
| `annotation-schema.json` | 6,190 |
| `release-lineage.json` | 3,090 |
| `sft_v1/train.jsonl` | 2,545,887 |
| `sft_v1/train_metadata.jsonl` | 551,291 |
| `sft_v1/validation.jsonl` | 379,633 |
| `sft_v1/validation_metadata.jsonl` | 87,620 |
| `sft_v2/train.jsonl` | 3,570,440 |
| `sft_v2/train_metadata.jsonl` | 801,248 |
| `sft_v2/validation.jsonl` | 379,633 |
| `sft_v2/validation_metadata.jsonl` | 87,620 |
| `historical/sft_v1/manifest.json` | 995 |
| `historical/sft_v2/manifest.json` | 1,587 |
| `sft_v1/manifest.json` | 720 |
| `sft_v2/manifest.json` | 720 |

Dataset manifest SHA-256: `df59b2a4d7e92030f308cae5b026706d91391ce2dd1e7b31d96220d9a3b624f2`. Released JSONL files are the separately versioned `v2-release1-notice` derivative: each row adds a prominent licensing/derivation notice, while all original prompt/completion/metadata values remain equal. New active manifests bind the derived bytes. `release-lineage.json` records original-to-derived SHA-256; original historical manifests are retained under `historical/`. Historical data was never modified in place.

Bitext source revision is `430d1a89bd93bd1fa23c16f29dd53e73f0087443`; its [pinned dataset card](https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset/blob/430d1a89bd93bd1fa23c16f29dd53e73f0087443/README.md) declares CDLA-Sharing-1.0 and hybrid synthetic provenance. Included data notices/licenses preserve attribution, modifications and the same license for authored additions. [CDLA terms](https://cdla.dev/sharing-1-0/) permit recipient redistribution: private hosting does not create an NDA or override those rights. Qwen's pinned base/tokenizer license and the owner-authorized code/adapter distribution are Apache-2.0, with notices retained.

V1 contains 400 remapped public Bitext inputs and 600 synthetic contextual inputs; V2 adds 400 targeted synthetic inputs. Historical `human_reviewed` tags do not establish independent review, reviewer timestamps or adjudication. Structural/context checks do not verify semantic labels. Input lineage plus credential/private-path/non-example-email scans passed; these checks are not a universal privacy or memorization guarantee.

## Research results, costs and limitations

See [preserved results and metric definitions](research-results.md) and the root README for historical V1/V2/GPT and Q8/Q6/Q4 tables. V2 improved route accuracy and useful coverage but accepted 18/60 false proceeds versus V1's 4/60 and structured GPT-4o-mini's 1/60. The 18 comprise unsupported billing 9, independent multiple requests 7, ambiguous reference 1 and privacy boundary 1. Only aggregate evidence is public.

Offline cost reconstruction uses 465 saved usage records, separated into 15 smoke and 450 full-validation requests, dated model-specific rates and explicit cached/uncached/output usage. It estimates logged request costs, not historical invoices or local/cloud TCO. The source `resolv_edge.training.offline_costs` performs no API requests; its tests and preserved Phase 1 evidence remain available. Unlogged retries, discounts, taxes, service tier and cache-write billing assumptions remain unknown.

Historical local HTTP versus remote API latency scopes differ. Historical GGUF benchmark reports did not record GGUF SHA-256: current hashes cannot retrospectively establish file identity. Synthetic validation reuse, uncertain annotation independence, one hardware setup and no independent final test limit generalization. No production-safety, universal cloud superiority, causal data-augmentation or overall-cost claim is made.

## Reproduce and handoff

Follow [the five-minute/prerequisite-aware guide](reproduction.md). It includes CPU/GPU requirements, split dependency extras, pinned artifact acquisition, local/offline paths, single-query/contextual/chat/API examples, smoke/full-validation commands, saved replay, tests and troubleshooting. [External-engineer handoff](handoff.md) records the actual private distribution links once verified.

Representative tested deterministic commands:

```bash
# D2C, with only the scoped research dependencies:
python -m pytest tests/resolv_edge --confcutdir=tests/resolv_edge -q
# Standalone distribution:
python -m pytest -q
python -m evaluation.summarize_results --check
resolv-edge doctor
resolv-edge info
resolv-edge benchmark --smoke --replay ./runs/smoke/predictions.jsonl --output ./runs/replay
```

No additional training/research implementation follows this release. Owner review is required before V3 work or a public Hub release.
