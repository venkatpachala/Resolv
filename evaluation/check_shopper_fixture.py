"""Cross-platform subprocess qualification of the disposable shopper fixture.

No development database, model/provider calls or external mail. Run on Linux
and native Windows with python -m evaluation.check_shopper_fixture.
"""
from __future__ import annotations

import json
from pathlib import Path
from queue import Empty, Queue
import socket
import subprocess
import sys
from threading import Thread
import time

import httpx


def main():
    root = Path(__file__).resolve().parents[1]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen(
        [sys.executable, "-m", "evaluation.shopper_fixture", "--port", str(port)],
        cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace",
    )
    ready: Queue[Path] = Queue()

    def read_status():
        with process.stdout as output:
            for line in output:
                if line.startswith("Server-side merchant fixture credential file"):
                    ready.put(Path(line.split(": ", 1)[1].strip()))

    # A pipe avoids an inherited Windows file handle racing temp-directory cleanup.
    reader = Thread(target=read_status, daemon=True)
    reader.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with httpx.Client(base_url=base, timeout=30) as shopper:
            for _ in range(120):
                if process.poll() is not None:
                    raise RuntimeError("Synthetic fixture exited before readiness")
                try:
                    if shopper.get("/health").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.5)
            else:
                raise RuntimeError("Synthetic fixture did not become healthy")
            try:
                credential_path = ready.get(timeout=5)
            except Empty:
                raise RuntimeError("Synthetic fixture did not announce its credential file") from None
            credentials = json.loads(credential_path.read_text(encoding="utf-8"))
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
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        reader.join(timeout=5)
        if reader.is_alive():
            raise RuntimeError("Shopper fixture output did not close")



if __name__ == "__main__":
    main()
