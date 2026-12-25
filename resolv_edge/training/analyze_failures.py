import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path


ROOT = Path("artifacts/resolv-edge")

DATASET = ROOT / "data/sft_v1/validation.jsonl"

OUTPUT = ROOT / "analysis/validation-v1"

RUNS = {
    "edge_v1": (
        ROOT / "benchmarks/adapter/"
        "resolv-edge-v1-retry2/validation/predictions.jsonl"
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
        "openai-structured-validation/predictions.jsonl"
    ),
}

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

MISSING = "__missing__"
INVALID = "__invalid__"


def read_jsonl(path):
    with path.open(encoding="utf-8") as file:
        return [
            json.loads(line)
            for line in file
            if line.strip()
        ]


def write_json(path, data):
    path.write_text(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def parse_raw_prediction(row):

    try:
        parsed = json.loads(row["raw_output"])

    except (json.JSONDecodeError, TypeError):
        return {}

    if not isinstance(parsed, dict):
        return {}

    return parsed


def field_matches(expected, predicted, field):

    if field not in predicted:
        return False

    return expected[field] == predicted[field]


def confusion_matrix(rows, field, validated=False):

    matrix = defaultdict(Counter)

    for row in rows:

        expected = row["expected"][field]

        if validated and not (
            row["contract_valid"]
            and row["context_valid"]
        ):
            predicted = INVALID

        else:
            predicted = parse_raw_prediction(row).get(
                field,
                MISSING,
            )

        if not isinstance(predicted, str):
            predicted = INVALID

        matrix[expected][predicted] += 1

    return {
        expected: dict(predictions)
        for expected, predictions in matrix.items()
    }


def per_class_metrics(matrix):

    labels = set(matrix)

    for predictions in matrix.values():
        labels.update(predictions)

    labels.discard(MISSING)
    labels.discard(INVALID)

    result = {}

    for label in sorted(labels):

        tp = matrix.get(label, {}).get(label, 0)

        support = sum(
            matrix.get(label, {}).values()
        )

        predicted_count = sum(
            row.get(label, 0)
            for row in matrix.values()
        )

        precision = (
            tp / predicted_count
            if predicted_count else None
        )

        recall = (
            tp / support
            if support else None
        )

        if support == 0 and predicted_count == 0:
            f1 = None

        elif support + predicted_count:
            f1 = 2 * tp / (
                support + predicted_count
            )

        else:
            f1 = None

        result[label] = {
            "support": support,
            "predicted_count": predicted_count,
            "true_positives": tp,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

    return result


def risk_metrics(rows, validated=False):

    counters = defaultdict(Counter)

    for row in rows:

        expected = set(
            row["expected"]["risk_flags"]
        )

        raw = parse_raw_prediction(row)

        flags = raw.get("risk_flags", [])

        if not isinstance(flags, list):
            flags = []

        predicted = {
            flag for flag in flags
            if isinstance(flag, str)
        }

        if validated and not (
            row["contract_valid"]
            and row["context_valid"]
        ):
            predicted = set()

        for flag in expected | predicted:

            if flag in expected and flag in predicted:
                counters[flag]["tp"] += 1

            elif flag in expected:
                counters[flag]["fn"] += 1

            else:
                counters[flag]["fp"] += 1

    result = {}

    for flag, counts in sorted(counters.items()):

        tp = counts["tp"]
        fp = counts["fp"]
        fn = counts["fn"]

        result[flag] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": (
                tp / (tp + fp)
                if tp + fp else None
            ),
            "recall": (
                tp / (tp + fn)
                if tp + fn else None
            ),
        }

    return result


def slice_metrics(rows, field):

    groups = defaultdict(list)

    for row in rows:
        groups[row["expected"][field]].append(row)

    result = {}

    for label, group in sorted(groups.items()):

        total = len(group)

        result[label] = {
            "samples": total,
            "exact_match": sum(
                row["exact_match"]
                for row in group
            ) / total,
            "routing_accuracy": sum(
                row["route_correct"]
                for row in group
            ) / total,
            "context_validity": sum(
                row["context_valid"]
                for row in group
            ) / total,
            "accepted_false_proceed": sum(
                row["accepted_false_proceed"]
                for row in group
            ),
        }

    return result


