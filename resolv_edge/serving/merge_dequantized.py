
import argparse
import hashlib
import json
import time
from pathlib import Path

import bitsandbytes as bnb
import torch

from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

from resolv_edge.contracts import (
    SupervisorRequest,
    SupervisorPrediction,
)

from resolv_edge.training.benchmark_base import (
    load_model,
    generate,
    evaluate_sample,
    read_jsonl,
)


ROOT = Path("artifacts/resolv-edge")

MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"
REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"

RUN_NAME = "resolv-edge-v2-targeted"

ADAPTER_DIR = ROOT / "models" / RUN_NAME / "adapter"

STANDARD_EXPORT = (
    ROOT / "exports/resolv-edge-v2-merged-bf16"
)

DEQUANTIZED_EXPORT = (
    ROOT / "exports/resolv-edge-v2-dequantized-merged-bf16"
)

VALIDATION_PATH = (
    ROOT / "data/sft_v2/validation.jsonl"
)

REFERENCE_PATH = (
    ROOT / "benchmarks/adapter" / RUN_NAME
    / "validation/predictions.jsonl"
)


def sha256(path):
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def report_memory(stage):

    torch.cuda.synchronize()

    free, total = torch.cuda.mem_get_info()

    print(f"\nGPU MEMORY — {stage}")

    print(json.dumps({
        "allocated_mib": round(
            torch.cuda.memory_allocated() / 1024**2, 2
        ),
        "reserved_mib": round(
            torch.cuda.memory_reserved() / 1024**2, 2
        ),
        "peak_allocated_mib": round(
            torch.cuda.max_memory_allocated() / 1024**2,
            2,
        ),
        "free_gib": round(free / 1024**3, 2),
    }, indent=2))


def evaluate_variant(
    name,
    model,
    tokenizer,
    rows,
    samples,
    reference,
):

    model.eval()

    results = []

    print(f"\nEVALUATING: {name}")

    for sample in samples:

        row = rows[sample - 1]

        request = SupervisorRequest.model_validate_json(
            row["prompt"][-1]["content"]
        )

        expected = SupervisorPrediction.model_validate_json(
            row["completion"][0]["content"]
        )

        old = reference[sample]

        assert (
            expected.model_dump(mode="json")
            == old["expected"]
        )

        generation = generate(
            model,
            tokenizer,
            row["prompt"],
        )

        result = evaluate_sample(
            request,
            expected,
            generation,
        )

        result["sample_index"] = sample
        result["variant"] = name

        result["matches_original_raw_output"] = (
            generation["raw_output"]
            == old["raw_output"]
        )

        result["original_raw_output"] = old["raw_output"]

        results.append(result)

        print(json.dumps({
            "sample": sample,
            "prediction": generation["raw_output"],
            "original_prediction": old["raw_output"],
            "json_valid": result["json_valid"],
            "contract_valid": result["contract_valid"],
            "context_valid": result["context_valid"],
            "exact_match": result["exact_match"],
            "route_correct": result["route_correct"],
            "matches_original_raw_output": (
                result["matches_original_raw_output"]
            ),
            "latency_seconds": generation["latency_seconds"],
            "error": result["error"],
        }, indent=2))

    summary = {
        "variant": name,
        "samples": len(results),
    }

    for metric in [
        "json_valid",
        "contract_valid",
        "context_valid",
        "exact_match",
        "route_correct",
        "matches_original_raw_output",
    ]:
        summary[metric] = (
            sum(bool(r[metric]) for r in results)
            / len(results)
        )

    print("\nDIAGNOSTIC SUMMARY")
    print(json.dumps(summary, indent=2))

    report_memory(name)

    return {
        "summary": summary,
        "predictions": results,
    }


