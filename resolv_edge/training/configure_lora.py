from peft import (
    LoraConfig,
    TaskType,
    get_peft_model,
    prepare_model_for_kbit_training,
)

from resolv_edge.training.benchmark_base import load_model


def build_trainable_model():

    model, tokenizer = load_model()

    # Disable generation KV cache during training.
    model.config.use_cache = False

    # Freeze base parameters and prepare quantized training.
    model = prepare_model_for_kbit_training(
        model,
        use_gradient_checkpointing=True,
        gradient_checkpointing_kwargs={
            "use_reentrant": False,
        },
    )

    config = LoraConfig(
        r=8,
        lora_alpha=16,
        lora_dropout=0.05,
        target_modules=[
            "q_proj",
            "v_proj",
        ],
        bias="none",
        task_type=TaskType.CAUSAL_LM,
    )

    model = get_peft_model(model, config)

    trainable = [
        (name, parameter)
        for name, parameter in model.named_parameters()
        if parameter.requires_grad
    ]

    assert trainable, "No trainable parameters found"

    # Ensure only LoRA adapters are trainable.
    assert all(
        "lora_" in name
        for name, _ in trainable
    ), "Unexpected trainable base parameters"

    model.print_trainable_parameters()

    model.train()

    return model, tokenizer


if __name__ == "__main__":

    model, tokenizer = build_trainable_model()

    print("\nTrainable parameter examples:")

    parameters = [
        (name, parameter)
        for name, parameter in model.named_parameters()
        if parameter.requires_grad
    ]

    for name, parameter in parameters[:8]:
        print(
            name,
            tuple(parameter.shape),
            parameter.dtype,
        )