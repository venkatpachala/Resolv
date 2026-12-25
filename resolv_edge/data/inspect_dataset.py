
from collections import Counter

from datasets import load_dataset
from huggingface_hub import HfApi


DATASET_ID = (
    "bitext/"
    "Bitext-customer-support-llm-chatbot-training-dataset"
)


def main():
    api = HfApi()

    info = api.dataset_info(DATASET_ID)
    revision = info.sha

    print("Dataset revision:", revision)

    dataset = load_dataset(
        DATASET_ID,
        revision=revision,
        split="train",
    )

    print("\nDataset structure:")
    print(dataset)

    print("\nColumns:")
    print(dataset.column_names)

    print("\nTotal samples:", len(dataset))

    print("\nIntent distribution:")

    counts = Counter(dataset["intent"])

    for intent, count in counts.most_common():
        print(f"{intent}: {count}")

    print("\nSample for every intent:")

    seen = set()

    for row in dataset:
        intent = row["intent"]

        if intent in seen:
            continue

        seen.add(intent)

        print("\n" + "-" * 60)
        print("Intent:", intent)
        print("Category:", row["category"])
        print("Instruction:", row["instruction"])


if __name__ == "__main__":
    main()
