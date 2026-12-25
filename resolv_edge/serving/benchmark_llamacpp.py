import argparse
import hashlib
import json
import statistics
import time

from pathlib import Path
from urllib.request import Request, urlopen

from transformers import AutoTokenizer

from resolv_edge.contracts import (
    SupervisorRequest,
    SupervisorPrediction,
)

from resolv_edge.training.benchmark_base import (
    read_jsonl,
    evaluate_sample,
    summarize,
)


ROOT = Path("artifacts/resolv-edge")

TOKENIZER_DIR = (
    ROOT / "exports/"
    "resolv-edge-v2-dequantized-merged-bf16"
)

DATASET = ROOT / "data/sft_v2/validation.jsonl"

REFERENCE = (
    ROOT / "benchmarks/export-fidelity/"
    "greedy-v1/merged/predictions.jsonl"
)

OUTPUT = ROOT / "benchmarks/llamacpp"

URL = "http://127.0.0.1:8200"


def post(endpoint, payload):

    request = Request(
        URL + endpoint,
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json"
        },
        method="POST",
    )

    with urlopen(request, timeout=120) as response:

        return json.loads(response.read())


def generate(token_ids):

    started = time.perf_counter()

    response = post("/completion", {

        "prompt": token_ids,

        "n_predict": 128,

        "temperature": 0.0,

        "top_k": 1,

        "top_p": 1.0,

        "min_p": 0.0,

        "repeat_penalty": 1.0,

        "presence_penalty": 0.0,

        "frequency_penalty": 0.0,

        "cache_prompt": False,

        "stream": False,

        "return_tokens": True,

    })

    elapsed = time.perf_counter() - started

    timings = response["timings"]

    return {

        "raw_output": response["content"].strip(),

        "input_tokens": len(token_ids),

        "output_tokens": timings["predicted_n"],

        "latency_seconds": elapsed,

        "prefill_ms": timings["prompt_ms"],

        "decode_ms": timings["predicted_ms"],

        "prefill_tokens_per_second": (
            timings["prompt_per_second"]
        ),

        "decode_tokens_per_second": (
            timings["predicted_per_second"]
        ),

        "server_timings": timings,

        "stop_type": response.get("stop_type"),

        "truncated": response.get(
            "truncated",
            False,
        ),

    }


def semantic_equal(left, right):

    try:

        return json.loads(left) == json.loads(right)

    except (ValueError, TypeError):

        return False


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--variant",
        required=True,
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    args = parser.parse_args()

    rows = read_jsonl(DATASET)

    references = {
        row["sample_index"]: row
        for row in read_jsonl(REFERENCE)
    }

    tokenizer = AutoTokenizer.from_pretrained(
        TOKENIZER_DIR,
        local_files_only=True,
    )

    assert len(rows) == 150
    assert len(references) == 150

    if args.limit is not None:

        assert 0 < args.limit <= len(rows)

        rows = rows[:args.limit]

    run_name = args.variant

    if args.limit is not None:

        run_name += f"-smoke-{args.limit}"

    output_dir = OUTPUT / run_name

    output_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    cases = []

    for index, row in enumerate(rows, start=1):

        token_ids = tokenizer.apply_chat_template(
            row["prompt"],
            tokenize=True,
            add_generation_prompt=True,
        )

        reference = references[index]

        assert len(token_ids) == reference["input_tokens"]

        assert len(token_ids) + 128 <= 1024

        request = SupervisorRequest.model_validate_json(
            row["prompt"][-1]["content"]
        )

        expected = SupervisorPrediction.model_validate_json(
            row["completion"][0]["content"]
        )

        assert expected.model_dump(
            mode="json"
        ) == reference["expected"]

        cases.append(
            (index, token_ids, request, expected)
        )

    print("Prompt token counts: PASSED")
    print("Ground truth alignment: PASSED")

    # Verify tokenizer compatibility with the server.
    for row in rows[:3]:

        rendered_prompt = tokenizer.apply_chat_template(
            row["prompt"],
            tokenize=False,
            add_generation_prompt=True,
        )

        server_tokens = post("/tokenize", {
            "content": rendered_prompt,
            "add_special": False,
            "parse_special": True,
        })["tokens"]

        hf_tokens = tokenizer.apply_chat_template(
            row["prompt"],
            tokenize=True,
            add_generation_prompt=True,
        )

        assert server_tokens == hf_tokens

    print("Tokenizer equivalence: PASSED")

    print("Warming up inference server...")

    for _, token_ids, _, _ in cases[:3]:

        generate(token_ids)

    results = []

    with (output_dir / "predictions.jsonl").open(
        "w",
        encoding="utf-8",
    ) as file:

        for index, token_ids, request, expected in cases:

            generation = generate(token_ids)

            result = evaluate_sample(
                request,
                expected,
                generation,
            )

            reference = references[index]

            result["sample_index"] = index

            result["matches_hf_raw_output"] = (
                generation["raw_output"]
                == reference["raw_output"]
            )

            result["matches_hf_semantics"] = (
                semantic_equal(
                    generation["raw_output"],
                    reference["raw_output"],
                )
            )

            results.append(result)

            file.write(json.dumps(result) + "\n")
            file.flush()

            print(
                f"[{index}/{len(cases)}] "
                f"JSON={result['json_valid']} "
                f"Contract={result['contract_valid']} "
                f"Route={result['route_correct']} "
                f"Fidelity={result['matches_hf_semantics']} "
                f"Latency={result['latency_seconds']:.3f}s "
                f"Decode={result['decode_tokens_per_second']:.2f}t/s",
                flush=True,
            )

    metrics = summarize(results)

    metrics.update({

        "variant": args.variant,

        "backend": "llama.cpp CUDA",

        "runtime_build": "b13678",

        "evaluation_split": "validation",

        "validation_sha256": hashlib.sha256(
            DATASET.read_bytes()
        ).hexdigest(),

        "quantization": args.variant,

        "context_size": 1024,

        "parallel": 1,

        "cache_prompt": False,

        "latency_scope": "local_http_request",

        # Client process cannot measure server VRAM.
        "peak_allocated_gpu_mb": None,

        "hf_raw_output_fidelity": statistics.mean(
            r["matches_hf_raw_output"]
            for r in results
        ),

        "hf_semantic_fidelity": statistics.mean(
            r["matches_hf_semantics"]
            for r in results
        ),

        "mean_prefill_ms": statistics.mean(
            r["prefill_ms"]
            for r in results
        ),

        "mean_decode_ms": statistics.mean(
            r["decode_ms"]
            for r in results
        ),

        "mean_prefill_tokens_per_second": statistics.mean(
            r["prefill_tokens_per_second"]
            for r in results
        ),

        "mean_decode_tokens_per_second": statistics.mean(
            r["decode_tokens_per_second"]
            for r in results
        ),

    })

    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print("\nLLAMA.CPP BENCHMARK RESULTS")

    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":

    main()