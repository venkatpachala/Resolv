import json
from pathlib import Path

from torch.utils.data import Dataset


class SupervisorSFTDataset(Dataset):

    def __init__(
        self,
        path: str | Path,
        tokenizer,
        max_length: int = 512,
    ):
        self.path = Path(path)
        self.tokenizer = tokenizer
        self.max_length = max_length
        self.samples = []

        self._load_samples()

    def _load_samples(self):
        with self.path.open(encoding="utf-8") as file:

            for line_number, line in enumerate(file, start=1):
                if not line.strip():
                    continue

                record = json.loads(line)

                sample = self._encode(
                    record,
                    line_number,
                )

                self.samples.append(sample)

        if not self.samples:
            raise ValueError(
                f"Empty dataset: {self.path}"
            )

    def _encode(self, record, line_number):

        prompt = record["prompt"]
        completion = record["completion"]

        if (
            len(completion) != 1
            or completion[0]["role"] != "assistant"
        ):
            raise ValueError(
                f"Invalid completion at line {line_number}"
            )

        # Prompt includes the assistant generation prefix.
        prompt_ids = self.tokenizer.apply_chat_template(
            prompt,
            tokenize=True,
            add_generation_prompt=True,
        )

        # Complete training conversation.
        full_ids = self.tokenizer.apply_chat_template(
            prompt + completion,
            tokenize=True,
            add_generation_prompt=False,
        )

        prompt_length = len(prompt_ids)

        # Verify exact token-level alignment.
        if full_ids[:prompt_length] != prompt_ids:
            raise ValueError(
                f"Prompt prefix mismatch at line {line_number}"
            )

        completion_ids = full_ids[prompt_length:]

        if not completion_ids:
            raise ValueError(
                f"Empty completion at line {line_number}"
            )

        # Include the assistant EOS but exclude trailing formatting.
        eos_id = self.tokenizer.eos_token_id

        if eos_id not in completion_ids:
            raise ValueError(
                f"Missing EOS at line {line_number}"
            )

        eos_position = completion_ids.index(eos_id)
        completion_ids = completion_ids[:eos_position + 1]

        input_ids = prompt_ids + completion_ids

        if len(input_ids) > self.max_length:
            raise ValueError(
                f"Sequence too long at line {line_number}: "
                f"{len(input_ids)} tokens"
            )

        labels = (
            [-100] * prompt_length
            + completion_ids
        )

        attention_mask = [1] * len(input_ids)

        assert len(input_ids) == len(labels)
        assert len(input_ids) == len(attention_mask)
        assert labels[-1] == eos_id

        return {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
            "labels": labels,
        }

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, index):
        return self.samples[index]