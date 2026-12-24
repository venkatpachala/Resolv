
import csv
import json
from pathlib import Path

from resolv_edge.contracts import (
    SupervisorRequest,
    SupervisorPrediction,
)

from resolv_edge.validation import (
    validate_prediction_context,
)


PATH = Path(
    "artifacts/resolv-edge/data/public_annotated.csv"
)


def main():
    valid = 0
    errors = []

    with PATH.open(encoding="utf-8") as file:
        for row in csv.DictReader(file):

            try:
                if row["review_status"] != "human_reviewed":
                    raise ValueError("Unreviewed annotation")

                request = SupervisorRequest.model_validate_json(
                    json.dumps({
                        "message": row["message"],
                        "context": {},
                    })
                )

                prediction = (
                    SupervisorPrediction.model_validate_json(
                        json.dumps({
                            "primary_intent": row["primary_intent"],
                            "secondary_intents": json.loads(
                                row["secondary_intents"]
                            ),
                            "dialogue_act": row["dialogue_act"],
                            "context_relation": row["context_relation"],
                            "request_shape": row["request_shape"],
                            "disposition": row["disposition"],
                            "risk_flags": json.loads(
                                row["risk_flags"]
                            ),
                            "reason_code": row["reason_code"],
                        })
                    )
                )

                validate_prediction_context(
                    request,
                    prediction,
                )

                valid += 1

            except (ValueError, KeyError) as exc:
                errors.append({
                    "id": row.get("id"),
                    "error": str(exc),
                })

    print("Valid records:", valid)
    print("Invalid records:", len(errors))

    for error in errors:
        print(error)

    if errors or valid != 400:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
