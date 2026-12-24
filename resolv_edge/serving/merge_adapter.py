import hashlib
import json
import shutil
import time

from pathlib import Path

import torch

from peft import PeftModel

from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
)


ROOT = Path("artifacts/resolv-edge")

RUN_NAME = "resolv-edge-v2-targeted"

MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"

REVISION = (
    "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
)

RUN_DIR = ROOT / "models" / RUN_NAME

ADAPTER_DIR = RUN_DIR / "adapter"

OUTPUT = ROOT / "exports/resolv-edge-v2-merged-bf16"


def sha256(path):

    digest = hashlib.sha256()

    with path.open("rb") as file:

        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b"",
        ):

            digest.update(chunk)

    return digest.hexdigest()


def main():

    if OUTPUT.exists():

        raise FileExistsError(OUTPUT)

    config = json.loads(
        (RUN_DIR / "run_config.json").read_text()
    )

    assert config["base_model"] == MODEL_ID

    assert config["base_model_revision"] == REVISION

    assert config["dataset_version"] == "sft_v2"

    adapter_weights = (
        ADAPTER_DIR / "adapter_model.safetensors"
    )

    assert adapter_weights.is_file()

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    staging = OUTPUT.with_name(
        OUTPUT.name + ".staging"
    )

    staging.mkdir(exist_ok=False)

    started = time.perf_counter()

    try:

        print("Loading original BF16 base model...")

        base_model = AutoModelForCausalLM.from_pretrained(
            MODEL_ID,
            revision=REVISION,
            dtype=torch.bfloat16,
            device_map={"": "cpu"},
            low_cpu_mem_usage=True,
            local_files_only=True,
        )

        print("Loading tokenizer...")

        tokenizer = AutoTokenizer.from_pretrained(
            ADAPTER_DIR,
            local_files_only=True,
        )

        print("Loading trained V2 adapter...")

        model = PeftModel.from_pretrained(
            base_model,
            ADAPTER_DIR,
            is_trainable=False,
        )

        model.eval()

        print("Merging LoRA weights...")

        with torch.no_grad():

            merged_model = model.merge_and_unload(
                safe_merge=True,
            )

        assert not any(
            "lora_A" in name or "lora_B" in name
            for name, _ in merged_model.named_parameters()
        )

        print("Saving standalone merged model...")

        merged_model.save_pretrained(
            staging,
            safe_serialization=True,
            max_shard_size="2GB",
        )

        tokenizer.save_pretrained(staging)

        files = {}

        for path in sorted(staging.iterdir()):

            if path.is_file():

                files[path.name] = {
                    "bytes": path.stat().st_size,
                    "sha256": sha256(path),
                }

        elapsed = time.perf_counter() - started

        manifest = {
            "model_run": RUN_NAME,
            "base_model": MODEL_ID,
            "base_model_revision": REVISION,
            "dataset_version": (
                config["dataset_version"]
            ),
            "train_sha256": config["train_sha256"],
            "adapter_sha256": sha256(adapter_weights),
            "export_format": "huggingface_safetensors",
            "export_dtype": "bfloat16",
            "lora_merged": True,
            "merge_device": "cpu",
            "export_seconds": elapsed,
            "files": files,
        }

        (staging / "export_manifest.json").write_text(
            json.dumps(manifest, indent=2),
            encoding="utf-8",
        )

        staging.rename(OUTPUT)

    except Exception:

        shutil.rmtree(
            staging,
            ignore_errors=True,
        )

        raise

    print("\nMERGE COMPLETED")

    print(json.dumps({
        "output": str(OUTPUT),
        "export_seconds": elapsed,
        "total_size_gib": (
            sum(
                item["bytes"]
                for item in files.values()
            ) / 1024**3
        ),
    }, indent=2))

    print(
        "\nOriginal adapter preserved:",
        ADAPTER_DIR,
    )


if __name__ == "__main__":
    main()