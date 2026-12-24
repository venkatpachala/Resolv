import argparse
import json
import re
from pathlib import Path

from resolv_edge.contracts import (
    SupervisorRequest,
    SupervisorPrediction,
)

from resolv_edge.training.benchmark_base import (
    read_jsonl,
    evaluate_sample,
)


ROOT = Path("artifacts/resolv-edge")

DATASET = ROOT / "data/sft_v1/validation.jsonl"


def normalize_output(raw_output):

    text = raw_output.strip()

    # Remove only a complete enclosing markdown fence.
    match = re.fullmatch(
        r"```(?:json)?\s*(.*?)\s*```",
        text,
        flags=re.DOTALL | re.IGNORECASE,
    )

    if match:
        return match.group(1).strip()

    return text


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--variant",
        choices=["base", "tuned"],
        required=True,
    )

    args = parser.parse_args()

    if args.variant == "base":

        source = (
            ROOT / "benchmarks/base/validation"
        )

    else:

        source = (
            ROOT
            / "benchmarks/adapter"
            / "resolv-edge-v1-retry2/validation"
        )

    destination = (
        ROOT
        / "benchmarks"
        / "normalized"
        / args.variant
    )

    rows = read_jsonl(DATASET)

    predictions = read_jsonl(
        source / "predictions.jsonl"
    )

    assert len(rows) == len(predictions)

    results = []
    normalized_count = 0

    for row, previous in zip(
        rows,
        predictions,
        strict=True,
    ):

        request = SupervisorRequest.model_validate_json(
            row["prompt"][-1]["content"]
        )

        expected = SupervisorPrediction.model_validate_json(
            row["completion"][0]["content"]
        )

        assert (
            expected.model_dump(mode="json")
            == previous["expected"]
        )

        original = previous["raw_output"]

        normalized = normalize_output(original)

        changed = original.strip() != normalized

        normalized_count += int(changed)

        generation = {
            "raw_output": normalized,
            "input_tokens": previous["input_tokens"],
            "output_tokens": previous["output_tokens"],
            "latency_seconds": previous["latency_seconds"],
        }

        result = evaluate_sample(
            request,
            expected,
            generation,
        )

        result["original_output"] = original
        result["format_normalized"] = changed
        result["sample_index"] = previous["sample_index"]

        results.append(result)

    n = len(results)

    metrics = {
        "variant": args.variant,
        "samples": n,
        "normalized_outputs": normalized_count,
    }

    for key in [
        "json_valid",
        "contract_valid",
        "context_valid",
        "exact_match",
        "route_correct",
    ]:
        metrics[key] = (
            sum(bool(row[key]) for row in results) / n
        )

    metrics["raw_false_proceed_count"] = sum(
        row["raw_false_proceed"]
        for row in results
    )

    metrics["accepted_false_proceed_count"] = sum(
        row["accepted_false_proceed"]
        for row in results
    )

    destination.mkdir(
        parents=True,
        exist_ok=False,
    )

    (destination / "metrics.json").write_text(
        json.dumps(metrics, indent=2)
    )

    with (destination / "predictions.jsonl").open("w") as f:

        for result in results:
            f.write(json.dumps(result) + "\n")

    print(json.dumps(metrics, indent=2))

    print(f"\nSaved: {destination}")


if __name__ == "__main__":
    main()