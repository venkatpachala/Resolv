"""Explicit allowlisted V2 bundle preparation. Never edits historical inputs."""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import struct
from pathlib import Path
from urllib.request import urlopen

from .artifacts import BASE_MODEL, BASE_REVISION, sha256
from .contracts import SupervisorRequest, SupervisorPrediction
from .validation import validate_prediction_context

MODEL_FILES = ["adapter_model.safetensors", "adapter_config.json", "added_tokens.json", "chat_template.jinja", "merges.txt", "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json", "vocab.json"]
DATA_FILES = [f"sft_{v}/{f}" for v in ["v1", "v2"] for f in ["train.jsonl", "train_metadata.jsonl", "validation.jsonl", "validation_metadata.jsonl", "manifest.json"]]
SAFE_CONFIG = ["mode", "seed", "base_model", "base_model_revision", "quantization", "compute_dtype", "optimizer", "learning_rate", "weight_decay", "max_grad_norm", "lora_rank", "lora_alpha", "lora_dropout", "lora_target_modules", "trainable_parameters", "epochs", "max_sequence_length", "training_samples", "evaluation_samples", "micro_batch_size", "accumulation_steps", "effective_batch_size", "checkpoint_interval_steps", "planned_updates", "dataset_version", "dataset_manifest_sha256", "train_sha256", "validation_sha256", "torch_version", "cuda_version", "gpu", "loss_computation"]


def read(path):
    return json.loads(Path(path).read_text())


def rows(path):
    if "test" in Path(path).stem:
        raise ValueError("Held-out content access excluded")
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]


