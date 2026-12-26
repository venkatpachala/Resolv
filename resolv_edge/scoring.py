"""Model-independent historical scoring; no inference/training dependencies."""
import json
import math
import statistics
from collections import Counter
from .artifacts import BASE_MODEL as MODEL_ID, BASE_REVISION as REVISION
MAX_NEW_TOKENS = 128
from .contracts import SupervisorPrediction
from .validation import validate_prediction_context
from .routing import resolve_route

FIELDS = ('primary_intent', 'secondary_intents', 'dialogue_act', 'context_relation', 'request_shape', 'disposition', 'risk_flags', 'reason_code')

def read_jsonl(path):
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]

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

def summarize(results, peak_allocated_gpu_mb=None):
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
            peak_allocated_gpu_mb
        ),
        "errors": dict(
            Counter(
                row["error"].split(":")[0]
                for row in results
                if row["error"]
            )
        ),
    }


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
