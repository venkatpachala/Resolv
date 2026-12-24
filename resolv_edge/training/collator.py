import torch


class SupervisorDataCollator:

    def __init__(
        self,
        tokenizer,
        pad_to_multiple_of: int = 8,
    ):

        self.pad_token_id = tokenizer.pad_token_id

        if self.pad_token_id is None:
            self.pad_token_id = tokenizer.eos_token_id

        self.pad_to_multiple_of = pad_to_multiple_of

    def __call__(self, features):

        if not features:
            raise ValueError("Cannot collate an empty batch")

        max_length = max(
            len(feature["input_ids"])
            for feature in features
        )

        multiple = self.pad_to_multiple_of

        max_length = (
            (max_length + multiple - 1)
            // multiple
        ) * multiple

        batch_size = len(features)

        input_ids = torch.full(
            (batch_size, max_length),
            self.pad_token_id,
            dtype=torch.long,
        )

        attention_mask = torch.zeros(
            (batch_size, max_length),
            dtype=torch.long,
        )

        labels = torch.full(
            (batch_size, max_length),
            -100,
            dtype=torch.long,
        )

        for index, feature in enumerate(features):

            length = len(feature["input_ids"])

            input_ids[index, :length] = torch.tensor(
                feature["input_ids"],
                dtype=torch.long,
            )

            attention_mask[index, :length] = torch.tensor(
                feature["attention_mask"],
                dtype=torch.long,
            )

            labels[index, :length] = torch.tensor(
                feature["labels"],
                dtype=torch.long,
            )

        return {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
            "labels": labels,
        }