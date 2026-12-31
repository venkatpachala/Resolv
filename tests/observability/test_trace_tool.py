"""python -m observability.trace prints one chat message's whole journey, from the log file."""
import json

from observability.trace import latest_chat_request_id, load_records, render


def _line(ts, event, request_id, **fields):
    return json.dumps({"timestamp": f"2026-12-24T10:00:{ts}Z", "level": "INFO", "message": event, "logger": "d2c_agent",
                       "event": event, "request_id": request_id, **fields})


LOG = "\n".join([
    "INFO:     Started server process [1]",
    _line("00.000000", "request_received", "aaa", node="gateway", tenant_id="t1"),
    _line("00.500000", "supervisor_completed", "aaa", node="supervisor", intent="policy_question"),
    _line("01.000000", "request_received", "bbb", node="gateway", tenant_id="t1"),
    _line("01.200000", "external_call", "bbb", node="external", provider="openai", call="gpt-4o-mini",
          status="ok", latency_ms=900, input_tokens=100, output_tokens=20),
    _line("01.250000", "tool_success", "bbb", node="tool", tool="shopify.get_order", provider="shopify", latency_ms=40),
    _line("02.000000", "request", "bbb", node="gateway", path="/v1/chat", status=200, latency_ms=1800),
    "not json at all {",
    _line("02.500000", "request", "zzz", node="gateway", path="/ready", status=200, latency_ms=3),
])


def _write(tmp_path, text=LOG, encoding="utf-8"):
    path = tmp_path / "api.log"
    path.write_bytes(text.encode(encoding))
    return path


def test_the_latest_chat_is_the_default_and_other_requests_are_left_out(tmp_path):
    records = load_records(_write(tmp_path))
    assert latest_chat_request_id(records) == "bbb"
    out = render(records, "bbb")
    assert "request_received" in out and "external_call" in out and "tool_success" in out
    assert "supervisor_completed" not in out and "/ready" not in out


def test_the_timeline_is_in_order_with_seconds_since_the_first_line(tmp_path):
    out = render(load_records(_write(tmp_path)), "bbb").splitlines()
    events = [next(w for w in line.split() if "_" in w or w == "request") for line in out if line.strip().startswith("+")]
    assert events == ["request_received", "external_call", "tool_success", "request"]
    assert out[0].startswith("request bbb") and "+0.000s" in out[1] and "+1.000s" in out[-1]


def test_model_and_tool_lines_show_what_matters(tmp_path):
    out = render(load_records(_write(tmp_path)), "bbb")
    assert "openai" in out and "gpt-4o-mini" in out and "900ms" in out and "100 in / 20 out tokens" in out
    assert "shopify.get_order" in out and "40ms" in out


def test_a_utf16_log_from_powershell_redirection_still_reads(tmp_path):
    records = load_records(_write(tmp_path, encoding="utf-16"))
    assert latest_chat_request_id(records) == "bbb"


def test_an_unknown_request_id_says_so(tmp_path):
    assert "no log lines" in render(load_records(_write(tmp_path)), "nope").lower()


def test_the_app_can_write_its_log_to_a_file_the_trace_tool_reads(tmp_path):
    from observability.logging import attach_log_file, log_event, logger

    path = tmp_path / "nested" / "app.log"
    handler = attach_log_file(logger, path)
    try:
        assert attach_log_file(logger, path) is handler  # asking twice must not double every line
        log_event("request_received", "rid-1", node="gateway", data={"tenant_id": "t1", "message": "private words"})
    finally:
        logger.removeHandler(handler)
        handler.close()
    records = load_records(path)
    assert [r["event"] for r in records] == ["request_received"]
    assert latest_chat_request_id(records) == "rid-1"
    assert "private words" not in path.read_text(encoding="utf-8")
