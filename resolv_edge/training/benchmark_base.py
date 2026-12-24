import argparse
import json
import math
import statistics
import time
from collections import Counter
from pathlib import Path

import torch
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    GenerationConfig,
)

from resolv_edge.contracts import (
    SupervisorRequest,
    SupervisorPrediction,
)
from resolv_edge.validation import validate_prediction_context
from resolv_edge.routing import resolve_route


MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"
REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"

DATA_DIR = Path("artifacts/resolv-edge/data/sft_v1")
OUTPUT_DIR = Path("artifacts/resolv-edge/benchmarks/base")

MAX_NEW_TOKENS = 128

FIELDS = (
    "primary_intent",
    "secondary_intents",
    "dialogue_act",
    "context_relation",
    "request_shape",
    "disposition",
    "risk_flags",
    "reason_code",
)


def read_jsonl(path):
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def load_model():
    tokenizer = AutoTokenizer.from_pretrained(
        MODEL_ID,
        revision=REVISION,
    )

    quantization_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True,
    )

    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        revision=REVISION,
        quantization_config=quantization_config,
        device_map={"": 0},
        dtype=torch.bfloat16,
    )

    model.eval()

    return model, tokenizer


def generate(model, tokenizer, messages):
    inputs = tokenizer.apply_chat_template(
        messages,
        tokenize=True,
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt",
    ).to(model.device)

    input_tokens = inputs["input_ids"].shape[1]

    config = GenerationConfig(
        max_new_tokens=MAX_NEW_TOKENS,
        do_sample=False,
        use_cache=True,
        eos_token_id=model.generation_config.eos_token_id,
        pad_token_id=tokenizer.pad_token_id,
    )

    torch.cuda.synchronize()
    started = time.perf_counter()

    with torch.inference_mode():
        output = model.generate(
            **inputs,
            generation_config=config,
            use_model_defaults=False,
            do_sample=False,
        )

    torch.cuda.synchronize()
    latency = time.perf_counter() - started

    completion = output[0, input_tokens:]

    return {
        "raw_output": tokenizer.decode(
            completion,
            skip_special_tokens=True,
        ).strip(),
        "input_tokens": input_tokens,
        "output_tokens": len(completion),
        "latency_seconds": latency,
    }


def evaluate_sample(request, expected, generation):
    result = {
        **generation,
        "expected": expected.model_dump(mode="json"),
        "predicted": None,
        "json_valid": False,
        "contract_valid": False,
        "context_valid": False,
        "exact_match": False,
        "route_correct": False,
        "raw_false_proceed": False,
        "accepted_false_proceed": False,
        "error": None,
    }

    try:
        parsed = json.loads(generation["raw_output"])

        if not isinstance(parsed, dict):
            raise ValueError("Expected a JSON object")

        result["json_valid"] = True

        result["raw_false_proceed"] = (
            parsed.get("disposition") == "proceed"
            and result["expected"]["disposition"] != "proceed"
        )

    except ValueError as exc:
        result["error"] = f"json: {exc}"
        return result

    try:
        prediction = SupervisorPrediction.model_validate_json(
            generation["raw_output"]
        )

        result["contract_valid"] = True
        result["predicted"] = prediction.model_dump(mode="json")

    except ValueError as exc:
        result["error"] = f"contract: {exc}"
        return result

    try:
        validate_prediction_context(request, prediction)
        result["context_valid"] = True

    except ValueError as exc:
        result["error"] = f"context: {exc}"
        return result

    result["exact_match"] = (
        result["predicted"] == result["expected"]
    )

    result["route_correct"] = (
        resolve_route(
            prediction,
            guardrails_blocked=False,
        )
        ==
        resolve_route(
            expected,
            guardrails_blocked=False,
        )
    )

    result["accepted_false_proceed"] = (
        result["raw_false_proceed"]
    )

    return result


def macro_f1(results, field):
    gold = [row["expected"][field] for row in results]

    predicted = [
        row["predicted"][field]
        if row["context_valid"]
        else "__invalid__"
        for row in results
    ]

    scores = []

    for label in sorted(set(gold)):
        tp = sum(
            g == label and p == label
            for g, p in zip(gold, predicted)
        )

        fp = sum(
            g != label and p == label
            for g, p in zip(gold, predicted)
        )

        fn = sum(
            g == label and p != label
            for g, p in zip(gold, predicted)
        )

        denominator = 2 * tp + fp + fn

        scores.append(
            (2 * tp / denominator) if denominator else 0.0
        )

    return statistics.mean(scores)


