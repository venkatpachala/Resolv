"""Generate host-only configuration once. No cloud account or paid API required."""
from __future__ import annotations

import argparse
import base64
import ipaddress
import os
from pathlib import Path
import re
import secrets


def initialize(folder: Path, hostname: str, email: str, recipient: str) -> bool:
    if not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", hostname):
        raise ValueError("hostname must be a public DNS name without scheme, port or path")
    if hostname.endswith((".localhost", ".local", ".example", ".invalid")):
        raise ValueError("use a public hostname pointing to the VM")
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        raise ValueError("a public DNS name is required")
    if not re.fullmatch(r"[a-zA-Z0-9._+%-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,63}", email):
        raise ValueError("a valid certificate contact email is required")
    if not re.fullmatch(r"age1[a-z0-9]{40,100}", recipient):
        raise ValueError("provide an age public recipient, never a private key")
    folder = folder.resolve()
    names = ("app.env", "database.env", "migration.env", "edge.env", "backup-recipient")
    present = [name for name in names if (folder / name).exists()]
    if present:
        if len(present) != len(names):
            raise ValueError("partial configuration exists; restore it instead of rotating database passwords")
        if f"PUBLIC_APP_URL=https://{hostname}\n" not in (folder / "app.env").read_text():
            raise ValueError("existing hostname differs; update domain configuration deliberately")
        return False
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    admin = secrets.token_urlsafe(32)
    app = secrets.token_urlsafe(32)
    url = "postgresql+psycopg2://{}:{}@db:5432/d2c"
    content = {
        "app.env": "\n".join([
            "APP_ENV=production", "FREE_HOSTING=1", "DATABASE_URL=" + url.format("d2c_app", app),
            "PUBLIC_APP_URL=https://" + hostname, "OPS_SESSION_SECRET=" + secrets.token_urlsafe(48),
            "CREDENTIAL_ENCRYPTION_KEYS=" + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
            "METRICS_TOKEN=" + secrets.token_urlsafe(32), "COOKIE_SECURE=1", "ALLOW_LEGACY_ACTOR_HEADERS=0",
            "TOOLS_MODE=mock", "LIVE_REFUNDS_ENABLED=0", "PAYMENT_INTEGRATION_VERIFIED=0",
            "KNOWLEDGE_EMBEDDINGS=none", "LLM_PROVIDER=ollama", "OLLAMA_BASE_URL=http://ollama:11434",
            "SUPERVISOR_MODEL=qwen2.5:3b", "PLANNER_MODEL=qwen2.5:3b", "QA_MODEL=qwen2.5:3b",
            "LLM_TIMEOUT_SECONDS=25", "LLM_MAX_OUTPUT_TOKENS=256", "OLLAMA_NUM_CTX=4096",
            "DAILY_REQUEST_CAP=200", "LANGCHAIN_TRACING_V2=false", "SHOPIFY_API_VERSION=2026-07",
        ]) + "\n",
        "database.env": f"POSTGRES_DB=d2c\nPOSTGRES_USER=d2c_migrator\nPOSTGRES_PASSWORD={admin}\nD2C_APP_DB_PASSWORD={app}\n",
        "migration.env": "APP_ENV=production\nDATABASE_URL=" + url.format("d2c_migrator", admin) + "\n",
        "edge.env": f"APP_HOST={hostname}\nACME_EMAIL={email}\n",
        "backup-recipient": recipient + "\n",
    }
    # Exclusive creation prevents accidentally replacing credentials on a rerun.
    for name, value in content.items():
        fd = os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", newline="\n") as handle:
            handle.write(value)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--hostname", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--backup-recipient", required=True)
    args = parser.parse_args()
    created = initialize(args.directory, args.hostname, args.email, args.backup_recipient)
    print("Host configuration created." if created else "Existing host configuration preserved.")
