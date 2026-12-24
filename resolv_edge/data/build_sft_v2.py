import argparse
import csv
import hashlib
import json
import shutil

from collections import Counter
from pathlib import Path

from resolv_edge.contracts import (
    SupervisorRequest,
    SupervisorPrediction,
)

from resolv_edge.validation import (
    validate_prediction_context,
)

from resolv_edge.data.build_sft_dataset import (
    SYSTEM,
    PROMPT_VERSION,
    compact,
    normalize,
)


BASE = Path("artifacts/resolv-edge/data")

V1 = BASE / "sft_v1"
V2 = BASE / "sft_v2"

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

LIST_FIELDS = {
    "secondary_intents",
    "risk_flags",
}

BATCHES = {
    "a": {
        "draft": BASE / "targeted_v2_a_draft.jsonl",
        "review": BASE / "targeted_v2_a_review.csv",
        "expected": 200,
    },
    "b": {
        "draft": BASE / "targeted_v2_b_draft.jsonl",
        "review": BASE / "targeted_v2_b_review.csv",
        "expected": 200,
    },
}


def sha256(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def input_hash(request):

    return hashlib.sha256(
        compact(normalize(request)).encode("utf-8")
    ).hexdigest()


def read_jsonl(path):

    with path.open(encoding="utf-8") as file:

        return [
            json.loads(line)
            for line in file
            if line.strip()
        ]


def write_jsonl(path, rows):

    with path.open("x", encoding="utf-8") as file:

        for row in rows:

            file.write(
                compact(row) + "\n"
            )


def load_reviews(path):

    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as file:

        rows = list(csv.DictReader(file))

    result = {}

    for row in rows:

        record_id = row["id"]

        if record_id in result:

            raise ValueError(
                f"Duplicate review ID: {record_id}"
            )

        result[record_id] = row

    return result


def import_batch(batch, allow_draft):

    drafts = read_jsonl(batch["draft"])

    reviews = load_reviews(batch["review"])

    assert len(drafts) == batch["expected"]

    assert len(reviews) == batch["expected"]

    draft_ids = {
        row["id"]
        for row in drafts
    }

    if len(draft_ids) != len(drafts):

        raise ValueError("Duplicate draft IDs")

    if draft_ids != set(reviews):

        raise ValueError(
            "Draft and review IDs do not match"
        )

    records = []

    for draft in drafts:

        record_id = draft["id"]

        review = reviews[record_id]

        status = review["review_status"].strip()

        if status not in {
            "human_reviewed",
            "synthetic_draft",
        }:

            raise ValueError(
                f"Invalid review status: "
                f"{record_id}: {status}"
            )

        if status == "synthetic_draft" and not allow_draft:

            raise ValueError(
                f"Unreviewed annotation: {record_id}"
            )

        # Preserve input provenance.
        # Labels can be corrected, but inputs cannot
        # silently change under the same record ID.

        assert review["message"] == draft["input"]["message"]

        assert (
            json.loads(review["context"])
            == draft["input"]["context"]
        )

        assert review["slice"] == draft["slice"]

        assert (
            review["scenario_group"]
            == draft["scenario_group"]
        )

        target = {}

        for field in FIELDS:

            value = review[field]

            if field in LIST_FIELDS:

                target[field] = json.loads(value)

            else:

                target[field] = value.strip()

        request = SupervisorRequest.model_validate_json(
            compact(draft["input"])
        )

        prediction = SupervisorPrediction.model_validate_json(
            compact(target)
        )

        validate_prediction_context(
            request,
            prediction,
        )

        # Qualify the new records against the proposed
        # continuation invariant, without modifying V1.

        if prediction.context_relation.value == "continue":

            if (
                prediction.primary_intent
                != request.context.active_intent
            ):

                raise ValueError(
                    f"Continuation changes intent: "
                    f"{record_id}"
                )

        normalized_target = prediction.model_dump(
            mode="json"
        )

        records.append({
            **draft,
            "input": request.model_dump(
                mode="json"
            ),
            "target": normalized_target,
            "review_status": status,
            "review_notes": review.get(
                "review_notes",
                "",
            ),
            "annotation_changed": (
                normalized_target != draft["target"]
            ),
        })

    return records


def verify_v1():

    manifest = json.loads(
        (V1 / "manifest.json").read_text()
    )

    assert manifest["counts"] == {
        "train": 1000,
        "validation": 150,
        "test": 200,
    }

    for split in ("train", "validation", "test"):

        path = V1 / f"{split}.jsonl"

        expected_hash = manifest[
            "output_sha256"
        ][split]

        actual_hash = sha256(path)

        if actual_hash != expected_hash:

            raise ValueError(
                f"V1 dataset hash mismatch: {split}"
            )

    return manifest


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--allow-targeted-draft",
        action="store_true",
    )

    args = parser.parse_args()

    if V2.exists():

        raise FileExistsError(
            f"V2 already exists: {V2}"
        )

    manifest_v1 = verify_v1()

    original_train = read_jsonl(
        V1 / "train.jsonl"
    )

    assert len(original_train) == 1000

    metadata = {
        split: read_jsonl(
            V1 / f"{split}_metadata.jsonl"
        )
        for split in ("train", "validation", "test")
    }

    for split, rows in metadata.items():

        assert len(rows) == manifest_v1[
            "counts"
        ][split]

    original_metadata = metadata["train"]

    existing_hashes = set()
    existing_ids = set()
    existing_groups = {}

    # Read held-out metadata for overlap checking.
    # Do not inspect or modify its evaluation examples.

    for split, rows in metadata.items():

        for row in rows:

            digest = row["input_sha256"]

            if digest in existing_hashes:

                raise ValueError(
                    f"Duplicate V1 input: {row['id']}"
                )

            if row["id"] in existing_ids:

                raise ValueError(
                    f"Duplicate V1 ID: {row['id']}"
                )

            group = row["scenario_group"]

            if (
                group in existing_groups
                and existing_groups[group] != split
            ):

                raise ValueError(
                    f"V1 scenario group overlap: {group}"
                )

            existing_hashes.add(digest)
            existing_ids.add(row["id"])

            existing_groups[group] = split

    # Confirm train records still align with V1 metadata.

    for row, meta in zip(
        original_train,
        original_metadata,
        strict=True,
    ):

        request = json.loads(
            row["prompt"][-1]["content"]
        )

        assert input_hash(request) == meta["input_sha256"]

        assert row["prompt"][0]["content"] == SYSTEM

    # Import and qualify new annotations.

    targeted = []

    for name, batch in BATCHES.items():

        imported = import_batch(
            batch,
            allow_draft=args.allow_targeted_draft,
        )

        targeted.extend(imported)

        print(
            f"Imported Batch {name.upper()}: "
            f"{len(imported)}"
        )

    assert len(targeted) == 400

    new_train = []
    new_metadata = []

    for row in targeted:

        digest = input_hash(row["input"])

        record_id = row["id"]

        group = row["scenario_group"]

        if digest in existing_hashes:

            raise ValueError(
                f"Duplicate input: {record_id}"
            )

        if record_id in existing_ids:

            raise ValueError(
                f"Duplicate ID: {record_id}"
            )

        if (
            group in existing_groups
            and existing_groups[group] != "train"
        ):

            raise ValueError(
                f"Scenario group leakage: {group}"
            )

        existing_hashes.add(digest)
        existing_ids.add(record_id)
        existing_groups[group] = "train"

        new_train.append({
            "prompt": [
                {
                    "role": "system",
                    "content": SYSTEM,
                },
                {
                    "role": "user",
                    "content": compact(row["input"]),
                },
            ],
            "completion": [
                {
                    "role": "assistant",
                    "content": compact(row["target"]),
                },
            ],
        })

        new_metadata.append({
            "id": record_id,
            "source": row["source"],
            "scenario_group": group,
            "slice": row["slice"],
            "review_status": row["review_status"],
            "input_sha256": digest,
            "annotation_changed": row[
                "annotation_changed"
            ],
        })

    # Preserve V1 training records.
    # The training loop will handle seeded shuffling.

    combined_train = (
        original_train + new_train
    )

    combined_metadata = (
        original_metadata + new_metadata
    )

    assert len(combined_train) == 1400
    assert len(combined_metadata) == 1400

    # Stage the complete dataset before publication.

    staging = BASE / ".sft_v2_staging"

    staging.mkdir(exist_ok=False)

    try:

        write_jsonl(
            staging / "train.jsonl",
            combined_train,
        )

        write_jsonl(
            staging / "train_metadata.jsonl",
            combined_metadata,
        )

        # Preserve the imported annotations and
        # human-review provenance for future audits.

        write_jsonl(
            staging / "targeted_annotations.jsonl",
            targeted,
        )

        # Copy both evaluation splits byte-for-byte.

        for split in ("validation", "test"):

            for suffix in (
                ".jsonl",
                "_metadata.jsonl",
            ):

                filename = f"{split}{suffix}"

                shutil.copyfile(
                    V1 / filename,
                    staging / filename,
                )

                assert (
                    sha256(staging / filename)
                    == sha256(V1 / filename)
                )

        output_hashes = {
            split: sha256(
                staging / f"{split}.jsonl"
            )
            for split in (
                "train",
                "validation",
                "test",
            )
        }

        source_hashes = {}

        for name, batch in BATCHES.items():

            source_hashes[name] = {
                "draft_sha256": sha256(
                    batch["draft"]
                ),
                "review_sha256": sha256(
                    batch["review"]
                ),
            }

        review_counts = Counter(
            row["review_status"]
            for row in combined_metadata
        )

        targeted_review_counts = Counter(
            row["review_status"]
            for row in targeted
        )

        manifest = {
            "dataset_version": "sft_v2",
            "prompt_version": PROMPT_VERSION,
            "counts": {
                "train": 1400,
                "validation": 150,
                "test": 200,
            },
            "parent_dataset": "sft_v1",
            "parent_manifest_sha256": sha256(
                V1 / "manifest.json"
            ),
            "parent_train_sha256": (
                manifest_v1["output_sha256"]["train"]
            ),
            "source_sha256": source_hashes,
            "output_sha256": output_hashes,
            "targeted_annotations_sha256": sha256(
                staging / "targeted_annotations.jsonl"
            ),
            "targeted_records": 400,
            "targeted_review_status": dict(
                targeted_review_counts
            ),
            "targeted_draft_allowed": (
                args.allow_targeted_draft
            ),
            "corrected_annotations": sum(
                row["annotation_changed"]
                for row in targeted
            ),
            "review_status": {
                "train": dict(review_counts),
                "validation": (
                    manifest_v1["review_status"][
                        "validation"
                    ]
                ),
                "test": (
                    manifest_v1["review_status"][
                        "test"
                    ]
                ),
            },
            "validation_unchanged": True,
            "test_unchanged": True,
        }

        (staging / "manifest.json").write_text(
            json.dumps(
                manifest,
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )

        if V2.exists():
            raise FileExistsError(V2)

        staging.rename(V2)

    except Exception:

        shutil.rmtree(
            staging,
            ignore_errors=True,
        )

        raise

    print("\nV2 DATASET MANIFEST")

    print(json.dumps(
        manifest,
        indent=2,
    ))

    print("\nSaved:", V2)


if __name__ == "__main__":
    main()