"""Every call that leaves the process (OpenAI, Ollama, embeddings) leaves one log line.

The line names the provider, model, outcome and time, ties to the request through request_id,
and never carries prompt or answer text.
"""
import logging
import uuid

import pytest
from langchain_core.outputs import LLMResult

from controlplane.tenant_context import use_tenant
from observability.external import timed_external
from observability.models import ModelMetrics


def _lines(caplog):
    return [r.extra_data for r in caplog.records if getattr(r, "extra_data", {}).get("event") == "external_call"]


def test_a_successful_model_call_logs_provider_model_time_and_tokens(caplog):
    caplog.set_level(logging.INFO, logger="d2c_agent")
    metrics, run = ModelMetrics("gpt-4o-mini"), uuid.uuid4()
    with use_tenant("brand-a", request_id="req-123"):
        metrics.on_chat_model_start({}, [[]], run_id=run)
        metrics.on_llm_end(
            LLMResult(generations=[[]], llm_output={"token_usage": {"prompt_tokens": 120, "completion_tokens": 30}}),
            run_id=run,
        )
    [line] = _lines(caplog)
    assert (line["provider"], line["call"], line["status"]) == ("openai", "gpt-4o-mini", "ok")
    assert (line["input_tokens"], line["output_tokens"]) == (120, 30)
    assert line["request_id"] == "req-123" and line["tenant_id"] == "brand-a"
    assert isinstance(line["latency_ms"], int) and line["latency_ms"] >= 0


def test_a_failed_model_call_logs_the_error_type_but_not_its_text(caplog):
    caplog.set_level(logging.INFO, logger="d2c_agent")
    metrics, run = ModelMetrics("gpt-4o-mini"), uuid.uuid4()
    with use_tenant("brand-a", request_id="req-9"):
        metrics.on_chat_model_start({}, [[]], run_id=run)
        metrics.on_llm_error(TimeoutError("customer asked: where is my order 12345 jane@example.com"), run_id=run)
    [line] = _lines(caplog)
    assert line["status"] == "error" and line["error_type"] == "TimeoutError"
    assert "jane" not in str(line) and "12345" not in str(line)


def test_ollama_calls_are_labelled_with_their_own_provider(caplog):
    caplog.set_level(logging.INFO, logger="d2c_agent")
    metrics, run = ModelMetrics("qwen2.5:3b", provider="ollama"), uuid.uuid4()
    metrics.on_chat_model_start({}, [[]], run_id=run)
    metrics.on_llm_end(LLMResult(generations=[[]], llm_output={}), run_id=run)
    [line] = _lines(caplog)
    assert line["provider"] == "ollama" and line["input_tokens"] == 0


def test_timed_external_logs_ok_and_returns_the_value(caplog):
    caplog.set_level(logging.INFO, logger="d2c_agent")
    with use_tenant("brand-a", request_id="req-5"):
        with timed_external("openai", "embeddings.embed_query", model="text-embedding-3-small") as call:
            call.note(items=1)
    [line] = _lines(caplog)
    assert (line["provider"], line["call"], line["status"], line["items"]) == ("openai", "embeddings.embed_query", "ok", 1)
    assert line["model"] == "text-embedding-3-small" and line["request_id"] == "req-5"


def test_timed_external_logs_the_failure_and_still_raises(caplog):
    caplog.set_level(logging.INFO, logger="d2c_agent")
    with pytest.raises(ConnectionError):
        with timed_external("openai", "embeddings.embed_documents"):
            raise ConnectionError("boom with secret sk_test_abcdef123456")
    [line] = _lines(caplog)
    assert line["status"] == "error" and line["error_type"] == "ConnectionError"
    assert "sk_test" not in str(line)
