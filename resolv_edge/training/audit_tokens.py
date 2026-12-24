
import json
from pathlib import Path

from transformers import AutoTokenizer

tokenizer = AutoTokenizer.from_pretrained(
    "Qwen/Qwen2.5-1.5B-Instruct"
)

path = Path(
    "artifacts/resolv-edge/data/sft_v1/train.jsonl"
)

lengths = []
completion_lengths = []
prefix_mismatches = 0

with path.open(encoding="utf-8") as f:
    for line in f:

        record = json.loads(line)

        prompt_ids = tokenizer.apply_chat_template(
            record["prompt"],
            tokenize=True,
            add_generation_prompt=True,
        )

        full_ids = tokenizer.apply_chat_template(
            record["prompt"] + record["completion"],
            tokenize=True,
            add_generation_prompt=False,
        )

        if full_ids[:len(prompt_ids)] != prompt_ids:
            prefix_mismatches += 1
            continue

        lengths.append(len(full_ids))

        completion_lengths.append(
            len(full_ids) - len(prompt_ids)
        )

lengths.sort()

assert lengths, "No valid tokenized examples"

def percentile(p):
    return lengths[round((len(lengths) - 1) * p)]

print("Samples:", len(lengths))
print("Prefix mismatches:", prefix_mismatches)
print("Minimum tokens:", min(lengths))
print("P50 tokens:", percentile(0.50))
print("P95 tokens:", percentile(0.95))
print("Maximum tokens:", max(lengths))

print(
    "Mean completion tokens:",
    sum(completion_lengths) / len(completion_lengths)
)

for limit in [256, 512, 768, 1024]:
    exceeding = sum(x > limit for x in lengths)

    print(
        f"Samples exceeding {limit} tokens: {exceeding}"
    )
