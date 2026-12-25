import argparse
import hashlib
import json
import math
import random
import time
from itertools import islice
from pathlib import Path

import torch
import torch.nn.functional as F

from torch.utils.data import DataLoader, Subset

from resolv_edge.training.dataset import SupervisorSFTDataset
from resolv_edge.training.collator import SupervisorDataCollator
from resolv_edge.training.configure_lora import build_trainable_model


# ============================================================
# CONFIGURATION
# ============================================================

DATA_ROOT = Path("artifacts/resolv-edge/data")
OUTPUT_DIR = Path("artifacts/resolv-edge/models")

MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"
MODEL_REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"

SEED = 42
LEARNING_RATE = 2e-4
WEIGHT_DECAY = 0.01
MAX_LENGTH = 512
MAX_GRAD_NORM = 1.0
CHECKPOINT_INTERVAL = 25


# ============================================================
# REPRODUCIBILITY
# ============================================================

def set_seed(seed):

    random.seed(seed)

    torch.manual_seed(seed)

    torch.cuda.manual_seed_all(seed)


# ============================================================
# TOKEN COUNTING
# ============================================================

def count_supervised_tokens(batch):

    # Causal language models internally shift labels.
    return int(
        (batch["labels"][:, 1:] != -100)
        .sum()
        .item()
    )

def compute_completion_loss(model, batch):

    if batch["input_ids"].shape[0] != 1:
        raise ValueError(
            "Selective-logits loss requires micro-batch size 1"
        )

    # The hidden state at position t predicts token t+1.
    shifted_labels = batch["labels"][0, 1:]

    # Locate positions with supervised next-token targets.
    positions = torch.nonzero(
        shifted_labels != -100,
        as_tuple=True,
    )[0]

    if positions.numel() == 0:
        raise ValueError("No supervised tokens found")

    # Extract the corresponding target token IDs.
    targets = shifted_labels.index_select(
        0,
        positions,
    )

    # Process the entire conversation, but only project
    # the necessary hidden states into vocabulary logits.
    output = model(
        input_ids=batch["input_ids"],
        attention_mask=batch["attention_mask"],
        logits_to_keep=positions,
        use_cache=False,
        return_dict=True,
    )

    logits = output.logits[0]

    assert logits.shape[0] == targets.shape[0]

    # Calculate cross-entropy using FP32 logits.
    loss = F.cross_entropy(
        logits.float(),
        targets,
        reduction="mean",
    )

    return loss


# ============================================================
# CHECKPOINTING
# ============================================================

def save_checkpoint(
    model,
    tokenizer,
    output_dir,
    global_step,
):

    checkpoint_dir = (
        output_dir / f"checkpoint-step-{global_step}"
    )

    temporary_dir = (
        output_dir / f"checkpoint-step-{global_step}.tmp"
    )

    if checkpoint_dir.exists() or temporary_dir.exists():
        raise FileExistsError(
            f"Checkpoint already exists: {checkpoint_dir}"
        )

    # Ensure preceding CUDA operations completed successfully.
    torch.cuda.synchronize()

    # Save to temporary directory first.
    model.save_pretrained(
        temporary_dir,
        safe_serialization=True,
    )

    tokenizer.save_pretrained(temporary_dir)

    # Publish the checkpoint only after saving completes.
    temporary_dir.rename(checkpoint_dir)

    print(
        f"\nCheckpoint saved: {checkpoint_dir}\n",
        flush=True,
    )


# ============================================================
# EVALUATION LOSS
# ============================================================

@torch.no_grad()
def evaluate_loss(model, loader):

    was_training = model.training

    model.eval()

    total_loss = 0.0
    total_tokens = 0

    try:

        for batch in loader:

            tokens = count_supervised_tokens(batch)

            if tokens <= 0:
                raise ValueError(
                    "Evaluation batch has no supervised tokens"
                )

            batch = {
                key: value.to(model.device)
                for key, value in batch.items()
            }

            with torch.autocast(
                device_type="cuda",
                dtype=torch.bfloat16,
            ):

                batch_loss = compute_completion_loss(
                    model,
                    batch,
                )

            loss = batch_loss.item()

            if not math.isfinite(loss):
                raise RuntimeError(
                    "Non-finite evaluation loss"
                )

            total_loss += loss * tokens
            total_tokens += tokens

            del batch_loss, batch

    finally:

        model.train(was_training)

    if total_tokens == 0:
        raise ValueError(
            "Evaluation dataset contains no supervised tokens"
        )

    return total_loss / total_tokens


# ============================================================
# MAIN TRAINING PIPELINE
# ============================================================

