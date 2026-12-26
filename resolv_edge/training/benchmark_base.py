from resolv_edge.scoring import read_jsonl, evaluate_sample, macro_f1, risk_metrics, summarize as summarize_metrics
import argparse
import json
import math
import statistics
import time
from collections import Counter
from pathlib import Path

import torch
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    GenerationConfig,
)

from resolv_edge.contracts import (
    SupervisorRequest,
    SupervisorPrediction,
)
from resolv_edge.validation import validate_prediction_context
from resolv_edge.routing import resolve_route


MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"
REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"

DATA_DIR = Path("artifacts/resolv-edge/data/sft_v1")
OUTPUT_DIR = Path("artifacts/resolv-edge/benchmarks/base")

MAX_NEW_TOKENS = 128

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




def load_model(model_id=MODEL_ID, revision=REVISION, local_files_only=False, device="cuda"):
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable; use GGUF CPU inference or --device cpu for an unquantized adapter load")
    tokenizer = AutoTokenizer.from_pretrained(
        model_id,
        revision=revision,
        local_files_only=local_files_only,
    )

    quantization_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True,
    )

    model = AutoModelForCausalLM.from_pretrained(
        model_id,
        revision=revision,
        local_files_only=local_files_only,
        quantization_config=quantization_config if device == "cuda" else None,
        device_map={"": 0 if device == "cuda" else "cpu"},
        dtype=torch.bfloat16 if device == "cuda" else torch.float32,
    )

    model.eval()

    return model, tokenizer


def generate(model, tokenizer, messages):
    inputs = tokenizer.apply_chat_template(
        messages,
        tokenize=True,
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt",
    ).to(model.device)

    input_tokens = inputs["input_ids"].shape[1]

    config = GenerationConfig(
        max_new_tokens=MAX_NEW_TOKENS,
        do_sample=False,
        use_cache=True,
        eos_token_id=model.generation_config.eos_token_id,
        pad_token_id=tokenizer.pad_token_id,
    )

    if model.device.type == "cuda":
        torch.cuda.synchronize()
    started = time.perf_counter()

    with torch.inference_mode():
        output = model.generate(
            **inputs,
            generation_config=config,
            use_model_defaults=False,
            do_sample=False,
        )

    if model.device.type == "cuda":
        torch.cuda.synchronize()
    latency = time.perf_counter() - started

    completion = output[0, input_tokens:]

    return {
        "raw_output": tokenizer.decode(
            completion,
            skip_special_tokens=True,
        ).strip(),
        "input_tokens": input_tokens,
        "output_tokens": len(completion),
        "latency_seconds": latency,
    }








def summarize(results):
    return summarize_metrics(results, peak_allocated_gpu_mb=(torch.cuda.max_memory_allocated() / 1024**2 if torch.cuda.is_available() else None))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    rows = read_jsonl(DATA_DIR / "validation.jsonl")

    if args.limit is not None:
        if args.limit <= 0:
            raise ValueError("--limit must be positive")

        rows = rows[:args.limit]

    # Validate inputs and ground truth before starting GPU inference.
    cases = []

    for row in rows:
        request = SupervisorRequest.model_validate_json(
            row["prompt"][-1]["content"]
        )

        expected = SupervisorPrediction.model_validate_json(
            row["completion"][0]["content"]
        )

        validate_prediction_context(request, expected)

        cases.append((row["prompt"], request, expected))

    if not cases:
        raise ValueError("No evaluation samples found")

    run_name = (
        "validation"
        if args.limit is None
        else f"smoke-{args.limit}"
    )

    output_dir = OUTPUT_DIR / run_name
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Loading model...")
    model, tokenizer = load_model()

    print("Warming up GPU...")

    warmup = read_jsonl(DATA_DIR / "train.jsonl")[0]
    generate(model, tokenizer, warmup["prompt"])

    torch.cuda.reset_peak_memory_stats()

    results = []

    with (output_dir / "predictions.jsonl").open(
        "w", encoding="utf-8"
    ) as file:

        for index, (prompt, request, expected) in enumerate(
            cases, start=1
        ):
            generated = generate(
                model, tokenizer, prompt
            )

            result = evaluate_sample(
                request, expected, generated
            )

            result["sample_index"] = index
            results.append(result)

            file.write(
                json.dumps(result, ensure_ascii=False) + "\n"
            )
            file.flush()

            print(
                f"[{index}/{len(cases)}] "
                f"JSON={result['json_valid']} "
                f"Contract={result['contract_valid']} "
                f"Context={result['context_valid']} "
                f"Exact={result['exact_match']} "
                f"Latency={result['latency_seconds']:.2f}s",
                flush=True,
            )

    metrics = summarize(results)

    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print("\nBENCHMARK RESULTS")
    print(json.dumps(metrics, indent=2))
    print(f"\nSaved: {output_dir}")


if __name__ == "__main__":
    main()