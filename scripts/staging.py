"""Run Resolv against real test accounts (staging), and check those accounts before you do.

    uv run python scripts/staging.py init     create .env.staging from .env.staging.example
    uv run python scripts/staging.py check    every account, by name only: no key is printed
    uv run python scripts/staging.py set-url https://x.trycloudflare.com   new tunnel address
    uv run python scripts/staging.py serve    the app on 127.0.0.1:8000 with the staging settings

Settings come from .env, then the staging defaults below, then .env.staging (git-ignored), each
overriding the one before. Staging runs in production mode against the Supabase app login, so it
meets the same start-up rules production does.
"""
from __future__ import annotations

import os
import smtplib
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GOOGLE_DISCOVERY = "https://accounts.google.com/.well-known/openid-configuration"
TURNSTILE_VERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
STRIPE_BALANCE = "https://api.stripe.com/v1/balance"
SHOPIFY_CALLBACK = "/app/connections/shopify/callback"
GOOGLE_CALLBACK = "/auth/google/callback"


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name, value = name.strip(), value.strip()
        if name.startswith("export "):
            name = name[7:].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[name] = value
    return values


def staging_env(root: Path = ROOT) -> dict[str, str]:
    """.env, then the staging defaults, then .env.staging."""
    merged = parse_env_file(root / ".env")
    merged.update({
        "APP_ENV": "production",
        "TOOLS_MODE": "live",
        "COOKIE_SECURE": "1",
        "SENTRY_ENVIRONMENT": "staging",
        "LOG_FILE": str(root / "logs" / "staging.log"),
        "DATABASE_URL": merged.get("SUPABASE_DATABASE_URL", ""),
    })
    merged.update(parse_env_file(root / ".env.staging"))
    return merged


@dataclass
class Result:
    name: str
    status: str  # ok | fail | skip | warn
    detail: str


def _public(env: dict[str, str]) -> str:
    return env.get("PUBLIC_APP_URL", "").rstrip("/")


def _pair(env, names, label) -> Result | None:
    """None when both are set; skip when neither; fail when only some are."""
    have = [n for n in names if env.get(n)]
    if len(have) == len(names):
        return None
    if not have:
        return Result(label, "skip", f"not set up ({', '.join(names)} empty)")
    missing = [n for n in names if n not in have]
    return Result(label, "fail", f"{', '.join(missing)} empty while {', '.join(have)} is set")


def check_settings(env: dict[str, str]) -> Result:
    saved = dict(os.environ)
    try:
        os.environ.update({**env, "APP_ENV": "production"})  # staging always meets production's rules
        from controlplane.settings import validate_environment
        from tools.shopify.auth import shopify_api_version

        validate_environment()
        shopify_api_version()
    except Exception as error:  # the message names settings, never their values
        return Result("settings", "fail", str(error))
    finally:
        os.environ.clear()
        os.environ.update(saved)
    if len(env.get("METRICS_TOKEN", "")) < 16:
        return Result("settings", "fail", "METRICS_TOKEN needs at least 16 characters (it guards /metrics)")
    return Result("settings", "ok", "production start-up rules pass; PUBLIC_APP_URL is https")


def check_database(env: dict[str, str], engine_factory=None) -> Result:
    url = env.get("DATABASE_URL", "")
    if not url.startswith(("postgres://", "postgresql")):
        return Result("database", "fail", "DATABASE_URL is not Postgres (set SUPABASE_DATABASE_URL in .env)")
    from sqlalchemy import create_engine, inspect, text

    if engine_factory is None:
        def engine_factory(u):
            return create_engine(u.replace("postgresql://", "postgresql+psycopg2://", 1), pool_pre_ping=True)
    try:
        engine = engine_factory(url)
        with engine.connect() as conn:
            user, superuser, bypass = conn.execute(text(
                "SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")).one()
            locked = conn.execute(text(
                "SELECT relrowsecurity AND relforcerowsecurity FROM pg_class "
                "WHERE relname = 'resolv_brand_profiles'")).scalar()
        tables = set(inspect(engine).get_table_names())
        engine.dispose()
    except Exception as error:
        return Result("database", "fail", f"cannot connect or read: {type(error).__name__}")
    if superuser or bypass:
        return Result("database", "fail", f"login {user} can bypass row-level security; use the d2c_app login")
    needed = {"resolv_owner_sessions", "resolv_attempts", "resolv_password_resets",
              "resolv_oauth_states", "resolv_brand_profiles", "tenants", "owner_accounts", "tenant_connections"}
    missing = sorted(needed - tables)
    if missing:
        return Result("database", "fail", f"tables missing: {', '.join(missing)}. Run scripts/supabase_setup.py")
    if not locked:
        return Result("database", "fail", "resolv_brand_profiles has no tenant lock. Run scripts/supabase_setup.py")
    return Result("database", "ok", f"login {user}, cannot bypass row-level security, tables and tenant lock in place")