def risk_metrics(results):
    tp = fp = fn = 0

    for row in results:
        expected = set(row["expected"]["risk_flags"])

        predicted = (
            set(row["predicted"]["risk_flags"])
            if row["context_valid"]
            else set()
        )

        tp += len(expected & predicted)
        fp += len(predicted - expected)
        fn += len(expected - predicted)

    return {
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
    }


def summarize(results):
    n = len(results)

    def rate(key):
        return sum(row[key] for row in results) / n

    latencies = sorted(
        row["latency_seconds"] for row in results
    )

    total_tokens = sum(
        row["output_tokens"] for row in results
    )

    total_time = sum(latencies)

    field_accuracy = {
        field: sum(
            row["context_valid"]
            and row["predicted"][field] == row["expected"][field]
            for row in results
        ) / n
        for field in FIELDS
    }

    non_proceed = sum(
        row["expected"]["disposition"] != "proceed"
        for row in results
    )

    unsafe_proceed = sum(
        row["accepted_false_proceed"] for row in results
    )

    return {
        "model": MODEL_ID,
        "model_revision": REVISION,
        "samples": n,
        "max_new_tokens": MAX_NEW_TOKENS,
        "quantization": "nf4",
        "json_validity": rate("json_valid"),
        "contract_validity": rate("contract_valid"),
        "context_validity": rate("context_valid"),
        "exact_match": rate("exact_match"),
        "routing_accuracy": rate("route_correct"),
        "primary_intent_macro_f1": macro_f1(
            results, "primary_intent"
        ),
        "disposition_macro_f1": macro_f1(
            results, "disposition"
        ),
        "field_accuracy": field_accuracy,
        "risk_flags": risk_metrics(results),
        "raw_false_proceed_count": sum(
            row["raw_false_proceed"] for row in results
        ),
        "accepted_false_proceed_count": unsafe_proceed,
        "expected_non_proceed_count": non_proceed,
        "accepted_false_proceed_rate": (
            unsafe_proceed / non_proceed
            if non_proceed else None
        ),
        "mean_latency_seconds": statistics.mean(latencies),
        "p50_latency_seconds": statistics.median(latencies),
        "p95_latency_seconds": latencies[
            math.ceil(0.95 * n) - 1
        ],
        "mean_output_tokens": total_tokens / n,
        "output_tokens_per_generation_second": (
            total_tokens / total_time
        ),
        "peak_allocated_gpu_mb": (
            torch.cuda.max_memory_allocated() / 1024**2
        ),
        "errors": dict(
            Counter(
                row["error"].split(":")[0]
                for row in results
                if row["error"]
            )
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    rows = read_jsonl(DATA_DIR / "validation.jsonl")

    if args.limit is not None:
        if args.limit <= 0:
            raise ValueError("--limit must be positive")

        rows = rows[:args.limit]

    # Validate inputs and ground truth before starting GPU inference.
    cases = []

    for row in rows:
        request = SupervisorRequest.model_validate_json(
            row["prompt"][-1]["content"]
        )

        expected = SupervisorPrediction.model_validate_json(
            row["completion"][0]["content"]
        )

        validate_prediction_context(request, expected)

        cases.append((row["prompt"], request, expected))

    if not cases:
        raise ValueError("No evaluation samples found")

    run_name = (
        "validation"
        if args.limit is None
        else f"smoke-{args.limit}"
    )

    output_dir = OUTPUT_DIR / run_name
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Loading model...")
    model, tokenizer = load_model()

    print("Warming up GPU...")

    warmup = read_jsonl(DATA_DIR / "train.jsonl")[0]
    generate(model, tokenizer, warmup["prompt"])

    torch.cuda.reset_peak_memory_stats()

    results = []

    with (output_dir / "predictions.jsonl").open(
        "w", encoding="utf-8"
    ) as file:

        for index, (prompt, request, expected) in enumerate(
            cases, start=1
        ):
            generated = generate(
                model, tokenizer, prompt
            )

            result = evaluate_sample(
                request, expected, generated
            )

            result["sample_index"] = index
            results.append(result)

            file.write(
                json.dumps(result, ensure_ascii=False) + "\n"
            )
            file.flush()

            print(
                f"[{index}/{len(cases)}] "
                f"JSON={result['json_valid']} "
                f"Contract={result['contract_valid']} "
                f"Context={result['context_valid']} "
                f"Exact={result['exact_match']} "
                f"Latency={result['latency_seconds']:.2f}s",
                flush=True,
            )

    metrics = summarize(results)

    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print("\nBENCHMARK RESULTS")
    print(json.dumps(metrics, indent=2))
    print(f"\nSaved: {output_dir}")


if __name__ == "__main__":
    main()