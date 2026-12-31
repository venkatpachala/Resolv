"""Lazy backends using historical generation, contract and routing logic."""
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from .artifacts import BASE_MODEL, BASE_REVISION
from .contracts import ContextRelation, SupervisorPrediction, SupervisorRequest
from .data.build_sft_dataset import SYSTEM, compact
from .routing import resolve_route
from .validation import validate_prediction_context


def messages(request):
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": compact(request.model_dump(mode="json"))}]


def assess(request, generation):
    result = {"mode": "shadow", "authoritative": False, "accepted_prediction": False, "prediction": None, "advisory_route": None, "validation_error": None,
              "generation_latency_ms": generation["latency_seconds"] * 1000,
              "input_tokens": generation["input_tokens"], "output_tokens": generation["output_tokens"]}
    try:
        prediction = SupervisorPrediction.model_validate_json(generation["raw_output"])
    except ValueError:
        result["validation_error"] = "contract_validation_failed"
        return result
    try:
        validate_prediction_context(request, prediction)
        # Same additional invariant as the historical shadow HTTP service.
        if prediction.context_relation == ContextRelation.CONTINUE and prediction.primary_intent != request.context.active_intent:
            raise ValueError("Continuation changed active intent")
    except ValueError:
        result["validation_error"] = "context_validation_failed"
        return result
    result.update(accepted_prediction=True, prediction=prediction.model_dump(mode="json"), advisory_route=resolve_route(prediction, guardrails_blocked=False).value)
    return result


class AdapterRuntime:
    def __init__(self, adapter, base_model=BASE_MODEL, offline=False, device="cuda", **_):
        self.adapter = Path(adapter).expanduser().resolve()
        self.base_model, self.offline, self.device = base_model, offline, device

    def load(self):
        from peft import PeftModel
        from transformers import AutoTokenizer
        from .training.benchmark_base import load_model
        if not (self.adapter / "adapter_model.safetensors").is_file():
            raise FileNotFoundError("Adapter files absent; download a verified model bundle or set --adapter")
        model, tokenizer = load_model(self.base_model, BASE_REVISION, self.offline, self.device)
        released_tokenizer = AutoTokenizer.from_pretrained(self.adapter, local_files_only=True)
        if tokenizer.get_vocab() != released_tokenizer.get_vocab() or tokenizer.chat_template != released_tokenizer.chat_template:
            raise ValueError("Base/adapter tokenizer vocabulary or chat template mismatch")
        self.model = PeftModel.from_pretrained(model, self.adapter, is_trainable=False, local_files_only=self.offline)
        self.model.eval()
        self.tokenizer = released_tokenizer

    def generate(self, request):
        from .training.benchmark_base import generate
        if len(self.tokenizer.apply_chat_template(messages(request), tokenize=True, add_generation_prompt=True)) > 512:
            raise ValueError("Input exceeds the historical 512-token adapter budget")
        return generate(self.model, self.tokenizer, messages(request))

    def close(self):
        if hasattr(self, "model"):
            del self.model
        if self.device == "cuda":
            import torch
            torch.cuda.empty_cache()


class GGufRuntime:
    def __init__(self, model, llama_server=None, gpu_layers=0, **_):
        self.model = Path(model).expanduser().resolve()
        self.executable = llama_server or os.environ.get("LLAMA_SERVER") or shutil.which("llama-server")
        self.gpu_layers = gpu_layers

    def load(self):
        if not self.model.is_file():
            raise FileNotFoundError("GGUF absent; download a verified GGUF component or set --model")
        if not self.executable:
            raise FileNotFoundError("llama-server not found; install/build llama.cpp or pass --llama-server")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        self.log = tempfile.TemporaryFile()
        self.process = subprocess.Popen([str(self.executable), "-m", str(self.model), "--host", "127.0.0.1", "--port", str(port), "-c", "1024", "-np", "1", "-ngl", str(self.gpu_layers)], stdout=self.log, stderr=self.log)
        started = time.monotonic()
        while time.monotonic() - started < 90:
            if self.process.poll() is not None:
                self.close()
                raise RuntimeError("llama-server exited during loading; verify binary/runtime compatibility and model file")
            try:
                with urlopen(self.url + "/health", timeout=1) as response:
                    if response.status == 200:
                        return
            except (URLError, TimeoutError):
                time.sleep(.2)
        self.close()
        raise RuntimeError("llama-server readiness timeout")

    def generate(self, request):
        payload = {"model": "resolv-edge-v2", "messages": messages(request), "temperature": 0, "seed": 42, "max_tokens": 128, "cache_prompt": False}
        started = time.perf_counter()
        with urlopen(Request(self.url + "/v1/chat/completions", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}), timeout=120) as response:
            result = json.load(response)
        usage = result["usage"]
        if usage["prompt_tokens"] > 896:
            raise ValueError("Input exceeds the 1024 context minus 128 output budget")
        return {"raw_output": result["choices"][0]["message"]["content"].strip(), "input_tokens": usage["prompt_tokens"], "output_tokens": usage["completion_tokens"], "latency_seconds": time.perf_counter() - started}

    def close(self):
        if hasattr(self, "process") and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        if hasattr(self, "log"):
            self.log.close()


def make_runtime(args):
    return AdapterRuntime(**vars(args)) if args.backend == "adapter" else GGufRuntime(**vars(args))
