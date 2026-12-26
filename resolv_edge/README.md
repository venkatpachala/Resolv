# Resolv Edge V2 development package

Authoritative development lives in this directory inside the Resolv repository, on `feat/resolv-edge`. The standalone `resolv-edge-slm` repository is a downstream research distribution. Historical datasets, predictions, checkpoints and exports live in ignored `artifacts/resolv-edge/` at the repository root; do not commit that runtime directory.

The [V2 model](https://huggingface.co/Venkatpachala/resolv-edge-v2) and [dataset](https://huggingface.co/datasets/Venkatpachala/resolv-edge-dataset-v2) are public and ungated. Downloads require no Hugging Face login, token or owner access grant. `resolv-edge download model --component gguf` and `resolv-edge download dataset` use the existing immutable revisions and SHA-256 manifests; public visibility did not change the artifact bytes.

Install this scoped package without the product backend stack:

```bash
python3.12 -m venv .edge-venv
source .edge-venv/bin/activate
python -m pip install -e './resolv_edge[gguf,test]'
resolv-edge doctor
python -m pytest tests/resolv_edge --confcutdir=tests/resolv_edge
```

Extras: `gguf` for a native llama.cpp client/local HTTP service, `adapter` for Transformers/PEFT/NF4 inference, `research` for training dependencies. The packaged `resolv-edge` CLI provides `doctor`, `info`, `download`, `verify`, `infer`, `chat`, `serve`, and `benchmark`. No paid API call or training is invoked by it.

See [external reproduction](docs/reproduction.md), [research results and limitations](docs/research-results.md), and the release qualification report for actual tested workflows and artifact access. `release/registry.json` is the source of verified artifact identities/revisions; an unavailable artifact is reported explicitly.

The historical context contract, validator and router remain unchanged. Use known `active_intent` for continuation/switch; authentication/history alone do not qualify. V2 accepted 18/60 false proceeds in historical synthetic validation; outputs are advisory and never authorize tool execution.

The unfinished guardrail benchmark in a preexisting local working tree is not included in the release, package snapshot or qualification. No working mitigation is claimed. Preserve unrelated backend work and historical raw evidence. Future release synchronization must be explicit and reviewed.
