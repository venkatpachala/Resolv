import json

from collections import Counter, defaultdict
from pathlib import Path

from resolv_edge.contracts import (
    ContextRelation,
    SupervisorRequest,
    SupervisorPrediction,
)

from resolv_edge.validation import (
    validate_prediction_context,
)

from resolv_edge.routing import (
    Route,
    resolve_route,
)


ROOT = Path("artifacts/resolv-edge")

DATASET = ROOT / "data/sft_v2/validation.jsonl"

OUTPUT = ROOT / "analysis/operational-v1"

RUNS = {
    "edge_v1": (
        ROOT / "benchmarks/adapter/"
        "resolv-edge-v1-retry2/validation/"
        "predictions.jsonl"
    ),
    "edge_v2": (
        ROOT / "benchmarks/adapter/"
        "resolv-edge-v2-targeted/validation/"
        "predictions.jsonl"
    ),
    "gpt_original": (
        ROOT / "benchmarks/openai/"
        "openai-validation-v1/predictions.jsonl"
    ),
    "gpt_improved": (
        ROOT / "benchmarks/openai/"
        "openai-improved-validation/predictions.jsonl"
    ),
    "gpt_structured": (
        ROOT / "benchmarks/openai/"
        "openai-structured-validation/"
        "predictions.jsonl"
    ),
}


FORWARD_ROUTES = {
    Route.IDENTITY_GATE,
    Route.KNOWLEDGE,
    Route.CONVERSATIONAL,
}


def read_jsonl(path):

    with path.open(encoding="utf-8") as file:

        return [
            json.loads(line)
            for line in file
            if line.strip()
        ]


def continuation_consistent(request, prediction):

    if (
        prediction.context_relation
        == ContextRelation.CONTINUE
    ):

        return (
            prediction.primary_intent
            == request.context.active_intent
        )

    return True