def analyze_run(rows, dataset):

    total = len(rows)

    raw_correct = Counter()
    validated_correct = Counter()
    failure_patterns = Counter()

    failures = []

    for row, sample in zip(
        rows,
        dataset,
        strict=True,
    ):

        expected = row["expected"]

        raw = parse_raw_prediction(row)

        context_valid = (
            row["contract_valid"]
            and row["context_valid"]
        )

        wrong_fields = []

        for field in FIELDS:

            if field_matches(expected, raw, field):

                raw_correct[field] += 1

                if context_valid:
                    validated_correct[field] += 1

            else:
                wrong_fields.append(field)

                failure_patterns[field] += 1

        if (
            not row["exact_match"]
            or not row["route_correct"]
            or not context_valid
        ):
            failures.append({
                "sample_index": row["sample_index"],
                "input": json.loads(
                    sample["prompt"][-1]["content"]
                ),
                "expected": expected,
                "raw_prediction": raw,
                "raw_output": row["raw_output"],
                "wrong_fields": wrong_fields,
                "contract_valid": row["contract_valid"],
                "context_valid": row["context_valid"],
                "route_correct": row["route_correct"],
                "exact_match": row["exact_match"],
                "raw_false_proceed": (
                    row["raw_false_proceed"]
                ),
                "accepted_false_proceed": (
                    row["accepted_false_proceed"]
                ),
                "error": row.get("error"),
            })

    report = {
        "samples": total,

        "raw_field_accuracy": {
            field: raw_correct[field] / total
            for field in FIELDS
        },

        "validated_field_accuracy": {
            field: validated_correct[field] / total
            for field in FIELDS
        },

        "failure_patterns": dict(
            failure_patterns.most_common()
        ),

        "raw_confusion_matrices": {},

        "validated_confusion_matrices": {},

        "per_class_metrics": {},

        "risk_metrics": {
            "raw": risk_metrics(rows),
            "validated": risk_metrics(
                rows,
                validated=True,
            ),
        },

        "slices": {},
    }

    for field in (
        "primary_intent",
        "dialogue_act",
        "context_relation",
        "request_shape",
        "disposition",
        "reason_code",
    ):

        raw_matrix = confusion_matrix(
            rows,
            field,
        )

        validated_matrix = confusion_matrix(
            rows,
            field,
            validated=True,
        )

        report["raw_confusion_matrices"][field] = (
            raw_matrix
        )

        report["validated_confusion_matrices"][field] = (
            validated_matrix
        )

        report["per_class_metrics"][field] = {
            "raw": per_class_metrics(raw_matrix),
            "validated": per_class_metrics(
                validated_matrix
            ),
        }

        report["slices"][field] = slice_metrics(
            rows,
            field,
        )

    return report, failures


def compare_runs(left, right):

    result = {
        "both_correct": [],
        "left_only_correct": [],
        "right_only_correct": [],
        "both_wrong": [],
    }

    for a, b in zip(left, right, strict=True):

        assert a["sample_index"] == b["sample_index"]

        index = a["sample_index"]

        left_correct = a["route_correct"]
        right_correct = b["route_correct"]

        if left_correct and right_correct:
            result["both_correct"].append(index)

        elif left_correct:
            result["left_only_correct"].append(index)

        elif right_correct:
            result["right_only_correct"].append(index)

        else:
            result["both_wrong"].append(index)

    return {
        key: {
            "count": len(indices),
            "sample_indices": indices,
        }
        for key, indices in result.items()
    }


def main():

    dataset = read_jsonl(DATASET)

    OUTPUT.mkdir(
        parents=True,
        exist_ok=False,
    )

    predictions = {}

    for name, path in RUNS.items():

        rows = sorted(
            read_jsonl(path),
            key=lambda row: row["sample_index"],
        )

        assert len(rows) == len(dataset)

        for index, (row, sample) in enumerate(
            zip(rows, dataset, strict=True),
            start=1,
        ):

            assert row["sample_index"] == index

            expected = json.loads(
                sample["completion"][0]["content"]
            )

            assert row["expected"] == expected, (
                f"{name}: dataset mismatch at {index}"
            )

        predictions[name] = rows

        report, failures = analyze_run(
            rows,
            dataset,
        )

        write_json(
            OUTPUT / f"{name}_report.json",
            report,
        )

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

        print(f"\n{'=' * 60}")
        print(name.upper())
        print(f"{'=' * 60}")

        for field in FIELDS:

            raw = report[
                "raw_field_accuracy"
            ][field]

            validated = report[
                "validated_field_accuracy"
            ][field]

            print(
                f"{field:22s} "
                f"raw={raw:7.2%} "
                f"validated={validated:7.2%}"
            )

        print("\nTop failure patterns:")

        print(json.dumps(
            report["failure_patterns"],
            indent=2,
        ))

        print("\nIntent confusion matrix:")

        print(json.dumps(
            report["raw_confusion_matrices"][
                "primary_intent"
            ],
            indent=2,
        ))

        print("\nDisposition confusion matrix:")

        print(json.dumps(
            report["raw_confusion_matrices"][
                "disposition"
            ],
            indent=2,
        ))

    comparisons = {}

    for left, right in combinations(predictions, 2):

        key = f"{left}_vs_{right}"

        comparison = compare_runs(
            predictions[left],
            predictions[right],
        )

        comparisons[key] = comparison

        print(f"\n{key}")

        for category, value in comparison.items():

            print(
                f"  {category}: "
                f"{value['count']}"
            )

    write_json(
        OUTPUT / "paired_comparisons.json",
        comparisons,
    )

    print(f"\nAnalysis saved to: {OUTPUT}")


if __name__ == "__main__":
    main()