import argparse
import hashlib
import json
from pathlib import Path

import torch
from peft import PeftModel

from resolv_edge.contracts import (
    SupervisorRequest,
    SupervisorPrediction,
)

from resolv_edge.validation import validate_prediction_context

from resolv_edge.training.benchmark_base import (
    load_model,
    generate,
    read_jsonl,
    evaluate_sample,
    summarize,
)


DATA_DIR = Path("artifacts/resolv-edge/data/sft_v1")
MODELS_DIR = Path("artifacts/resolv-edge/models")
BENCHMARK_DIR = Path("artifacts/resolv-edge/benchmarks")


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--run",
        required=True,
    )

    parser.add_argument(
        "--split",
        choices=["smoke", "validation"],
        required=True,
    )

    parser.add_argument("--dataset-version", choices=["sft_v1", "sft_v2"], default="sft_v1")

    args = parser.parse_args()

    global DATA_DIR
    DATA_DIR = Path("artifacts/resolv-edge/data") / args.dataset_version

    run_dir = MODELS_DIR / args.run
    adapter_path = run_dir / "adapter"

    config = json.loads(
        (run_dir / "run_config.json").read_text()
    )

    train_path = DATA_DIR / "train.jsonl"

    actual_hash = hashlib.sha256(
        train_path.read_bytes()
    ).hexdigest()

    if actual_hash != config["train_sha256"]:
        raise ValueError(
            "Training dataset changed since model training"
        )

    if args.split == "smoke":

        if config["mode"] != "smoke":
            raise ValueError(
                "Smoke evaluation requires a smoke training run"
            )

        train_rows = read_jsonl(train_path)

        rows = [
            train_rows[index]
            for index in config["training_sample_indices"]
        ]

    else:
        rows = read_jsonl(
            DATA_DIR / "validation.jsonl"
        )

    output_dir = (
        BENCHMARK_DIR
        / "adapter"
        / args.run
        / args.split
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    print("Loading original Qwen base model...")

    base_model, tokenizer = load_model()

    print("Loading trained LoRA adapter...")

    model = PeftModel.from_pretrained(
        base_model,
        adapter_path,
        is_trainable=False,
    )

    model.eval()

    assert not any(
        parameter.requires_grad
        for parameter in model.parameters()
    ), "Unexpected trainable inference parameter"

    print("Adapter loaded successfully.")

    warmup = read_jsonl(train_path)[0]

    generate(model, tokenizer, warmup["prompt"])

    torch.cuda.reset_peak_memory_stats()

    results = []

    with (output_dir / "predictions.jsonl").open(
        "w", encoding="utf-8"
    ) as file:

        for index, row in enumerate(rows, start=1):

            request = SupervisorRequest.model_validate_json(
                row["prompt"][-1]["content"]
            )

            expected = SupervisorPrediction.model_validate_json(
                row["completion"][0]["content"]
            )

            validate_prediction_context(
                request,
                expected,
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

            result["sample_index"] = index

            results.append(result)

            file.write(
                json.dumps(result, ensure_ascii=False) + "\n"
            )

            file.flush()

            print(
                f"[{index}/{len(rows)}] "
                f"JSON={result['json_valid']} "
                f"Contract={result['contract_valid']} "
                f"Context={result['context_valid']} "
                f"Exact={result['exact_match']} "
                f"Latency={result['latency_seconds']:.2f}s",
                flush=True,
            )

            if args.split == "smoke":

                print("\nPREDICTED:")
                print(result["raw_output"])

                print("\nEXPECTED:")
                print(json.dumps(result["expected"]))

                print()

    metrics = summarize(results)

    metrics["adapter"] = str(adapter_path)
    metrics["evaluation_split"] = args.split
    metrics["training_run"] = args.run

    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print("\nADAPTER BENCHMARK RESULTS")
    print(json.dumps(metrics, indent=2))

    print(f"\nSaved: {output_dir}")


if __name__ == "__main__":
    main()