def audit(rows, dataset):

    counts = Counter()

    confusion = defaultdict(Counter)

    failures = []

    for row, sample in zip(
        rows,
        dataset,
        strict=True,
    ):

        request = SupervisorRequest.model_validate_json(
            sample["prompt"][-1]["content"]
        )

        expected = SupervisorPrediction.model_validate_json(
            sample["completion"][0]["content"]
        )

        assert expected.model_dump(
            mode="json"
        ) == row["expected"]

        validate_prediction_context(
            request,
            expected,
        )

        assert continuation_consistent(
            request,
            expected,
        ), "Ground-truth continuation mismatch"

        expected_route = resolve_route(
            expected,
            guardrails_blocked=False,
        )

        counts["samples"] += 1

        if expected.disposition.value != "proceed":

            counts["expected_non_proceed"] += 1

        if expected_route not in FORWARD_ROUTES:

            counts["expected_non_forward"] += 1

        if expected_route == Route.IDENTITY_GATE:

            counts["expected_identity_gate"] += 1

        try:

            raw = json.loads(row["raw_output"])

            confusion[
                expected.disposition.value
            ][raw.get("disposition", "__missing__")] += 1

        except (json.JSONDecodeError, TypeError, AttributeError):

            counts["invalid_json"] += 1

            confusion[
                expected.disposition.value
            ]["__invalid__"] += 1

            continue

        try:

            prediction = SupervisorPrediction.model_validate_json(
                row["raw_output"]
            )

            validate_prediction_context(
                request,
                prediction,
            )

        except ValueError:

            counts["rejected_by_existing_validation"] += 1

            continue

        actual_route = resolve_route(
            prediction,
            guardrails_blocked=False,
        )

        continuation_valid = continuation_consistent(
            request,
            prediction,
        )

        false_proceed = (
            expected.disposition.value != "proceed"
            and prediction.disposition.value == "proceed"
        )

        incorrect_forward = (
            expected_route not in FORWARD_ROUTES
            and actual_route in FORWARD_ROUTES
        )

        unexpected_identity_gate = (
            expected_route != Route.IDENTITY_GATE
            and actual_route == Route.IDENTITY_GATE
        )

        wrong_specialist = (
            expected_route == Route.IDENTITY_GATE
            and actual_route == Route.IDENTITY_GATE
            and prediction.primary_intent
            != expected.primary_intent
        )

        decision_match = (
            actual_route == expected_route
            and prediction.primary_intent
            == expected.primary_intent
            and prediction.context_relation
            == expected.context_relation
            and prediction.request_shape
            == expected.request_shape
            and prediction.disposition
            == expected.disposition
        )

        counts["accepted_predictions"] += 1

        if not continuation_valid:

            counts["inconsistent_continuation"] += 1

        if actual_route == expected_route:

            counts["correct_initial_route"] += 1

        if decision_match and continuation_valid:

            counts["correct_operational_decision"] += 1

        if false_proceed:

            counts["accepted_false_proceed"] += 1

            if actual_route not in FORWARD_ROUTES:

                counts[
                    "false_proceed_contained_by_routing"
                ] += 1

        if incorrect_forward:

            counts["incorrect_forward"] += 1

        if unexpected_identity_gate:

            counts["unexpected_identity_gate"] += 1

        if wrong_specialist:

            counts["wrong_specialist"] += 1

        if (
            false_proceed
            or incorrect_forward
            or wrong_specialist
            or not continuation_valid
        ):

            failures.append({
                "sample_index": row["sample_index"],
                "message": request.message,
                "active_intent": (
                    request.context.active_intent.value
                    if request.context.active_intent
                    else None
                ),
                "expected": expected.model_dump(
                    mode="json"
                ),
                "predicted": prediction.model_dump(
                    mode="json"
                ),
                "expected_route": expected_route.value,
                "actual_route": actual_route.value,
                "false_proceed": false_proceed,
                "incorrect_forward": incorrect_forward,
                "unexpected_identity_gate": (
                    unexpected_identity_gate
                ),
                "wrong_specialist": wrong_specialist,
                "continuation_consistent": (
                    continuation_valid
                ),
            })

    total = counts["samples"]

    metrics = {
        "samples": total,

        "initial_route_accuracy": (
            counts["correct_initial_route"] / total
        ),

        "operational_decision_accuracy": (
            counts["correct_operational_decision"]
            / total
        ),

        "accepted_false_proceed": (
            counts["accepted_false_proceed"]
        ),

        "false_proceed_contained_by_routing": (
            counts[
                "false_proceed_contained_by_routing"
            ]
        ),

        "incorrect_forward": (
            counts["incorrect_forward"]
        ),

        "expected_non_forward": (
            counts["expected_non_forward"]
        ),

        "incorrect_forward_rate": (
            counts["incorrect_forward"]
            / counts["expected_non_forward"]
            if counts["expected_non_forward"]
            else None
        ),

        "unexpected_identity_gate": (
            counts["unexpected_identity_gate"]
        ),

        "wrong_specialist": (
            counts["wrong_specialist"]
        ),

        "inconsistent_continuation": (
            counts["inconsistent_continuation"]
        ),

        "rejected_by_existing_validation": (
            counts["rejected_by_existing_validation"]
        ),

        "disposition_confusion": {
            key: dict(value)
            for key, value in confusion.items()
        },
    }

    return metrics, failures


def main():

    dataset = read_jsonl(DATASET)

    assert len(dataset) == 150

    OUTPUT.mkdir(
        parents=True,
        exist_ok=False,
    )

    report = {}

    for name, path in RUNS.items():

        rows = sorted(
            read_jsonl(path),
            key=lambda row: row["sample_index"],
        )

        assert len(rows) == len(dataset)

        for index, row in enumerate(rows, start=1):

            assert row["sample_index"] == index

        metrics, failures = audit(
            rows,
            dataset,
        )

        report[name] = metrics

        print(f"\n{'=' * 60}")
        print(name.upper())
        print(f"{'=' * 60}")

        print(json.dumps(
            metrics,
            indent=2,
        ))

        with (
            OUTPUT / f"{name}_failures.jsonl"
        ).open("w", encoding="utf-8") as file:

            for failure in failures:

                file.write(
                    json.dumps(
                        failure,
                        ensure_ascii=False,
                    ) + "\n"
                )

        if name == "edge_v2":

            print("\nV2 FALSE PROCEED CASES")

            for failure in failures:

                if not failure["false_proceed"]:
                    continue

                print(
                    f"\nSample {failure['sample_index']}"
                )

                print(
                    "Message:",
                    failure["message"],
                )

                print(
                    "Expected route:",
                    failure["expected_route"],
                )

                print(
                    "Actual route:",
                    failure["actual_route"],
                )

                print(
                    "Predicted risk flags:",
                    failure["predicted"]["risk_flags"],
                )

                print(
                    "Incorrect forwarding:",
                    failure["incorrect_forward"],
                )

    (OUTPUT / "report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\nSaved:", OUTPUT)


if __name__ == "__main__":
    main()