def main():

    # --------------------------------------------------------
    # CLI ARGUMENTS
    # --------------------------------------------------------

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--mode",
        choices=["smoke", "full"],
        default="smoke",
    )

    parser.add_argument(
        "--epochs",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--run-name",
        default=None,
    )

    parser.add_argument(
        "--dataset-version",
        choices=["sft_v1", "sft_v2"],
        default="sft_v1",
    )

    args = parser.parse_args()

    data_dir = DATA_ROOT / args.dataset_version

    manifest_path = data_dir / "manifest.json"

    if not manifest_path.exists():
        raise FileNotFoundError(manifest_path)

    dataset_manifest = json.loads(
        manifest_path.read_text()
    )

    for split in ("train", "validation"):

        split_path = data_dir / f"{split}.jsonl"

        actual_sha256 = hashlib.sha256(
            split_path.read_bytes()
        ).hexdigest()

        expected_sha256 = dataset_manifest[
            "output_sha256"
        ][split]

        if actual_sha256 != expected_sha256:

            raise ValueError(
                f"Dataset integrity failure: {split}"
            )

    print("Dataset version:", args.dataset_version)

    print("Dataset directory:", data_dir)

    print("Dataset integrity: PASSED")

    smoke = args.mode == "smoke"

    epochs = (
        args.epochs
        if args.epochs is not None
        else (12 if smoke else 1)
    )

    if epochs <= 0:
        raise ValueError("Epochs must be positive")

    accumulation_steps = 4 if smoke else 8

    set_seed(SEED)

    # --------------------------------------------------------
    # OUTPUT DIRECTORY
    # --------------------------------------------------------

    run_name = args.run_name or (
        "smoke-v1" if smoke else "resolv-edge-v1"
    )

    output_dir = OUTPUT_DIR / run_name

    # Never overwrite an existing experiment.
    output_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    # --------------------------------------------------------
    # MODEL INITIALIZATION
    # --------------------------------------------------------

    print("\nLoading quantized base model...")

    model, tokenizer = build_trainable_model()

    model.config.use_cache = False

    # --------------------------------------------------------
    # DATASET INITIALIZATION
    # --------------------------------------------------------

    train_path = data_dir / "train.jsonl"

    dataset = SupervisorSFTDataset(
        train_path,
        tokenizer,
        max_length=MAX_LENGTH,
    )

    sample_indices = list(range(len(dataset)))

    if smoke:

        sample_indices = random.Random(SEED).sample(
            sample_indices,
            8,
        )

        train_dataset = Subset(
            dataset,
            sample_indices,
        )

        eval_dataset = train_dataset

    else:

        train_dataset = dataset

        eval_dataset = SupervisorSFTDataset(
            data_dir / "validation.jsonl",
            tokenizer,
            max_length=MAX_LENGTH,
        )

    # --------------------------------------------------------
    # DATA COLLATION
    # --------------------------------------------------------

    collator = SupervisorDataCollator(tokenizer)

    train_loader = DataLoader(
        train_dataset,
        batch_size=1,
        shuffle=True,
        collate_fn=collator,
        generator=torch.Generator().manual_seed(SEED),
        num_workers=0,
    )

    eval_loader = DataLoader(
        eval_dataset,
        batch_size=1,
        shuffle=False,
        collate_fn=collator,
        num_workers=0,
    )

    # --------------------------------------------------------
    # TRAINABLE PARAMETERS
    # --------------------------------------------------------

    trainable_parameters = [
        (name, parameter)
        for name, parameter in model.named_parameters()
        if parameter.requires_grad
    ]

    if not trainable_parameters:
        raise RuntimeError(
            "No trainable parameters found"
        )

    assert all(
        "lora_" in name
        for name, _ in trainable_parameters
    ), "Unexpected trainable base model parameters"

    parameters = [
        parameter
        for _, parameter in trainable_parameters
    ]

    trainable_count = sum(
        parameter.numel()
        for parameter in parameters
    )

    # --------------------------------------------------------
    # OPTIMIZER
    # --------------------------------------------------------

    # Standard AdamW replaces PagedAdamW8bit.
    #
    # LoRA only trains approximately 1.09M parameters,
    # so FP32 optimizer state memory is manageable.

    optimizer = torch.optim.AdamW(
        parameters,
        lr=LEARNING_RATE,
        weight_decay=WEIGHT_DECAY,
        foreach=False,
        fused=False,
    )

    updates_per_epoch = math.ceil(
        len(train_loader) / accumulation_steps
    )

    # --------------------------------------------------------
    # REPRODUCIBLE EXPERIMENT CONFIGURATION
    # --------------------------------------------------------

    config = {
        "mode": args.mode,
        "seed": SEED,
        "base_model": MODEL_ID,
        "base_model_revision": MODEL_REVISION,
        "quantization": "nf4",
        "compute_dtype": "bfloat16",
        "optimizer": "torch_adamw",
        "learning_rate": LEARNING_RATE,
        "weight_decay": WEIGHT_DECAY,
        "max_grad_norm": MAX_GRAD_NORM,
        "lora_rank": 8,
        "lora_alpha": 16,
        "lora_dropout": 0.05,
        "lora_target_modules": [
            "q_proj",
            "v_proj",
        ],
        "trainable_parameters": trainable_count,
        "epochs": epochs,
        "max_sequence_length": MAX_LENGTH,
        "training_samples": len(train_dataset),
        "evaluation_samples": len(eval_dataset),
        "micro_batch_size": 1,
        "accumulation_steps": accumulation_steps,
        "effective_batch_size": accumulation_steps,
        "checkpoint_interval_steps": (
            None if smoke else CHECKPOINT_INTERVAL
        ),
        "planned_updates": updates_per_epoch * epochs,
        "training_sample_indices": sample_indices,
        "dataset_version": args.dataset_version,
        "dataset_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "train_sha256": hashlib.sha256(
            train_path.read_bytes()
        ).hexdigest(),
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
        "gpu": torch.cuda.get_device_name(0),
        "loss_computation": "selective_completion_logits",
    }

    if not smoke:
        config["validation_sha256"] = hashlib.sha256(
            (data_dir / "validation.jsonl").read_bytes()
        ).hexdigest()

    (output_dir / "run_config.json").write_text(
        json.dumps(config, indent=2),
        encoding="utf-8",
    )

    print("\nTRAINING CONFIGURATION")

    print(
        json.dumps(
            {
                key: value
                for key, value in config.items()
                if key != "training_sample_indices"
            },
            indent=2,
        )
    )

    # --------------------------------------------------------
    # INITIAL SMOKE EVALUATION
    # --------------------------------------------------------

    initial_loss = None

    if smoke:

        initial_loss = evaluate_loss(
            model,
            eval_loader,
        )

        print(
            f"\nInitial smoke loss: {initial_loss:.6f}",
            flush=True,
        )

    # Save initial adapter values to verify weight updates.

    initial_parameters = [
        parameter.detach().cpu().clone()
        for parameter in parameters
    ]

    torch.cuda.synchronize()

    torch.cuda.reset_peak_memory_stats()

    started = time.perf_counter()

    global_step = 0

    last_saved_step = None

    history = []

    model.train()

    # ========================================================
    # TRAINING LOOP
    # ========================================================

    log_path = output_dir / "training_log.jsonl"

    with log_path.open(
        "w",
        encoding="utf-8",
    ) as log:

        for epoch in range(epochs):

            iterator = iter(train_loader)

            while True:

                # --------------------------------------------
                # GRADIENT ACCUMULATION GROUP
                # --------------------------------------------

                group = list(
                    islice(
                        iterator,
                        accumulation_steps,
                    )
                )

                if not group:
                    break

                group_tokens = sum(
                    count_supervised_tokens(batch)
                    for batch in group
                )

                if group_tokens <= 0:
                    raise RuntimeError(
                        "Accumulation group has no labels"
                    )

                # Clear gradients from previous update.

                optimizer.zero_grad(
                    set_to_none=True
                )

                accumulated_loss = 0.0

                # --------------------------------------------
                # MICRO-BATCH LOOP
                # --------------------------------------------

                for batch in group:

                    tokens = count_supervised_tokens(
                        batch
                    )

                    if tokens <= 0:
                        raise RuntimeError(
                            "Training batch has no labels"
                        )

                    batch = {
                        key: value.to(model.device)
                        for key, value in batch.items()
                    }

                    # ----------------------------------------
                    # FORWARD PROPAGATION
                    # ----------------------------------------

                    with torch.autocast(
                        device_type="cuda",
                        dtype=torch.bfloat16,
                    ):

                        loss = (
                            compute_completion_loss(model, batch)
                            * tokens
                            / group_tokens
                        )

                    # Prevent invalid gradient propagation.

                    if not torch.isfinite(loss).item():
                        raise RuntimeError(
                            "Non-finite training loss"
                        )

                    # ----------------------------------------
                    # BACKPROPAGATION
                    # ----------------------------------------

                    loss.backward()

                    accumulated_loss += loss.item()

                    del loss, batch

                # --------------------------------------------
                # GRADIENT CLIPPING
                # --------------------------------------------

                grad_norm = (
                    torch.nn.utils.clip_grad_norm_(
                        parameters,
                        max_norm=MAX_GRAD_NORM,
                        error_if_nonfinite=True,
                    ).item()
                )

                # --------------------------------------------
                # OPTIMIZER UPDATE
                # --------------------------------------------

                optimizer.step()

                # Ensure update actually completed.
                torch.cuda.synchronize()

                global_step += 1

                # --------------------------------------------
                # VERIFY FIRST WEIGHT UPDATE
                # --------------------------------------------

                if global_step == 1:

                    changed = any(
                        not torch.equal(
                            before,
                            after.detach().cpu(),
                        )
                        for before, after in zip(
                            initial_parameters,
                            parameters,
                        )
                    )

                    assert grad_norm > 0, (
                        "Zero gradients"
                    )

                    assert changed, (
                        "Adapter weights did not update"
                    )

                    print(
                        "\nVerified: gradients computed "
                        "and LoRA weights updated.",
                        flush=True,
                    )

                    del initial_parameters

                # --------------------------------------------
                # TRAINING METRICS
                # --------------------------------------------

                record = {
                    "epoch": epoch + 1,
                    "step": global_step,
                    "loss": accumulated_loss,
                    "gradient_norm": grad_norm,
                    "supervised_tokens": group_tokens,
                    "peak_gpu_memory_mb": (
                        torch.cuda.max_memory_allocated()
                        / 1024**2
                    ),
                    "gpu_reserved_mb": (
                        torch.cuda.memory_reserved()
                        / 1024**2
                    ),
                    "peak_gpu_reserved_mb": (
                        torch.cuda.max_memory_reserved()
                        / 1024**2
                    ),
                    "elapsed_seconds": (
                        time.perf_counter() - started
                    ),
                }

                history.append(record)

                log.write(
                    json.dumps(record) + "\n"
                )

                log.flush()

                print(
                    f"Epoch {epoch + 1}/{epochs} | "
                    f"Step {global_step} | "
                    f"Loss {accumulated_loss:.4f} | "
                    f"Grad {grad_norm:.4f} | "
                    f"Allocated Peak "
                    f"{record['peak_gpu_memory_mb']:.0f} MB | "
                    f"Reserved "
                    f"{record['gpu_reserved_mb']:.0f} MB",
                    flush=True,
                )

                # ============================================
                # PERIODIC CHECKPOINTING
                # ============================================

                if (
                    not smoke
                    and global_step % CHECKPOINT_INTERVAL == 0
                ):

                    save_checkpoint(
                        model=model,
                        tokenizer=tokenizer,
                        output_dir=output_dir,
                        global_step=global_step,
                    )

                    last_saved_step = global_step

            # Save at epoch boundary if not already saved.
            if (
                not smoke
                and last_saved_step != global_step
            ):

                save_checkpoint(
                    model=model,
                    tokenizer=tokenizer,
                    output_dir=output_dir,
                    global_step=global_step,
                )

                last_saved_step = global_step

            print(
                f"\nEpoch {epoch + 1}/{epochs} completed.\n",
                flush=True,
            )

    # ========================================================
    # TRAINING COMPLETED
    # ========================================================

    if not history:
        raise RuntimeError(
            "No optimizer updates were completed"
        )

    optimizer.zero_grad(set_to_none=True)

    torch.cuda.synchronize()

    training_seconds = (
        time.perf_counter() - started
    )

    # --------------------------------------------------------
    # SAVE FINAL ADAPTER BEFORE EVALUATION
    # --------------------------------------------------------

    adapter_path = output_dir / "adapter"
    adapter_tmp = output_dir / "adapter.tmp"

    model.save_pretrained(
        adapter_tmp,
        safe_serialization=True,
    )

    tokenizer.save_pretrained(adapter_tmp)

    adapter_tmp.rename(adapter_path)

    print(
        f"\nFinal adapter saved: {adapter_path}",
        flush=True,
    )

    # --------------------------------------------------------
    # FINAL EVALUATION
    # --------------------------------------------------------

    print("\nStarting final loss evaluation...")

    final_loss = evaluate_loss(
        model,
        eval_loader,
    )

    # --------------------------------------------------------
    # FINAL METRICS
    # --------------------------------------------------------

    metrics = {
        "mode": args.mode,
        "optimizer": "torch_adamw",
        "optimizer_steps": global_step,
        "planned_optimizer_steps": (
            updates_per_epoch * epochs
        ),
        "training_seconds": training_seconds,
        "initial_smoke_loss": initial_loss,
        "final_eval_loss": final_loss,
        "eval_dataset": (
            "training_subset"
            if smoke
            else "validation"
        ),
        "first_step_loss": history[0]["loss"],
        "last_step_loss": history[-1]["loss"],
        "peak_gpu_memory_mb": (
            torch.cuda.max_memory_allocated()
            / 1024**2
        ),
        "peak_gpu_reserved_mb": (
            torch.cuda.max_memory_reserved()
            / 1024**2
        ),
    }

    (output_dir / "training_metrics.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print("\nTRAINING RESULTS")

    print(json.dumps(metrics, indent=2))

    print(
        f"\nAdapter saved: {adapter_path}"
    )


if __name__ == "__main__":
    main()