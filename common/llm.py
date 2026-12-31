"""One bounded provider configuration for routing, planning and generation."""
from __future__ import annotations
import os
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI


def _client(role: str, temperature: float):
    configured = os.getenv(f"{role}_MODEL", "")
    provider = os.getenv("LLM_PROVIDER", "ollama" if ":" in configured or "qwen" in configured.lower() else "openai").lower()
    timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "20"))
    max_tokens = int(os.getenv("LLM_MAX_OUTPUT_TOKENS", "600"))
    if not 64 <= max_tokens <= 4096:
        raise ValueError("LLM_MAX_OUTPUT_TOKENS must be between 64 and 4096")
    if provider == "ollama":
        local_model = os.getenv(f"{role}_MODEL", os.getenv("OLLAMA_MODEL", "qwen2.5:3b"))
        from observability.models import ModelMetrics
        return ChatOllama(model=local_model, callbacks=[ModelMetrics(local_model, provider="ollama")],
            base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            temperature=temperature, num_predict=max_tokens, reasoning=False,
            num_ctx=int(os.getenv("OLLAMA_NUM_CTX", "4096")), client_kwargs={"timeout": timeout})
    if provider != "openai":
        raise ValueError("LLM_PROVIDER must be openai or ollama")
    model = os.getenv(f"{role}_MODEL", os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    from observability.models import ModelMetrics
    if ":" in model or "qwen" in model.lower():
        raise ValueError(f"{role}_MODEL is not an OpenAI model; select LLM_PROVIDER=ollama")
    return ChatOpenAI(model=model, temperature=temperature, timeout=timeout,
                      api_key=os.getenv("OPENAI_API_KEY") or "unconfigured",
                      callbacks=[ModelMetrics(model)], max_retries=1, max_tokens=max_tokens)


def get_supervisor_llm(temperature: float = 0.0):
    return _client("SUPERVISOR", temperature)


def get_planner_llm(temperature: float = 0.0):
    return _client("PLANNER", temperature)


def get_qa_llm(temperature: float = 0.1):
    return _client("QA", temperature)


def get_chat_llm(temperature: float = 0.0):
    return _client("QA", temperature)


def invoke_model(client, prompt, **kwargs):
    from runtime.turn import checkpoint, current_turn
    import time
    checkpoint('model invocation')
    turn = current_turn()
    if turn and isinstance(client, ChatOpenAI):
        kwargs['timeout'] = min(float(os.getenv('LLM_TIMEOUT_SECONDS', '20')),
                                max(.001, turn.context.deadline - time.monotonic()))
    result = client.invoke(prompt, **kwargs)
    checkpoint('model response')
    return result
