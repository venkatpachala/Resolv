import argparse
import hashlib
import json
import time

from pathlib import Path

import torch

from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
)

from resolv_edge.contracts import (
    SupervisorRequest,
    SupervisorPrediction,
)

from resolv_edge.training.benchmark_base import (
    read_jsonl,
    load_model,
    generate,
    evaluate_sample,
    summarize,
)


ROOT = Path("artifacts/resolv-edge")

EXPORT = (
    ROOT / "exports/"
    "resolv-edge-v2-dequantized-merged-bf16"
)

ADAPTER = (
    ROOT / "models/"
    "resolv-edge-v2-targeted/adapter"
)

DATASET = ROOT / "data/sft_v2/validation.jsonl"

ORIGINAL_PREDICTIONS = (
    ROOT / "benchmarks/adapter/"
    "resolv-edge-v2-targeted/validation/"
    "predictions.jsonl"
)

OUTPUT_ROOT = (
    ROOT / "benchmarks/export-fidelity/greedy-v1"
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


def verify_export():

    manifest = json.loads(
        (EXPORT / "export_manifest.json").read_text()
    )

    for filename, metadata in manifest["files"].items():

        path = EXPORT / filename

        assert path.is_file(), filename

        assert path.stat().st_size == metadata["bytes"], (
            filename
        )

        assert sha256(path) == metadata["sha256"], (
            filename
        )

    assert sha256(DATASET) == manifest["validation_sha256"]

    print("Export file integrity: PASSED")
    print("Validation dataset integrity: PASSED")

    return manifest


def build_model(variant):

    started = time.perf_counter()

    if variant == "reference":

        from peft import PeftModel

        print("Loading NF4 reference...")

        base, _ = load_model()

        tokenizer = AutoTokenizer.from_pretrained(
            ADAPTER,
            local_files_only=True,
        )

        model = PeftModel.from_pretrained(
            base,
            ADAPTER,
            is_trainable=False,
        )

    else:

        print("Loading standalone merged BF16 model...")

        tokenizer = AutoTokenizer.from_pretrained(
            EXPORT,
            local_files_only=True,
        )

        model = AutoModelForCausalLM.from_pretrained(
            EXPORT,
            dtype=torch.bfloat16,
            device_map={"": 0},
            local_files_only=True,
        )

        assert not getattr(
            model,
            "is_loaded_in_4bit",
            False,
        )

        assert not any(
            "lora_A" in name or "lora_B" in name
            for name, _ in model.named_parameters()
        )

        print("Standalone model verification: PASSED")

    model.eval()

    torch.cuda.synchronize()

    loading_seconds = (
        time.perf_counter() - started
    )

    return model, tokenizer, loading_seconds


def semantic_equal(left, right):

    try:

        return json.loads(left) == json.loads(right)

    except (ValueError, TypeError):

        return False


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--variant",
        required=True,
        choices=["reference", "merged"],
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    args = parser.parse_args()

    variant = args.variant

    assert torch.cuda.is_available()

    manifest = verify_export()

    rows = read_jsonl(DATASET)

    original_rows = read_jsonl(
        ORIGINAL_PREDICTIONS
    )

    originals = {
        row["sample_index"]: row
        for row in original_rows
    }

    assert len(rows) == 150
    assert len(originals) == len(rows)

    if args.limit is not None:

        assert 0 < args.limit <= len(rows)

        rows = rows[:args.limit]

    run_name = variant

    if args.limit is not None:

        run_name += f"-limit-{args.limit}"

    output_dir = OUTPUT_ROOT / run_name

    output_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    torch.cuda.reset_peak_memory_stats()

    model, tokenizer, loading_seconds = build_model(
        variant
    )

    peak_loading_memory = (
        torch.cuda.max_memory_allocated() / 1024**2
    )

    print("\nWarming up GPU...")

    for row in rows[:3]:

        generate(
            model,
            tokenizer,
            row["prompt"],
        )

    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()

    results = []

    benchmark_started = time.perf_counter()

    with (output_dir / "predictions.jsonl").open(
        "w",
        encoding="utf-8",
    ) as file:

        for index, row in enumerate(rows, start=1):

            request = SupervisorRequest.model_validate_json(
                row["prompt"][-1]["content"]
            )

            expected = SupervisorPrediction.model_validate_json(
                row["completion"][0]["content"]
            )

            original = originals[index]

            assert expected.model_dump(
                mode="json"
            ) == original["expected"]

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

            result["sample_index"] = index

            result["variant"] = variant

            result["matches_original_raw_output"] = (
                generation["raw_output"]
                == original["raw_output"]
            )

            result["matches_original_semantics"] = (
                semantic_equal(
                    generation["raw_output"],
                    original["raw_output"],
                )
            )

            result["input_tokens_match_original"] = (
                generation["input_tokens"]
                == original["input_tokens"]
            )

            results.append(result)

            file.write(
                json.dumps(result) + "\n"
            )

            file.flush()

            print(
                f"[{index}/{len(rows)}] "
                f"Contract={result['contract_valid']} "
                f"Route={result['route_correct']} "
                f"Fidelity={result['matches_original_semantics']} "
                f"Latency={result['latency_seconds']:.3f}s",
                flush=True,
            )

    benchmark_seconds = (
        time.perf_counter() - benchmark_started
    )

    metrics = summarize(results)

    count = len(results)

    metrics.update({

        "variant": variant,

        "quantization": (
            "nf4" if variant == "reference"
            else None
        ),

        "weight_dtype": (
            "nf4_with_lora"
            if variant == "reference"
            else "bfloat16"
        ),

        "lora_merged": variant == "merged",

        "evaluation_split": "validation",

        "validation_sha256": sha256(DATASET),

        "adapter_sha256": manifest["adapter_sha256"],

        "model_loading_seconds": loading_seconds,

        "benchmark_wall_seconds": benchmark_seconds,

        "warmup_requests": min(3, count),

        "raw_output_fidelity": sum(
            r["matches_original_raw_output"]
            for r in results
        ) / count,

        "semantic_output_fidelity": sum(
            r["matches_original_semantics"]
            for r in results
        ) / count,

        "input_token_count_agreement": sum(
            r["input_tokens_match_original"]
            for r in results
        ) / count,

        "peak_loading_gpu_mb": peak_loading_memory,

        "peak_allocated_gpu_mb": (
            torch.cuda.max_memory_allocated()
            / 1024**2
        ),

        "peak_reserved_gpu_mb": (
            torch.cuda.max_memory_reserved()
            / 1024**2
        ),

        "latency_scope": "warmed_up_gpu_generation",

        "seed": None,
    })

    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print("\nEXPORT BENCHMARK RESULTS")

    print(json.dumps(metrics, indent=2))

    print("\nSaved:", output_dir)


if __name__ == "__main__":

    main()