
import json
import time

import torch

from huggingface_hub import HfApi

from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    BitsAndBytesConfig,
)


MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"

revision = HfApi().model_info(MODEL_ID).sha

print("Model revision:", revision)

compute_dtype = (
    torch.bfloat16
    if torch.cuda.is_bf16_supported()
    else torch.float16
)

quantization_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_use_double_quant=True,
    bnb_4bit_compute_dtype=compute_dtype,
)

tokenizer = AutoTokenizer.from_pretrained(
    MODEL_ID,
    revision=revision,
)

model = AutoModelForCausalLM.from_pretrained(
    MODEL_ID,
    revision=revision,
    quantization_config=quantization_config,
    device_map={"": 0},
    torch_dtype=compute_dtype,
)

model.eval()

print("Model loaded")
print("Model memory footprint:", model.get_memory_footprint() / 1024**3, "GiB")
print("Model architecture:", model.config.model_type)
print("Hidden size:", model.config.hidden_size)
print("Transformer layers:", model.config.num_hidden_layers)

with open(
    "artifacts/resolv-edge/data/sft_v1/train.jsonl",
    encoding="utf-8",
) as file:
    record = json.loads(next(file))

inputs = tokenizer.apply_chat_template(
    record["prompt"],
    tokenize=True,
    add_generation_prompt=True,
    return_tensors="pt",
    return_dict=True,
).to("cuda")

torch.cuda.synchronize()
torch.cuda.reset_peak_memory_stats()

start = time.perf_counter()

with torch.inference_mode():
    outputs = model.generate(
        **inputs,
        max_new_tokens=192,
        do_sample=False,
        pad_token_id=tokenizer.eos_token_id,
    )

torch.cuda.synchronize()

elapsed = time.perf_counter() - start

new_tokens = outputs[0][inputs["input_ids"].shape[1]:]

print("\nPrediction:")
print(tokenizer.decode(new_tokens, skip_special_tokens=True))

print("\nExpected:")
print(record["completion"][0]["content"])

print("\nInput tokens:", inputs["input_ids"].shape[1])
print("Output tokens:", len(new_tokens))
print("Generation latency:", round(elapsed, 3), "seconds")

print(
    "Peak allocated GPU memory:",
    round(torch.cuda.max_memory_allocated() / 1024**2, 2),
    "MB"
)
