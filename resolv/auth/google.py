"""Sign in with Google (Part 4): OpenID Connect, authorization code with PKCE, through a Google Cloud
OAuth client (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET).

The ID token comes straight from Google's token endpoint over TLS, so (OpenID Connect Core 3.1.3.7)
TLS stands in for the signature check; ``check_claims`` still checks issuer, audience, expiry,
nonce and a verified email.
"""
from __future__ import annotations

import base64
import hashlib
import json
import time
from urllib.parse import urlencode

import httpx

from resolv.config import env

AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
ISSUERS = {"https://accounts.google.com", "accounts.google.com"}


def challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def authorize_url(*, redirect_uri: str, state: str, nonce: str, verifier: str) -> str:
    return AUTHORIZE + "?" + urlencode({
        "client_id": env("GOOGLE_CLIENT_ID"), "redirect_uri": redirect_uri, "response_type": "code",
        "scope": "openid email profile", "state": state, "nonce": nonce,
        "code_challenge": challenge(verifier), "code_challenge_method": "S256", "prompt": "select_account",
    })


def _payload(id_token: str) -> dict:
    part = id_token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def exchange_code(code: str, verifier: str, redirect_uri: str) -> dict:
    """Swap the code for Google's ID token and return its claims (not yet checked)."""
    reply = httpx.post(TOKEN, timeout=10.0, data={
        "code": code, "client_id": env("GOOGLE_CLIENT_ID"), "client_secret": env("GOOGLE_CLIENT_SECRET"),
        "redirect_uri": redirect_uri, "grant_type": "authorization_code", "code_verifier": verifier})
    if reply.status_code != 200 or "id_token" not in reply.json():
        raise ValueError("Google did not accept the sign-in")
    return _payload(reply.json()["id_token"])


def check_claims(claims: dict, *, client_id: str, nonce: str) -> dict:
    if claims.get("iss") not in ISSUERS:
        raise ValueError("token was not issued by Google")
    audience = claims.get("aud")
    if audience != client_id and not (isinstance(audience, list) and client_id in audience):
        raise ValueError("token is for a different app")
    if int(claims.get("exp", 0)) <= int(time.time()):
        raise ValueError("token has expired")
    if not nonce or claims.get("nonce") != nonce:
        raise ValueError("token does not belong to this sign-in")
    if claims.get("email_verified") is not True or not claims.get("email"):
        raise ValueError("Google has not verified this email")
    return claims
