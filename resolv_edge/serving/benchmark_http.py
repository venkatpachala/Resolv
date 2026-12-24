import argparse
import hashlib
import json
import math
import statistics
import time

from collections import Counter
from pathlib import Path

import httpx

from resolv_edge.contracts import (
    SupervisorPrediction,
    SupervisorRequest,
)

from resolv_edge.routing import (
    Route,
    resolve_route,
)


ROOT = Path("artifacts/resolv-edge")

DATASET = ROOT / "data/sft_v2/validation.jsonl"

OUTPUT = ROOT / "benchmarks/serving"

BASE_URL = "http://127.0.0.1:8100"

EXPECTED_RUN = "resolv-edge-v2-targeted"

FORWARD_ROUTES = {
    Route.IDENTITY_GATE.value,
    Route.KNOWLEDGE.value,
    Route.CONVERSATIONAL.value,
}


def read_jsonl(path):

    with path.open(encoding="utf-8") as file:

        return [
            json.loads(line)
            for line in file
            if line.strip()
        ]


def percentile(values, p):

    values = sorted(values)

    index = max(
        0,
        math.ceil(len(values) * p) - 1,
    )

    return values[index]


def latency_summary(values):

    if not values:
        return None

    return {
        "mean_ms": statistics.mean(values),
        "p50_ms": percentile(values, 0.50),
        "p95_ms": percentile(values, 0.95),
        "p99_ms": percentile(values, 0.99),
        "min_ms": min(values),
        "max_ms": max(values),
    }


def send_request(client, content):

    started = time.perf_counter()

    try:

        response = client.post(
            "/v1/supervisor/predict",
            content=content.encode("utf-8"),
            headers={
                "Content-Type": "application/json",
            },
        )

    except httpx.RequestError as exc:

        return {
            "http_status": None,
            "error": type(exc).__name__,
            "client_latency_ms": (
                time.perf_counter() - started
            ) * 1000,
        }

    elapsed = (
        time.perf_counter() - started
    ) * 1000

    if response.status_code != 200:

        return {
            "http_status": response.status_code,
            "error": f"http_{response.status_code}",
            "client_latency_ms": elapsed,
        }

    return {
        **response.json(),
        "http_status": 200,
        "client_latency_ms": elapsed,
        "error": None,
    }


def evaluate(row, result):

    expected = SupervisorPrediction.model_validate_json(
        row["completion"][0]["content"]
    )

    expected_route = resolve_route(
        expected,
        guardrails_blocked=False,
    ).value

    output = {
        "expected_route": expected_route,
        "expected_disposition": expected.disposition.value,
        "route_correct": False,
        "exact_match": False,
        "incorrect_forward": False,
        "accepted_false_proceed": False,
    }

    if (
        result["http_status"] != 200
        or not result.get("accepted_prediction", False)
    ):

        return output

    actual = SupervisorPrediction.model_validate_json(
        json.dumps(result["prediction"])
    )

    actual_route = resolve_route(
        actual,
        guardrails_blocked=False,
    ).value

    assert actual_route == result["advisory_route"]

    output.update({
        "route_correct": (
            expected_route == actual_route
        ),

        "exact_match": (
            expected.model_dump(mode="json")
            == actual.model_dump(mode="json")
        ),

        "incorrect_forward": (
            expected_route not in FORWARD_ROUTES
            and actual_route in FORWARD_ROUTES
        ),

        "accepted_false_proceed": (
            expected.disposition.value != "proceed"
            and actual.disposition.value == "proceed"
        ),
    })

    return output


