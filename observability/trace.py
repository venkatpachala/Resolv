"""Follow one chat message through the log.

    uv run python -m observability.trace                 the latest chat message
    uv run python -m observability.trace <request_id>    a specific one (the widget reply and the
                                                         x-request-id header both carry it)
    uv run python -m observability.trace --file logs/dev.log
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

_NOISE = {"timestamp", "level", "message", "logger", "event", "request_id", "node", "case_id",
          "customer_id", "session_id"}


def _decode(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    return raw.decode("utf-8-sig", errors="replace")


def load_records(path: Path) -> list[dict]:
    records = []
    for line in _decode(Path(path).read_bytes()).splitlines():
        start = line.find("{")
        if start < 0:
            continue
        try:
            record = json.loads(line[start:])
        except ValueError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def latest_chat_request_id(records: list[dict]) -> Optional[str]:
    for record in reversed(records):
        if record.get("event") == "request_received" and record.get("request_id"):
            return record["request_id"]
    return None


def _seconds(record: dict) -> float:
    return datetime.fromisoformat(str(record["timestamp"]).rstrip("Z")).timestamp()


def _detail(record: dict) -> str:
    event = record.get("event")
    ms = f"{record['latency_ms']}ms" if "latency_ms" in record else ""
    if event == "external_call":
        tokens = ""
        if record.get("input_tokens") or record.get("output_tokens"):
            tokens = f"{record.get('input_tokens', 0)} in / {record.get('output_tokens', 0)} out tokens"
        parts = [record.get("provider"), record.get("call"), record.get("status"), ms, tokens, record.get("error_type")]
    elif event in ("tool_success", "tool_error"):
        parts = [record.get("tool"), record.get("provider"), "ok" if event == "tool_success" else "FAILED",
                 ms, f"attempts={record['attempts']}" if "attempts" in record else "", record.get("error_code")]
    elif event == "request":
        parts = [record.get("path"), record.get("status"), ms]
    else:
        parts = [f"{k}={str(v)[:40]}" for k, v in record.items() if k not in _NOISE and v not in (None, "", [])][:6]
    return " ".join(str(p) for p in parts if p not in (None, ""))


def render(records: list[dict], request_id: str) -> str:
    chosen = [r for r in records if r.get("request_id") == request_id and "timestamp" in r]
    if not chosen:
        return f"no log lines found for request {request_id}"
    start = _seconds(chosen[0])
    tenant = next((r["tenant_id"] for r in chosen if r.get("tenant_id")), "-")
    lines = [f"request {request_id}  tenant={tenant}  {len(chosen)} log lines"]
    for record in chosen:
        lines.append(f"  +{_seconds(record) - start:.3f}s  {str(record.get('node') or '-'):<11} "
                     f"{record.get('event') or record.get('message')}  {_detail(record)}".rstrip())
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Follow one chat message through the log.")
    parser.add_argument("request_id", nargs="?", help="default: the latest chat message")
    parser.add_argument("--file", help="default: logs/dev.log, written when the product runs through scripts/dev.ps1")
    args = parser.parse_args(argv)
    path = Path(args.file) if args.file else next((Path(p) for p in ("logs/dev.log",) if Path(p).exists()), None)
    if path is None or not path.exists():
        print("no logs/dev.log yet: start the product with scripts/dev.ps1, send a chat message, then run this again", file=sys.stderr)
        return 1
    records = load_records(path)
    request_id = args.request_id or latest_chat_request_id(records)
    if not request_id:
        print(f"no chat message found in {path}", file=sys.stderr)
        return 1
    print(render(records, request_id))
    return 0


if __name__ == "__main__":
    sys.exit(main())
