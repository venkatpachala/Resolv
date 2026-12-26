"""Read or adjust one account in the loopback browser fixture's disposable database.

Use --open for manual recovery; the reset URL is sent to the default browser,
never logged. The JSON pipe is used by Playwright and is not an evidence file.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from urllib.parse import parse_qs, urlsplit
import webbrowser

from cryptography.fernet import Fernet


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--stdio", action="store_true")
    args = parser.parse_args()
    if not args.email.endswith("@example.test") or args.open == args.stdio:
        parser.error("Use a synthetic @example.test address and exactly one output mode")
    state = json.loads(Path(os.environ["BROWSER_FIXTURE_STATE_FILE"]).read_text(encoding="utf-8"))
    database = Path(state["db"]).resolve(strict=True)
    if (database.name != "browser.db" or not database.parent.name.startswith("resolv-browser-")
            or database.parent.parent != Path(tempfile.gettempdir()).resolve()):
        raise RuntimeError("Expected the dedicated browser fixture database")
    command = json.load(sys.stdin) if args.stdio else {"action": "mail"}
    with sqlite3.connect(database.as_uri() + "?mode=rw", uri=True) as db:
        account = db.execute("SELECT id, tenant_id FROM owner_accounts WHERE email=?", (args.email,)).fetchone()
        if account is None:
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
        if not webbrowser.open(result["url"]):
            raise RuntimeError("Could not open the default browser")
    else:
        print(json.dumps(result))


if __name__ == "__main__":
    main()