def export_model(model, tokenizer, diagnostics):

    output = DEQUANTIZED_EXPORT

    staging = output.with_name(
        output.name + ".staging"
    )

    if output.exists() or staging.exists():
        raise FileExistsError(
            "Export or staging directory already exists"
        )

    assert not any(
        isinstance(module, bnb.nn.Linear4bit)
        for module in model.modules()
    )

    assert not any(
        "lora_A" in name or "lora_B" in name
        for name, _ in model.named_parameters()
    )

    if getattr(model.config, "quantization_config", None):
        raise RuntimeError(
            "Unexpected quantization configuration remains"
        )

    staging.mkdir(parents=True, exist_ok=False)

    started = time.perf_counter()

    model.save_pretrained(
        staging,
        safe_serialization=True,
        max_shard_size="2GB",
    )

    tokenizer.save_pretrained(staging)

    files = {
        path.name: {
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
        }
        for path in sorted(staging.iterdir())
        if path.is_file()
    }

    manifest = {
        "model_run": RUN_NAME,
        "base_model": MODEL_ID,
        "base_model_revision": REVISION,
        "source_quantization": "nf4",
        "double_quantization": True,
        "export_dtype": "bfloat16",
        "method": "dequantize_nf4_then_merge_lora",
        "adapter_sha256": sha256(
            ADAPTER_DIR / "adapter_model.safetensors"
        ),
        "validation_sha256": sha256(VALIDATION_PATH),
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
        "export_seconds": time.perf_counter() - started,
        "qualification_status": "experimental",
        "diagnostics": diagnostics,
        "files": files,
    }

    (staging / "export_manifest.json").write_text(
        json.dumps(manifest, indent=2)
    )

    staging.rename(output)

    print("\nEXPERIMENTAL EXPORT COMPLETED")
    print("Output:", output)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--variant",
        choices=[
            "reference",
            "standard",
            "dequantized",
        ],
        required=True,
    )

    parser.add_argument(
        "--samples",
        type=int,
        nargs="+",
        default=[1, 31, 75],
    )

    parser.add_argument(
        "--export",
        action="store_true",
    )

    args = parser.parse_args()

    if args.export and args.variant != "dequantized":
        parser.error(
            "--export requires --variant dequantized"
        )

    assert torch.cuda.is_available()
    assert torch.cuda.is_bf16_supported()

    rows = read_jsonl(VALIDATION_PATH)

    assert all(
        1 <= index <= len(rows)
        for index in args.samples
    )

    reference = {
        row["sample_index"]: row
        for row in read_jsonl(REFERENCE_PATH)
    }

    tokenizer = AutoTokenizer.from_pretrained(
        MODEL_ID,
        revision=REVISION,
        local_files_only=True,
    )

    adapter_tokenizer = AutoTokenizer.from_pretrained(
        ADAPTER_DIR,
        local_files_only=True,
    )

    for sample in args.samples:

        messages = rows[sample - 1]["prompt"]

        original_ids = tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
        )

        adapter_ids = adapter_tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
        )

        assert original_ids == adapter_ids, (
            f"Tokenizer mismatch on sample {sample}"
        )

    print("Tokenizer equivalence: PASSED")

    diagnostics = {}

    torch.cuda.reset_peak_memory_stats()

    if args.variant == "standard":

        print("Loading standard merged BF16 model...")

        model = AutoModelForCausalLM.from_pretrained(
            STANDARD_EXPORT,
            dtype=torch.bfloat16,
            device_map={"": 0},
            local_files_only=True,
        )

        diagnostics["standard_merged"] = evaluate_variant(
            "standard_merged",
            model,
            tokenizer,
            rows,
            args.samples,
            reference,
        )

    else:

        print("Loading original NF4 base model...")

        base, _ = load_model()

        report_memory("NF4 base loaded")

        if args.variant == "dequantized":

            free, _ = torch.cuda.mem_get_info()

            print("\nDequantizing NF4 weights to BF16...")

            started = time.perf_counter()

            dequantized = base.dequantize()

            if dequantized is not None:
                base = dequantized

            del dequantized

            assert not any(
                isinstance(module, bnb.nn.Linear4bit)
                for module in base.modules()
            )

            torch.cuda.empty_cache()

            print(
                "Dequantization seconds:",
                time.perf_counter() - started,
            )

            report_memory("Dequantized BF16 base")

        print("Attaching trained V2 LoRA...")

        model = PeftModel.from_pretrained(
            base,
            ADAPTER_DIR,
            is_trainable=False,
        )

        name = (
            "nf4_reference"
            if args.variant == "reference"
            else "dequantized_unmerged"
        )

        diagnostics[name] = evaluate_variant(
            name,
            model,
            tokenizer,
            rows,
            args.samples,
            reference,
        )

        if args.variant == "dequantized":

            print("\nMerging adapter...")

            with torch.no_grad():
                model = model.merge_and_unload(
                    safe_merge=True,
                )

            torch.cuda.empty_cache()

            diagnostics["dequantized_merged"] = (
                evaluate_variant(
                    "dequantized_merged",
                    model,
                    tokenizer,
                    rows,
                    args.samples,
                    reference,
                )
            )

    destination = (
        ROOT / "analysis/export-fidelity"
        / f"{args.variant}-{time.time_ns()}.json"
    )

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    destination.write_text(
        json.dumps(diagnostics, indent=2)
    )

    print("\nSaved diagnostics:", destination)

    if args.export:
        export_model(
            model,
            adapter_tokenizer,
            diagnostics,
        )


if __name__ == "__main__":
    main()
