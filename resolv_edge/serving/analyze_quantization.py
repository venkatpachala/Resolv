import json

from collections import Counter
from pathlib import Path


ROOT = Path("artifacts/resolv-edge")

BENCHMARKS = ROOT / "benchmarks/llamacpp"

DATASET = ROOT / "data/sft_v2/validation.jsonl"

OUTPUT = ROOT / "analysis/quantization-v1"


def read_jsonl(path):

    return [

        json.loads(line)

        for line in path.read_text().splitlines()

        if line.strip()

    ]


def parse_output(value):

    try:

        return json.loads(value)

    except (ValueError, TypeError):

        return None


def main():

    dataset = read_jsonl(DATASET)

    reference = read_jsonl(
        BENCHMARKS / "bf16/predictions.jsonl"
    )

    assert len(dataset) == len(reference) == 150

    OUTPUT.mkdir(
        parents=True,
        exist_ok=False,
    )

    reports = {}

    for variant in ["q8_0", "q6_k", "q4_k_m"]:

        rows = read_jsonl(
            BENCHMARKS / variant / "predictions.jsonl"
        )

        transitions = Counter()

        field_changes = Counter()

        changed_cases = []

        new_false_proceeds = []

        resolved_false_proceeds = []

        new_contract_failures = []

        for base, quant in zip(
            reference,
            rows,
            strict=True,
        ):

            index = base["sample_index"]

            assert index == quant["sample_index"]

            assert base["expected"] == quant["expected"]

            request = json.loads(
                dataset[index - 1]["prompt"][-1]["content"]
            )

            expected = base["expected"]

            before = parse_output(base["raw_output"])

            after = parse_output(quant["raw_output"])

            base_route = bool(base["route_correct"])

            quant_route = bool(quant["route_correct"])

            transitions[
                f"{base_route}_to_{quant_route}"
            ] += 1

            changed_fields = []

            if isinstance(before, dict) and isinstance(after, dict):

                for field in expected:

                    if before.get(field) != after.get(field):

                        changed_fields.append(field)

                        field_changes[field] += 1

            case = {

                "sample_index": index,

                "message": request["message"],

                "expected": expected,

                "bf16_prediction": before,

                "quantized_prediction": after,

                "bf16_route_correct": base_route,

                "quantized_route_correct": quant_route,

                "changed_fields": changed_fields,

                "bf16_error": base.get("error"),

                "quantized_error": quant.get("error"),

            }

            if before != after:

                changed_cases.append(case)

            if (
                not base["accepted_false_proceed"]
                and quant["accepted_false_proceed"]
            ):

                new_false_proceeds.append(case)

            if (
                base["accepted_false_proceed"]
                and not quant["accepted_false_proceed"]
            ):

                resolved_false_proceeds.append(case)

            if (
                base["contract_valid"]
                and not quant["contract_valid"]
            ):

                new_contract_failures.append(case)

        summary = {

            "samples": len(rows),

            "changed_predictions": len(changed_cases),

            "route_transitions": dict(transitions),

            "field_changes": dict(field_changes),

            "new_false_proceed_count": len(
                new_false_proceeds
            ),

            "removed_accepted_false_proceed_count": len(
                resolved_false_proceeds
            ),

            "new_contract_failure_count": len(
                new_contract_failures
            ),

        }

        reports[variant] = summary

        report = {

            "summary": summary,

            "changed_cases": changed_cases,

            "new_false_proceeds": new_false_proceeds,

            "removed_accepted_false_proceeds": resolved_false_proceeds,

            "new_contract_failures": new_contract_failures,

        }

        (OUTPUT / f"{variant}.json").write_text(
            json.dumps(report, indent=2)
        )

        print("\n" + "=" * 60)

        print(variant.upper())

        print("=" * 60)

        print(json.dumps(summary, indent=2))

        for case in new_false_proceeds:

            print("\nNEW FALSE PROCEED")

            print(json.dumps(case, indent=2))

    (OUTPUT / "summary.json").write_text(
        json.dumps(reports, indent=2)
    )

    print("\nSaved:", OUTPUT)


if __name__ == "__main__":

    main()