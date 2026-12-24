import argparse
import json
import hashlib
import time
from pathlib import Path

from openai import OpenAI

from resolv_edge.contracts import (
    SupervisorRequest,
    SupervisorPrediction,
)

from resolv_edge.validation import validate_prediction_context

from resolv_edge.training.benchmark_base import (
    read_jsonl,
    evaluate_sample,
    summarize,
)


DATA_DIR = Path("artifacts/resolv-edge/data/sft_v1")
OUTPUT_DIR = Path(
    "artifacts/resolv-edge/benchmarks/openai"
)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--model", required=True)

    parser.add_argument("--run-name", required=True)

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--max-completion-tokens",
        type=int,
        default=128,
    )

    parser.add_argument(
        "--temperature",
        type=float,
        default=None,
    )

    args = parser.parse_args()

    dataset_path = DATA_DIR / "validation.jsonl"

    rows = read_jsonl(dataset_path)

    if args.limit is not None:

        if args.limit <= 0:
            raise ValueError("--limit must be positive")

        rows = rows[:args.limit]

    if not rows:
        raise ValueError("Empty evaluation dataset")

    # Validate all ground-truth records before making API calls.
    cases = []

    for row in rows:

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

        cases.append(
            (row["prompt"], request, expected)
        )

    output_dir = OUTPUT_DIR / args.run_name

    output_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    config = {
        "requested_model": args.model,
        "samples": len(cases),
        "split": "validation",
        "temperature": args.temperature,
        "max_completion_tokens": args.max_completion_tokens,
        "structured_output": False,
        "validation_sha256": hashlib.sha256(
            dataset_path.read_bytes()
        ).hexdigest(),
    }

    (output_dir / "run_config.json").write_text(
        json.dumps(config, indent=2)
    )

    # Reads OPENAI_API_KEY from the environment.
    client = OpenAI(
        timeout=60.0,
        max_retries=0,
    )

    results = []

    output_path = output_dir / "predictions.jsonl"

    with output_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        for index, (prompt, request, expected) in enumerate(
            cases,
            start=1,
        ):

            parameters = {
                "model": args.model,
                "messages": prompt,
                "max_completion_tokens": (
                    args.max_completion_tokens
                ),
                "store": False,
            }

            if args.temperature is not None:
                parameters["temperature"] = args.temperature

            # Measure complete API request time.
            started = time.perf_counter()

            response = client.chat.completions.create(
                **parameters
            )

            elapsed = (
                time.perf_counter() - started
            )

            choice = response.choices[0]

            message = choice.message

            usage = response.usage

            if usage is None:
                raise RuntimeError(
                    "API response did not include token usage"
                )

            generation = {
                "raw_output": message.content or "",
                "input_tokens": usage.prompt_tokens,
                "output_tokens": usage.completion_tokens,
                "latency_seconds": elapsed,
            }

            result = evaluate_sample(
                request,
                expected,
                generation,
            )

            result["sample_index"] = index
            result["actual_model"] = response.model
            result["response_id"] = response.id
            result["finish_reason"] = choice.finish_reason
            result["refusal"] = getattr(
                message,
                "refusal",
                None,
            )

            result["usage"] = usage.model_dump(
                mode="json"
            )

            results.append(result)

            file.write(
                json.dumps(
                    result,
                    ensure_ascii=False,
                ) + "\n"
            )

            file.flush()

            print(
                f"[{index}/{len(cases)}] "
                f"JSON={result['json_valid']} "
                f"Contract={result['contract_valid']} "
                f"Context={result['context_valid']} "
                f"Exact={result['exact_match']} "
                f"Latency={elapsed:.2f}s | "
                f"Input={usage.prompt_tokens} | "
                f"Output={usage.completion_tokens}",
                flush=True,
            )

    metrics = summarize(results)

    # Replace local-model-specific metadata.
    metrics.update({
        "model": args.model,
        "model_revision": None,
        "actual_models": sorted({
            row["actual_model"]
            for row in results
        }),
        "quantization": None,
        "max_new_tokens": None,
        "max_completion_tokens": args.max_completion_tokens,
        "peak_allocated_gpu_mb": None,
        "latency_scope": "end_to_end_api_request",
        "total_input_tokens": sum(
            row["input_tokens"]
            for row in results
        ),
        "total_output_tokens": sum(
            row["output_tokens"]
            for row in results
        ),
        "truncated_outputs": sum(
            row["finish_reason"] == "length"
            for row in results
        ),
        "refusals": sum(
            bool(row["refusal"])
            for row in results
        ),
    })

    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print("\nOPENAI BENCHMARK RESULTS")

    print(json.dumps(metrics, indent=2))

    print(f"\nSaved: {output_dir}")


if __name__ == "__main__":
    main()