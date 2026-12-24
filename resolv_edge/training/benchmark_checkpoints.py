import argparse
import hashlib
import json
import subprocess
import sys

from pathlib import Path

from resolv_edge.training.audit_operational import (
    audit,
    read_jsonl,
)


ROOT = Path("artifacts/resolv-edge")

MODEL_ROOT = ROOT / "models"

SOURCE_RUN = "resolv-edge-v2-targeted"

SOURCE_DIR = MODEL_ROOT / SOURCE_RUN

DATA_DIR = ROOT / "data/sft_v2"

OUTPUT = ROOT / "analysis/checkpoint-selection"


def locate_adapter(checkpoint):

    candidates = (
        checkpoint,
        checkpoint / "adapter",
    )

    for candidate in candidates:

        if (
            (candidate / "adapter_config.json").exists()
            and (
                candidate / "adapter_model.safetensors"
            ).exists()
        ):

            return candidate.resolve()

    raise FileNotFoundError(
        f"No adapter found in {checkpoint}"
    )


def verify_dataset(config):

    for split in ("train", "validation"):

        actual = hashlib.sha256(
            (DATA_DIR / f"{split}.jsonl").read_bytes()
        ).hexdigest()

        expected = config[f"{split}_sha256"]

        assert actual == expected, (
            f"Dataset mismatch: {split}"
        )


def create_checkpoint_alias(step, config):

    source = locate_adapter(
        SOURCE_DIR / f"checkpoint-step-{step}"
    )

    alias_name = f"resolv-edge-v2-step-{step}"

    alias_dir = MODEL_ROOT / alias_name

    alias_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    # Reference the immutable existing checkpoint.
    # Do not duplicate or alter model weights.

    (alias_dir / "adapter").symlink_to(
        source,
        target_is_directory=True,
    )

    snapshot_config = {
        **config,

        "source_training_run": SOURCE_RUN,

        "artifact_type": "intermediate_checkpoint",

        "checkpoint_step": step,

        "checkpoint_adapter": str(source),
    }

    (alias_dir / "run_config.json").write_text(
        json.dumps(
            snapshot_config,
            indent=2,
        ),
        encoding="utf-8",
    )

    return alias_name


def benchmark_checkpoint(alias_name):

    # Separate process so the CUDA context is released
    # after each checkpoint benchmark.

    script = '''
import sys

from pathlib import Path

import resolv_edge.training.benchmark_adapter as b

assert hasattr(b, "DATA_DIR")

b.DATA_DIR = Path(sys.argv[2])

sys.argv = [
    "benchmark_adapter",
    "--run",
    sys.argv[1],
    "--split",
    "validation",
]

b.main()
'''

    subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            alias_name,
            str(DATA_DIR),
        ],
        check=True,
    )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--steps",
        nargs="+",
        type=int,
        default=[100, 125, 150],
    )

    args = parser.parse_args()

    config = json.loads(
        (SOURCE_DIR / "run_config.json").read_text()
    )

    assert config["dataset_version"] == "sft_v2"

    verify_dataset(config)

    dataset = read_jsonl(
        DATA_DIR / "validation.jsonl"
    )

    assert len(dataset) == 150

    OUTPUT.mkdir(
        parents=True,
        exist_ok=True,
    )

    for step in args.steps:

        print(f"\nBENCHMARKING CHECKPOINT {step}")

        alias_name = create_checkpoint_alias(
            step,
            config,
        )

        benchmark_checkpoint(alias_name)

        benchmark_dir = (
            ROOT / "benchmarks/adapter"
            / alias_name
            / "validation"
        )

        rows = sorted(
            read_jsonl(
                benchmark_dir / "predictions.jsonl"
            ),
            key=lambda row: row["sample_index"],
        )

        assert len(rows) == len(dataset)

        assert [
            row["sample_index"]
            for row in rows
        ] == list(range(1, 151))

        operational, failures = audit(
            rows,
            dataset,
        )

        benchmark = json.loads(
            (
                benchmark_dir / "metrics.json"
            ).read_text()
        )

        report = {
            "checkpoint_step": step,
            "source_training_run": SOURCE_RUN,
            "benchmark": benchmark,
            "operational": operational,
        }

        with (
            OUTPUT / f"step-{step}-report.json"
        ).open("x", encoding="utf-8") as file:

            json.dump(
                report,
                file,
                indent=2,
            )

        with (
            OUTPUT / f"step-{step}-failures.jsonl"
        ).open("x", encoding="utf-8") as file:

            for failure in failures:

                file.write(
                    json.dumps(
                        failure,
                        ensure_ascii=False,
                    ) + "\n"
                )

        print("\nCHECKPOINT SUMMARY")

        print(json.dumps({
            "checkpoint": step,
            "routing_accuracy": (
                benchmark["routing_accuracy"]
            ),
            "operational_decision_accuracy": (
                operational[
                    "operational_decision_accuracy"
                ]
            ),
            "incorrect_forward": (
                operational["incorrect_forward"]
            ),
            "wrong_specialist": (
                operational["wrong_specialist"]
            ),
            "risk_precision": (
                benchmark["risk_flags"]["precision"]
            ),
            "risk_recall": (
                benchmark["risk_flags"]["recall"]
            ),
        }, indent=2))


if __name__ == "__main__":
    main()