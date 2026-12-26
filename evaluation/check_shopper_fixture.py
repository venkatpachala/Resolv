"""Cross-platform subprocess qualification of the disposable shopper fixture.

No development database, model/provider calls or external mail. Run on Linux
and native Windows with python -m evaluation.check_shopper_fixture.
"""
from __future__ import annotations

import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx


def main():
    root = Path(__file__).resolve().parents[1]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="resolv-fixture-check-") as work:
        log = Path(work) / "fixture.log"
        with log.open("w", encoding="utf-8") as output:
            process = subprocess.Popen(
                [sys.executable, "-m", "evaluation.shopper_fixture", "--port", str(port)],
                cwd=root, stdout=output, stderr=subprocess.STDOUT,
            )
            try:
                base = f"http://127.0.0.1:{port}"
                with httpx.Client(base_url=base, timeout=30) as shopper:
                    for _ in range(120):
                        if process.poll() is not None:
                            raise RuntimeError("Synthetic fixture exited before readiness: " + log.read_text(encoding="utf-8"))
                        try:
                            if shopper.get("/health").status_code == 200:
                                break
                        except httpx.TransportError:
                            pass
                        time.sleep(0.5)
                    else:
                        raise RuntimeError("Synthetic fixture did not become healthy")
                    lines = log.read_text(encoding="utf-8").splitlines()
                    credential_line = next(line for line in lines if line.startswith("Server-side merchant fixture credential file"))
                    credentials = json.loads(Path(credential_line.split(": ", 1)[1]).read_text(encoding="utf-8"))
                    assert shopper.get("/w/shopper_demo/config").json()["state"] == "active"
                    opened = shopper.post("/w/shopper_demo/session", json={"customer_ref": "synthetic"})
                    assert opened.status_code == 200
                    capability = opened.json()["session_id"]
                    assert "httponly" in opened.headers["set-cookie"].lower()
                    first = shopper.post("/v1/chat", json={"message": "What is the return policy?"})
                    assert first.status_code == 200, first.text
                    body = first.json()
                    assert body["citations"] and body["disposition"] == "answered"
                    case = body["case_id"]
                    follow = shopper.post("/v1/chat", json={"message": "Does the return policy require original packaging?"})
                    assert follow.status_code == 200 and follow.json()["case_id"] == case
                    history_path = f"/v1/customer/cases/{case}/messages"
                    history = shopper.get(history_path).json()["items"]
                    assert [turn["role"] for turn in history] == ["user", "assistant", "user", "assistant"]
                    with httpx.Client(base_url=base, timeout=30, headers={"Authorization": "Session " + capability}) as resumed:
                        assert resumed.get(history_path).json()["items"] == history
                    handoff = shopper.post(f"/v1/customer/cases/{case}/handoff", json={"email": "shopper@example.invalid", "order_number": "SYNTHETIC-1"})
                    assert handoff.status_code == 200 and handoff.json()["status"] == "human_owned"
                    assert handoff.json()["notification_status"] == "unavailable"
                    assert shopper.post("/v1/chat", json={"message": "A person please"}).json()["disposition"] == "human_owned"
                    with httpx.Client(base_url=base, timeout=30, headers={"Authorization": credentials["authorization"], "Idempotency-Key": "fixture-reply"}) as merchant:
                        reply = merchant.post(f"/v1/desk/cases/{case}/reply", json={"body": "Synthetic merchant reply."})
                        assert reply.status_code == 200, reply.text
                    delivered = shopper.get(history_path).json()["items"]
                    assert sum(turn["text"] == "Synthetic merchant reply." for turn in delivered) == 1
                    with httpx.Client(base_url=base, timeout=30) as stranger:
                        assert stranger.get(history_path).status_code == 401
                print("Shopper fixture PASS: startup, activation, chat, follow-up, history, resume, handoff, merchant reply and unauthorized access")
            finally:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


if __name__ == "__main__":
    main()