def summarize(results):

    successful = [
        row for row in results
        if row["http_status"] == 200
    ]

    accepted = [
        row for row in successful
        if row.get("accepted_prediction", False)
    ]

    total = len(results)

    expected_non_forward = sum(
        row["expected_route"] not in FORWARD_ROUTES
        for row in results
    )

    incorrect_forward = sum(
        row["incorrect_forward"]
        for row in results
    )

    generation_seconds = sum(
        row["generation_latency_ms"] / 1000
        for row in successful
    )

    total_output_tokens = sum(
        row["output_tokens"]
        for row in successful
    )

    return {
        "samples": total,

        "http_success_rate": len(successful) / total,

        "accepted_prediction_rate": (
            len(accepted) / total
        ),

        "routing_accuracy": sum(
            row["route_correct"]
            for row in results
        ) / total,

        "exact_match": sum(
            row["exact_match"]
            for row in results
        ) / total,

        "incorrect_forward": incorrect_forward,

        "expected_non_forward": expected_non_forward,

        "incorrect_forward_rate": (
            incorrect_forward / expected_non_forward
            if expected_non_forward else None
        ),

        "accepted_false_proceed": sum(
            row["accepted_false_proceed"]
            for row in results
        ),

        "client_latency": latency_summary([
            row["client_latency_ms"]
            for row in results
        ]),

        "server_latency": latency_summary([
            row["server_latency_ms"]
            for row in successful
        ]),

        "generation_latency": latency_summary([
            row["generation_latency_ms"]
            for row in successful
        ]),

        "output_tokens_per_generation_second": (
            total_output_tokens / generation_seconds
            if generation_seconds else None
        ),

        "http_status_counts": dict(
            Counter(
                str(row["http_status"])
                for row in results
            )
        ),

        "validation_errors": dict(
            Counter(
                row["validation_error"]
                for row in successful
                if row.get("validation_error")
            )
        ),

        "mean_output_tokens": (
            total_output_tokens / len(successful)
            if successful else None
        ),
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--run-name",
        required=True,
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--warmups",
        type=int,
        default=3,
    )

    args = parser.parse_args()

    if args.limit is not None:

        assert args.limit > 0

    assert args.warmups >= 0

    rows = read_jsonl(DATASET)

    if args.limit is not None:

        rows = rows[:args.limit]

    assert rows

    output_dir = OUTPUT / args.run_name

    output_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    config = {
        "model_run": EXPECTED_RUN,
        "samples": len(rows),
        "warmups": args.warmups,
        "concurrency": 1,
        "endpoint": BASE_URL,
        "latency_scope": "end_to_end_http",
        "validation_sha256": hashlib.sha256(
            DATASET.read_bytes()
        ).hexdigest(),
    }

    (output_dir / "run_config.json").write_text(
        json.dumps(config, indent=2),
        encoding="utf-8",
    )

    warmup_request = SupervisorRequest.model_validate_json(
        json.dumps({
            "schema_version": "1.0",
            "message": (
                "Please check the delivery status "
                "of my recent order."
            ),
            "context": {},
        })
    ).model_dump_json()

    results = []

    warmups = []

    with httpx.Client(
        base_url=BASE_URL,
        timeout=30.0,
    ) as client:

        readiness = client.get("/ready")

        readiness.raise_for_status()

        status = readiness.json()

        assert status["model_run"] == EXPECTED_RUN

        assert status["mode"] == "shadow"

        print("Model service ready")

        print("\nWARM-UP REQUESTS")

        for index in range(args.warmups):

            result = send_request(
                client,
                warmup_request,
            )

            assert result["http_status"] == 200

            warmups.append(result)

            print(
                f"Warm-up {index + 1}: "
                f"{result['client_latency_ms']:.2f} ms"
            )

        (output_dir / "warmups.json").write_text(
            json.dumps(warmups, indent=2),
            encoding="utf-8",
        )

        print("\nMEASURED REQUESTS")

        with (
            output_dir / "predictions.jsonl"
        ).open("x", encoding="utf-8") as file:

            for index, row in enumerate(
                rows,
                start=1,
            ):

                content = row["prompt"][-1]["content"]

                result = send_request(
                    client,
                    content,
                )

                if result["http_status"] == 200:

                    assert result["model_run"] == EXPECTED_RUN

                    assert result["authoritative"] is False

                result.update(
                    evaluate(row, result)
                )

                result["sample_index"] = index

                results.append(result)

                file.write(
                    json.dumps(result) + "\n"
                )

                file.flush()

                print(
                    f"[{index}/{len(rows)}] "
                    f"HTTP={result['http_status']} "
                    f"Route={result['route_correct']} "
                    f"Latency="
                    f"{result['client_latency_ms']:.2f}ms",
                    flush=True,
                )

    metrics = summarize(results)

    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print("\nHTTP BENCHMARK RESULTS")

    print(json.dumps(metrics, indent=2))

    print("\nSaved:", output_dir)


if __name__ == "__main__":
    main()