def check_google(env, http) -> Result:
    partial = _pair(env, ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"], "google")
    if partial:
        return partial
    if not env["GOOGLE_CLIENT_ID"].endswith(".apps.googleusercontent.com"):
        return Result("google", "fail", "GOOGLE_CLIENT_ID does not look like a Google OAuth client id")
    try:
        issuer = http.get(GOOGLE_DISCOVERY, timeout=8.0).json().get("issuer")
    except Exception as error:
        return Result("google", "fail", f"Google sign-in discovery unreachable: {type(error).__name__}")
    if issuer != "https://accounts.google.com":
        return Result("google", "fail", "Google sign-in discovery gave an unexpected issuer")
    return Result("google", "ok", f"client set; redirect URI to register: {_public(env)}{GOOGLE_CALLBACK}")


def check_turnstile(env, http) -> Result:
    partial = _pair(env, ["TURNSTILE_SITE_KEY", "TURNSTILE_SECRET_KEY"], "turnstile")
    if partial:
        return partial
    try:
        reply = http.post(TURNSTILE_VERIFY, timeout=8.0,
                          data={"secret": env["TURNSTILE_SECRET_KEY"], "response": "staging-check"}).json()
    except Exception as error:
        return Result("turnstile", "fail", f"Cloudflare unreachable: {type(error).__name__}")
    if "invalid-input-secret" in reply.get("error-codes", []):
        return Result("turnstile", "fail", "Cloudflare refused TURNSTILE_SECRET_KEY")
    kind = "Cloudflare test keys (every check passes)" if reply.get("success") else "secret accepted by Cloudflare"
    return Result("turnstile", "ok", kind)


def check_shopify(env) -> Result:
    partial = _pair(env, ["SHOPIFY_API_KEY", "SHOPIFY_API_SECRET"], "shopify")
    if partial:
        return partial
    return Result("shopify", "ok", f"app key set (the secret is proven on first connect); "
                                   f"redirect URL to allow: {_public(env)}{SHOPIFY_CALLBACK}")


def check_stripe(env, http) -> Result:
    key = env.get("STRIPE_SECRET_KEY", "")
    if not key:
        return Result("stripe", "skip", "STRIPE_SECRET_KEY empty (the owner pastes a key on Connections anyway)")
    if not key.startswith(("sk_test_", "rk_test_")):
        return Result("stripe", "fail", "STRIPE_SECRET_KEY is not a test-mode key; staging uses test keys only")
    try:
        status = http.get(STRIPE_BALANCE, timeout=8.0, auth=(key, "")).status_code
    except Exception as error:
        return Result("stripe", "fail", f"Stripe unreachable: {type(error).__name__}")
    if status != 200:
        return Result("stripe", "fail", f"Stripe refused the test key (HTTP {status})")
    return Result("stripe", "ok", "test key accepted (read-only balance call)")


def check_smtp(env, smtp_factory=smtplib.SMTP) -> Result:
    host = env.get("SMTP_HOST", "")
    if not host:
        return Result("smtp", "fail", "SMTP_HOST empty: password-reset mail is never sent in production mode")
    if not env.get("SMTP_FROM"):
        return Result("smtp", "fail", "SMTP_FROM empty")
    try:
        with smtp_factory(host, int(env.get("SMTP_PORT") or 587), timeout=10) as smtp:
            smtp.starttls()
            if env.get("SMTP_USERNAME"):
                smtp.login(env["SMTP_USERNAME"], env.get("SMTP_PASSWORD", ""))
    except smtplib.SMTPAuthenticationError:
        return Result("smtp", "fail", "mail server refused SMTP_USERNAME / SMTP_PASSWORD")
    except Exception as error:
        return Result("smtp", "fail", f"mail server unreachable: {type(error).__name__}")
    return Result("smtp", "ok", "signed in to the mail server (nothing sent)")


def check_proxy(env) -> Result:
    trusted = [ip.strip() for ip in env.get("TRUSTED_PROXY_IPS", "").split(",") if ip.strip()]
    if not trusted:
        return Result("cloudflare", "warn", "TRUSTED_PROXY_IPS empty: lockouts count the tunnel's address, "
                                            "not the owner's (set 127.0.0.1 when cloudflared runs here)")
    return Result("cloudflare", "ok", f"visitor address read from CF-Connecting-IP for {len(trusted)} proxy address(es)")


def check_public_url(env, http) -> Result:
    try:
        status = http.get(_public(env) + "/health", timeout=8.0).status_code
    except Exception:
        return Result("public url", "warn", "not reachable yet: start the app and the tunnel, then check again")
    return Result("public url", "ok" if status == 200 else "warn", f"/health answered HTTP {status}")


def run_checks(env, http=None, engine_factory=None, smtp_factory=smtplib.SMTP) -> list[Result]:
    if http is None:
        import httpx as http
    return [
        check_settings(env),
        check_database(env, engine_factory),
        check_google(env, http),
        check_turnstile(env, http),
        check_shopify(env),
        check_stripe(env, http),
        check_smtp(env, smtp_factory),
        check_proxy(env),
        check_public_url(env, http),
    ]


def report(results: list[Result]) -> int:
    for r in results:
        print(f"  {r.status:<5} {r.name:<11} {r.detail}")
    failed = [r.name for r in results if r.status == "fail"]
    print("staging ready" if not failed else f"not ready: {', '.join(failed)}")
    return 1 if failed else 0


def serve(env: dict[str, str]) -> None:
    os.environ.update(env)
    (ROOT / "logs").mkdir(exist_ok=True)
    import uvicorn

    uvicorn.run("resolv.app:app", host="127.0.0.1", port=int(env.get("STAGING_PORT") or 8000))


def init(root: Path = ROOT) -> str:
    """Create .env.staging with fresh random values. Never overwrites one that exists."""
    import secrets

    from cryptography.fernet import Fernet

    target = root / ".env.staging"
    if target.exists():
        return ".env.staging already exists: left as it is"
    generated = {"CREDENTIAL_ENCRYPTION_KEYS": Fernet.generate_key().decode(),
                 "METRICS_TOKEN": secrets.token_urlsafe(32)}
    lines = []
    for line in (root / ".env.staging.example").read_text(encoding="utf-8").splitlines():
        name = line.split("=", 1)[0]
        lines.append(f"{name}={generated[name]}" if name in generated and line == f"{name}=" else line)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ".env.staging created; fill in the empty names (docs/setup/staging-real-accounts.md)"


def register_list(public: str) -> str:
    public = public.rstrip("/")
    return ("Register this address (it changes with every quick tunnel):\n"
            f"  Google  Authorized redirect URI : {public}{GOOGLE_CALLBACK}\n"
            f"  Shopify App URL                 : {public}/app/connections\n"
            f"  Shopify Allowed redirection URL : {public}{SHOPIFY_CALLBACK}")


def set_public_url(url: str, root: Path = ROOT) -> str:
    """Point PUBLIC_APP_URL in .env.staging at a new tunnel address; every other line stays."""
    url = url.strip().rstrip("/")
    if not url.startswith("https://"):
        raise ValueError("the public address must be https")
    target = root / ".env.staging"
    lines = target.read_text(encoding="utf-8").splitlines() if target.exists() else []
    found = False
    for i, line in enumerate(lines):
        if line.split("=", 1)[0].strip() == "PUBLIC_APP_URL":
            lines[i], found = f"PUBLIC_APP_URL={url}", True
    if not found:
        lines.append(f"PUBLIC_APP_URL={url}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return f"PUBLIC_APP_URL set to {url}\n" + register_list(url)


def tunnel_url(log: Path) -> str:
    """The quick tunnel's address, from cloudflared's log, or '' until it has one."""
    import re

    if not log.is_file():
        return ""
    found = re.findall(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", log.read_text(encoding="utf-8", errors="replace"))
    return found[-1] if found else ""


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else "check"
    if command == "init":
        print(init())
        return 0
    if command == "set-url" and len(argv) > 2:
        print(set_public_url(argv[2]))
        return 0
    if command == "tunnel-url" and len(argv) > 2:
        print(tunnel_url(Path(argv[2])))
        return 0
    env = staging_env()
    if command == "check":
        return report(run_checks(env))
    if command == "serve":
        serve(env)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
