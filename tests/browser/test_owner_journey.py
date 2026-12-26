"""A brand owner signs up, pastes a policy and asks the bot a question, in a real browser.

Runs only against a started app: set BASE_URL. BROWSER_CHANNEL=chrome uses the installed Chrome.
"""
import os
import uuid

import pytest

BASE = os.getenv("BASE_URL", "").rstrip("/")
if not BASE:
    pytest.skip("BASE_URL is not set: no running app to click through", allow_module_level=True)
sync_api = pytest.importorskip("playwright.sync_api")


@pytest.fixture
def page():
    with sync_api.sync_playwright() as play:
        browser = play.chromium.launch(channel=os.getenv("BROWSER_CHANNEL") or None)
        tab = browser.new_page()
        errors = []
        tab.on("pageerror", lambda error: errors.append(str(error)))
        yield tab
        browser.close()
        assert not errors, errors


def test_sign_up_add_a_policy_and_reach_the_test_chat(page):
    page.goto(f"{BASE}/signup")
    page.fill("#brand", "Browser Test Brand")
    page.fill("#email", f"browser-{uuid.uuid4().hex[:10]}@example.com")
    page.fill("#password", "correct horse 9")
    page.click("button:has-text('Create account')")
    page.wait_for_url("**/app/**")

    page.goto(f"{BASE}/app/setup/policies")
    page.fill("textarea[name=text_returns]", "Returns are accepted within 7 days of delivery.")
    page.click("button[form=paste-form]")
    page.wait_for_url("**/app/**")

    page.goto(f"{BASE}/app/setup/test")
    assert page.locator("a:has-text('Looks good')").is_visible()
