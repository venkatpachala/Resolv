import os
import time

from contextlib import asynccontextmanager
from pathlib import Path
from threading import BoundedSemaphore

import torch

from fastapi import FastAPI, HTTPException, Request
from peft import PeftModel
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from resolv_edge.contracts import (
    ContextRelation,
    SupervisorPrediction,
    SupervisorRequest,
)

from resolv_edge.validation import (
    validate_prediction_context,
)

from resolv_edge.routing import (
    resolve_route,
)

from resolv_edge.data.build_sft_dataset import (
    SYSTEM,
    compact,
)

from resolv_edge.training.benchmark_base import (
    load_model,
    generate,
)

MODEL_RUN = os.getenv(
    "RESOLV_EDGE_MODEL_RUN",
    "resolv-edge-v2-targeted",
)

ADAPTER_PATH = (
    Path("artifacts/resolv-edge/models")
    / MODEL_RUN
    / "adapter"
)

MAX_INPUT_TOKENS = 512

MAX_REQUEST_BYTES = 32 * 1024

# Serialize actual GPU inference.
# Reject overlapping requests rather than allowing
# unlimited concurrent generation on a 6 GB GPU.

GPU_GATE = BoundedSemaphore(value=1)

@asynccontextmanager
async def lifespan(app: FastAPI):

    app.state.ready = False

    if not torch.cuda.is_available():

        raise RuntimeError(
            "CUDA is required for this serving configuration"
        )

    if not ADAPTER_PATH.is_dir():

        raise FileNotFoundError(ADAPTER_PATH)

    print("Loading quantized base model...")

    model, tokenizer = load_model()

    print("Loading LoRA adapter:", ADAPTER_PATH)

    model = PeftModel.from_pretrained(
        model,
        ADAPTER_PATH,
        is_trainable=False,
    )

    model.eval()

    app.state.model = model

    app.state.tokenizer = tokenizer

    app.state.ready = True

    print("Resolv Edge inference service ready")

    print("Model:", MODEL_RUN)

    print("Mode: SHADOW ONLY")

    try:

        yield

    finally:

        app.state.ready = False

        del app.state.model

        del app.state.tokenizer

        del model

        del tokenizer

        torch.cuda.empty_cache()

app = FastAPI(
    title="Resolv Edge Inference",
    version="0.1.0",
    lifespan=lifespan,
)

@app.get("/health")
def health():

    return {
        "status": "alive",
        "mode": "shadow",
    }

@app.get("/ready")
def ready():

    if not getattr(app.state, "ready", False):

        raise HTTPException(
            status_code=503,
            detail="Model not ready",
        )

    return {
        "status": "ready",
        "model_run": MODEL_RUN,
        "device": torch.cuda.get_device_name(0),
        "mode": "shadow",
        "max_concurrent_generations": 1,
    }

def run_inference(request: SupervisorRequest):

    if not GPU_GATE.acquire(blocking=False):

        raise HTTPException(
            status_code=429,
            detail="Inference service busy",
            headers={"Retry-After": "1"},
        )

    started = time.perf_counter()

    try:

        if not app.state.ready:

            raise HTTPException(
                status_code=503,
                detail="Model not ready",
            )

        model = app.state.model

        tokenizer = app.state.tokenizer

        prompt = [
            {
                "role": "system",
                "content": SYSTEM,
            },
            {
                "role": "user",
                "content": compact(
                    request.model_dump(mode="json")
                ),
            },
        ]

        prompt_ids = tokenizer.apply_chat_template(
            prompt,
            tokenize=True,
            add_generation_prompt=True,
            return_dict=False,
        )

        if len(prompt_ids) > MAX_INPUT_TOKENS:

            raise HTTPException(
                status_code=413,
                detail="Model input token budget exceeded",
            )

        try:

            with torch.inference_mode():

                generation = generate(
                    model,
                    tokenizer,
                    prompt,
                )

        except Exception as exc:

            # Fail closed if inference itself fails.
            # For this initial service, a process restart
            # is required after a fatal generation error.

            app.state.ready = False

            print(
                "Generation failed:",
                type(exc).__name__,
            )

            raise HTTPException(
                status_code=503,
                detail="Inference unavailable",
            ) from exc

        result = {
            "model_run": MODEL_RUN,
            "mode": "shadow",
            "authoritative": False,
            "accepted_prediction": False,
            "prediction": None,
            "advisory_route": None,
            "validation_error": None,
            "input_tokens": generation["input_tokens"],
            "output_tokens": generation["output_tokens"],
            "generation_latency_ms": round(
                generation["latency_seconds"] * 1000,
                3,
            ),
        }

        try:

            prediction = SupervisorPrediction.model_validate_json(
                generation["raw_output"]
            )

        except ValidationError:

            result["validation_error"] = (
                "contract_validation_failed"
            )

        else:

            try:

                validate_prediction_context(
                    request,
                    prediction,
                )

                # Additional deterministic invariant
                # discovered during failure analysis.

                if (
                    prediction.context_relation
                    == ContextRelation.CONTINUE
                    and prediction.primary_intent
                    != request.context.active_intent
                ):

                    raise ValueError(
                        "Continuation changed active intent"
                    )

            except ValueError:

                result["validation_error"] = (
                    "context_validation_failed"
                )

            else:

                result["accepted_prediction"] = True

                result["prediction"] = (
                    prediction.model_dump(mode="json")
                )

                result["advisory_route"] = resolve_route(
                    prediction,
                    guardrails_blocked=False,
                ).value

        result["server_latency_ms"] = round(
            (time.perf_counter() - started) * 1000,
            3,
        )

        return result

    finally:

        GPU_GATE.release()

@app.post("/v1/supervisor/predict")
async def predict(http_request: Request):

    if not getattr(app.state, "ready", False):

        raise HTTPException(
            status_code=503,
            detail="Model not ready",
        )

    # Enforce request size before JSON parsing.

    body = bytearray()

    async for chunk in http_request.stream():

        if len(body) + len(chunk) > MAX_REQUEST_BYTES:

            raise HTTPException(
                status_code=413,
                detail="Request body too large",
            )

        body.extend(chunk)

    # Use JSON validation to preserve strict Pydantic
    # enum validation semantics.

    try:

        request = SupervisorRequest.model_validate_json(
            bytes(body)
        )

    except ValidationError as exc:

        raise HTTPException(
            status_code=422,
            detail="Invalid supervisor request",
        ) from exc

    # Offload blocking GPU work from the event loop.

    return await run_in_threadpool(
        run_inference,
        request,
    )