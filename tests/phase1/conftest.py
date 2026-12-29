"""Phase 1 (brand owner gets in) tests, run against the one app there is: ``gateway.main``."""
from __future__ import annotations

import os
import re
import uuid

os.environ.setdefault("OPS_PASSWORD", "test-ops-password")
os.environ.setdefault("OPS_SESSION_SECRET", "test-ops-secret")

import pytest
from fastapi.testclient import TestClient

from db.session import init_db
from gateway.main import app
from identity.registration import COOKIE, flow_csrf
from tests.registration_helpers import captured_registration_code

init_db()

PASSWORD = "correct-horse-battery"
ORIGIN = "https://testserver"


def proof(page: str, action: str) -> str:
    """The hidden _csrf value of the form on this page that posts to ``action``."""
    form = re.search(rf'<form[^>]*action="{re.escape(action)}"[^>]*>.*?</form>', page, re.S)
    assert form, f"no form posting to {action}"
    return re.search(r'name="_csrf" value="([^"]*)"', form.group(0)).group(1)


def log_out(browser, **extra):
    data = {"_csrf": proof(browser.get("/app/account").text, "/logout"), **extra}
    return browser.post("/logout", data=data, follow_redirects=False)


@pytest.fixture
def client():
    """A fresh browser for every test: own cookies, own address, and the Origin header a browser sends."""
    peer = uuid.uuid4().int
    return TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN},
                      client=(f"198.18.{(peer >> 8) % 256}.{peer % 256}", 49152))


@pytest.fixture
def signed_in(client):
    """The same browser after signing up and typing the emailed code."""
    client.email = f"p1-{uuid.uuid4().hex[:10]}@brand.test"
    created = client.post("/signup", data={"email": client.email, "password": PASSWORD, "brand": "Phase One Co"},
                          follow_redirects=False)
    assert created.status_code == 303, created.text
    token = client.cookies[COOKIE]
    verified = client.post("/v1/auth/verify-email",
                           data={"code": captured_registration_code(token), "_csrf": flow_csrf(token)},
                           follow_redirects=False)
    assert verified.status_code == 303, verified.text
    return client


@pytest.fixture
def owner(signed_in):
    """An account that exists, with its browser logged out again."""
    assert log_out(signed_in).status_code == 303
    return {"email": signed_in.email, "password": PASSWORD}