def write(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def copy_new(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as inp, destination.open("xb") as out:
        shutil.copyfileobj(inp, out)
    if sha256(source) != sha256(destination):
        raise ValueError("Copy integrity failure")


def tensor_elements(path):
    with Path(path).open("rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        header = json.loads(f.read(n))
    total = 0
    for key, val in header.items():
        if key != "__metadata__":
            elements = 1
            for size in val["shape"]:
                elements *= size
            total += elements
    return total


def manifest(root, kind):
    files = [{"path": str(p.relative_to(root)), "bytes": p.stat().st_size, "sha256": sha256(p)} for p in sorted(root.rglob("*")) if p.is_file() and p.name not in ["manifest.json", "SHA256SUMS.txt"]]
    # Include historical nested dataset manifests, excluding only the root manifest.
    for p in sorted(root.glob("**/manifest.json")):
        if p == root / "manifest.json":
            continue
        files.append({"path": str(p.relative_to(root)), "bytes": p.stat().st_size, "sha256": sha256(p)})
    obj = {"schema_version": 1, "kind": kind, "release": "v2", "base_model": BASE_MODEL, "base_revision": BASE_REVISION, "files": files, "historical_test_data_included": False}
    write(root / "manifest.json", obj)
    (root / "SHA256SUMS.txt").write_text("".join(f"{x['sha256']}  {x['path']}\n" for x in files) + f"{sha256(root/'manifest.json')}  manifest.json\n")
    return obj


def prepare(args):
    os.umask(0o077)
    source, target = args.source.resolve(), args.output.resolve()
    if target.exists():
        raise FileExistsError("Use a fresh release-staging directory")
    target.mkdir(parents=True)
    model, data = target / "model", target / "dataset"
    model.mkdir(); data.mkdir()
    adapter = source / "models/resolv-edge-v2-targeted/adapter"
    config = read(source / "models/resolv-edge-v2-targeted/run_config.json")
    if config["base_model"] != BASE_MODEL or config["base_model_revision"] != BASE_REVISION:
        raise ValueError("Historical base binding mismatch")
    if tensor_elements(adapter / "adapter_model.safetensors") != config["trainable_parameters"]:
        raise ValueError("Adapter parameter count mismatch")
    for name in MODEL_FILES:
        if not (adapter / name).is_file():
            raise FileNotFoundError(name)
        copy_new(adapter / name, model / name)
    write(model / "training_config.json", {k: v for k, v in config.items() if k in SAFE_CONFIG})
    copy_new(source / "models/resolv-edge-v2-targeted/training_metrics.json", model / "training_metrics.json")
    if args.gguf:
        copy_new(source / "exports/gguf/resolv-edge-v2-q8_0.gguf", model / "gguf/resolv-edge-v2-q8_0.gguf")
    # Prove released inputs originate only from the pinned public source or
    # the recorded authored synthetic inputs, not customer conversations.
    public = {r["instruction"].strip() for r in csv.DictReader(args.bitext_csv.open())}
    source_hashes = set()
    for name in ["contextual_train_draft.jsonl", "validation_draft.jsonl", "targeted_v2_a_draft.jsonl", "targeted_v2_b_draft.jsonl"]:
        for row in rows(source / "data" / name):
            req = SupervisorRequest.model_validate_json(json.dumps(row["input"]))
            source_hashes.add(json.dumps(req.model_dump(mode="json"), sort_keys=True))
    findings, validated = [], 0
    for relative in DATA_FILES:
        path = source / "data" / relative
        if path.name in ["train.jsonl", "validation.jsonl"]:
            for index, row in enumerate(rows(path), 1):
                req = SupervisorRequest.model_validate_json(row["prompt"][-1]["content"])
                prediction = SupervisorPrediction.model_validate_json(row["completion"][0]["content"])
                validate_prediction_context(req, prediction)
                key = json.dumps(req.model_dump(mode="json"), sort_keys=True)
                if req.message not in public and key not in source_hashes:
                    findings.append({"file": relative, "row": index, "reason": "Unestablished input provenance"})
                raw = json.dumps(row)
                sensitive = bool(re.search(r"(?:sk-[A-Za-z0-9_-]{24,}|hf_[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16}|-----BEGIN .*PRIVATE KEY|postgres(?:ql)?://|/home/venkat/)", raw))
                emails = re.findall(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", raw)
                if sensitive or any(not e.endswith(("example.com", "example.org", "example.net")) for e in emails):
                    findings.append({"file": relative, "row": index, "reason": "Sensitive pattern requires manual clearance"})
                validated += 1
    audit = {"status": "PASS" if not findings else "BLOCKED", "candidate_files": DATA_FILES, "records_checked_including_shared_duplicates": validated, "findings": findings, "held_out_semantics_read": False, "independent_human_annotation_review_established": False, "method": "Every released request traced to pinned public Bitext or preserved authored synthetic source; every target schema/context checked; credential/path/non-example-email scan; raw review sheets and test files excluded", "limitations": "Provenance and pattern review is not a guarantee against every form of PII; synthetic review tags remain historical claims. No real customer logs or internal product data are included."}
    write(target / "dataset-clearance.json", audit)
    if findings:
        raise ValueError("Dataset candidates BLOCKED; inspect ignored clearance report before any upload")
    notice = "Resolv Edge release derivative: selected/remapped Bitext data and Resolv-authored additions; CDLA-Sharing-1.0. This licensing notice is added for distribution; original prompt, target and metadata fields are preserved. Bitext revision 430d1a89bd93bd1fa23c16f29dd53e73f0087443. Independent human review is not established."
    lineage = []
    for relative in DATA_FILES:
        original = source / "data" / relative
        if original.name == "manifest.json":
            copy_new(original, data / "historical" / relative)
            continue
        destination = data / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        original_rows = rows(original)
        derived_rows = [{**row, "release_notice": notice} for row in original_rows]
        destination.write_text("".join(json.dumps(row, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n" for row in derived_rows))
        assert [{k:v for k,v in row.items() if k != "release_notice"} for row in derived_rows] == original_rows
        lineage.append({"path": relative, "original_sha256": sha256(original), "release_sha256": sha256(destination), "rows": len(original_rows), "change": "Added prominent per-record licensing/derivation notice only", "original_fields_equal": True})
    write(data / "release-lineage.json", {"version": "v2-release1-notice", "originals_modified": False, "files": lineage})
    for version in ["sft_v1", "sft_v2"]:
        write(data / version / "manifest.json", {"dataset_version": version + "_release1_notice", "parent": "historical/" + version + "/manifest.json", "counts": {"train": 1000 if version == "sft_v1" else 1400, "validation": 150}, "test_included": False, "release_notice": notice, "output_sha256": {split: sha256(data / version / (split + ".jsonl")) for split in ["train", "validation"]}})
    release = Path(__file__).parent / "release"
    for folder, card in [(model, "MODEL_CARD.md"), (data, "DATASET_CARD.md")]:
        copy_new(release / card, folder / "README.md")
    for folder in [model, data]:
        copy_new(release / "NOTICE.txt", folder / "NOTICE.txt")
    copy_new(release / "APACHE-2.0.txt", model / "LICENSE")
    if (release / "QWEN-LICENSE.txt").is_file():
        copy_new(release / "QWEN-LICENSE.txt", model / "QWEN-LICENSE.txt")
    copy_new(release / "CDLA-Sharing-1.0.txt", data / "LICENSE")
    copy_new(release / "requirements-adapter.txt", model / "requirements.txt")
    copy_new(release / "inference_example.py", model / "inference_example.py")
    write(data / "annotation-schema.json", {"request": SupervisorRequest.model_json_schema(), "prediction": SupervisorPrediction.model_json_schema(), "independently_reviewed": False})
    modelspec, dataspec = manifest(model, "model"), manifest(data, "dataset")
    write(target / "clearance.json", {"model": "PASS provenance/licensing/static allowlist; native smoke qualification separate", "dataset": audit["status"], "distribution": "PRIVATE ONLY; no public Hub release authorized", "excluded": ["held-out test", "raw annotation/review sheets", "private failure ledgers", "full base/BF16 weights", "intermediate adapters", "optimizer states", "failed exports", "credentials", "internal research logs"], "model_files": len(modelspec["files"]), "dataset_files": len(dataspec["files"])})
    print(json.dumps({"output": str(target), "model_files": len(modelspec["files"]), "dataset_files": len(dataspec["files"]), "dataset_clearance": audit["status"]}))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--bitext-csv", type=Path, required=True)
    p.add_argument("--gguf", action="store_true")
    prepare(p.parse_args())


if __name__ == "__main__":
    main()
