
from transformers import AutoTokenizer

MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"

tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)

text = "Refund my order."

ids = tokenizer.encode(
    text,
    add_special_tokens=False,
)

print("Input text:", text)
print("Token IDs:", ids)
print("Tokens:", tokenizer.convert_ids_to_tokens(ids))
print("Decoded:", tokenizer.decode(ids))
print("Vocabulary size:", len(tokenizer))
print("EOS token:", tokenizer.eos_token)
print("EOS ID:", tokenizer.eos_token_id)

