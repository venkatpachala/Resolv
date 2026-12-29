"""Read or adjust one account in the loopback browser fixture's disposable database.

Use --open for manual recovery; the reset URL is sent to the default browser,
never logged. The JSON pipe is used by Playwright and is not an evidence file.
"""
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from urllib.parse import parse_qs, urlsplit
import webbrowser

from cryptography.fernet import Fernet


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def open_reset_link(url):
    if platform.system() == "Linux" and "microsoft" in platform.release().lower():
        # Pass the local fixture URL over stdin instead of putting it in a shell command.
        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "$ErrorActionPreference = 'Stop'; Start-Process -FilePath ([Console]::In.ReadLine())"],
                input=url + "\n", text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=15, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            result = None
        if result is None or result.returncode:
            raise RuntimeError("Could not open the Windows default browser from WSL") from None
    elif not webbrowser.open(url, new=2):
        raise RuntimeError("Could not open the default browser")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    output_mode = parser.add_mutually_exclusive_group(required=True)
    output_mode.add_argument("--open", action="store_true")
    output_mode.add_argument("--code", action="store_true")
    output_mode.add_argument("--stdio", action="store_true")
    args = parser.parse_args()
    if not args.email.endswith("@example.test"):
        parser.error("Use a synthetic @example.test address and exactly one output mode")
    state = json.loads(Path(os.environ["BROWSER_FIXTURE_STATE_FILE"]).read_text(encoding="utf-8"))
    database = Path(state["db"]).resolve(strict=True)
    if (database.name != "browser.db" or not database.parent.name.startswith("resolv-browser-")
            or database.parent.parent != Path(tempfile.gettempdir()).resolve()):
        raise RuntimeError("Expected the dedicated browser fixture database")
    command = json.load(sys.stdin) if args.stdio else {"action": "verification" if args.code else "mail"}
    with sqlite3.connect(database.as_uri() + "?mode=rw", uri=True) as db:
        account = db.execute("SELECT id, tenant_id FROM owner_accounts WHERE email=?", (args.email,)).fetchone()
        if command["action"] in {"verification", "expire-verification", "allow-verification-resend"}:
            challenge = db.execute(
                "SELECT id, generation FROM pending_registrations WHERE email=? AND password_hash IS NOT NULL "
                "ORDER BY expires_at DESC LIMIT 1", (args.email,),
            ).fetchone()
            if challenge is None:
                raise RuntimeError("No pending verification for the synthetic address")
            if command["action"] == "allow-verification-resend":
                db.execute("UPDATE pending_registrations SET resend_after=? WHERE id=?", ("2000-01-01", challenge[0]))
                result = {"changed": 1}
            elif command["action"] == "expire-verification":
                db.execute("UPDATE pending_registrations SET code_expires_at=? WHERE id=?", ("2000-01-01", challenge[0]))
                result = {"changed": 1}
            else:
                job = db.execute(
                    "SELECT payload_json FROM delivery_outbox WHERE dedup_key=? AND status='pending'",
                    (f"signup-verification:{challenge[0]}:{challenge[1]}",),
                ).fetchone()
                if job is None:
                    raise RuntimeError("No pending verification email for the synthetic address")
                sealed = json.loads(job[0])["sealed_text"]
                code = Fernet(state["key"].encode()).decrypt(sealed.removeprefix("enc:v2:").encode()).decode()
                if len(code) != 6 or not code.isascii() or not code.isdecimal():
                    raise RuntimeError("Expected a synthetic six-digit code")
                result = {"code": code}
        elif account is None:
            result = {"exists": False}
        elif command["action"] == "expire-session":
            changed = db.execute("UPDATE security_sessions SET expires_at=? WHERE id=? AND actor_id=?",
                                 ("2000-01-01", digest(command["token"]), account[0])).rowcount
            result = {"changed": changed}
        elif command["action"] == "expire-lock":
            changed = db.execute("UPDATE auth_locks SET locked_until=?, window_start=? WHERE id=?",
                                 ("2000-01-01", "2000-01-01", digest("login:owner:" + args.email))).rowcount
            result = {"changed": changed}
        elif command["action"] == "stats":
            resets, used = db.execute("SELECT count(*), count(used_at) FROM password_resets WHERE account_id=?", (account[0],)).fetchone()
            pending = db.execute("SELECT count(*) FROM delivery_outbox WHERE tenant_id=? AND kind='password_reset' AND status='pending'", (account[1],)).fetchone()[0]
            result = {"exists": True, "resets": resets, "used": used, "pending": pending}
        elif command["action"] in {"mail", "expire-reset"}:
            row = db.execute("SELECT payload_json FROM delivery_outbox WHERE tenant_id=? AND kind='password_reset' AND status='pending' ORDER BY created_at DESC LIMIT 1", (account[1],)).fetchone()
            if row is None:
                raise RuntimeError("No pending reset for the synthetic account")
            sealed = json.loads(row[0])["sealed_text"]
            url = Fernet(state["key"].encode()).decrypt(sealed.removeprefix("enc:v2:").encode()).decode()
            token = parse_qs(urlsplit(url).fragment)["token"][0]
            stored = db.execute("SELECT id FROM password_resets WHERE id=? AND account_id=?", (digest(token), account[0])).fetchone()
            assert stored is not None and stored[0] != token
            if command["action"] == "expire-reset":
                db.execute("UPDATE password_resets SET expires_at=? WHERE id=?", ("2000-01-01", digest(token)))
            result = {"url": f"http://127.0.0.1:{state['port']}/reset-password#token={token}"}
        else:
            raise RuntimeError("Unknown fixture action")
    if args.open:
        open_reset_link(result["url"])
    elif args.code:
        print(result["code"])
    else:
        print(json.dumps(result))


if __name__ == "__main__":
    main()
