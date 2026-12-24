
import csv
from collections import Counter
from pathlib import Path

from datasets import load_dataset


DATASET_ID = (
    "bitext/"
    "Bitext-customer-support-llm-chatbot-training-dataset"
)

REVISION = "430d1a89bd93bd1fa23c16f29dd53e73f0087443"

OUTPUT = Path(
    "artifacts/resolv-edge/data/public_candidates.csv"
)

SEED = 42
SAMPLES_PER_INTENT = 40


# Suggestions only: not automatically accepted labels.
MAPPING = {
    "cancel_order": ("cancel", "proceed"),
    "track_order": ("track", "proceed"),
    "get_refund": ("refund", "proceed"),
    "check_refund_policy": ("policy_query", "proceed"),
    "check_cancellation_fee": ("policy_query", "proceed"),
    "delivery_options": ("policy_query", "proceed"),
    "delivery_period": ("track", "proceed"),
    "contact_human_agent": ("unknown", "escalate"),
    "track_refund": ("unknown", "defer"),
    "change_shipping_address": ("unknown", "defer"),
}


def normalize(text: str) -> str:
    return " ".join(text.lower().split())


def main():
    dataset = load_dataset(
        DATASET_ID,
        revision=REVISION,
        split="train",
    )

    dataset = dataset.add_column(
        "source_index",
        list(range(len(dataset))),
    )

    dataset = dataset.shuffle(seed=SEED)

    selected = []
    counts = Counter()
    seen = set()

    for row in dataset:
        source_intent = row["intent"]

        if source_intent not in MAPPING:
            continue

        if counts[source_intent] >= SAMPLES_PER_INTENT:
            continue

        message = row["instruction"].strip()
        normalized = normalize(message)

        if not message or normalized in seen:
            continue

        seen.add(normalized)

        intent, disposition = MAPPING[source_intent]

        selected.append({
            "id": f"bitext-{row['source_index']}",
            "source_revision": REVISION,
            "source_intent": source_intent,
            "source_flags": row["flags"],
            "message": message,
            "primary_intent": intent,
            "secondary_intents": "[]",
            "dialogue_act": "",
            "context_relation": "",
            "request_shape": "",
            "disposition": disposition,
            "risk_flags": "",
            "reason_code": "",
            "review_status": "pending",
        })

        counts[source_intent] += 1

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    if not selected:
        raise RuntimeError("No candidates selected")

    with OUTPUT.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=selected[0].keys(),
        )

        writer.writeheader()
        writer.writerows(selected)

    print("Candidate dataset:", OUTPUT)
    print("Total candidates:", len(selected))

    print("\nSource distribution:")

    for intent, count in counts.items():
        print(f"{intent}: {count}")


if __name__ == "__main__":
    main()
