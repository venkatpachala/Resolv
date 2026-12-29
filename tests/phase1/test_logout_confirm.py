"""Log out asks first in the new console. The older pages sign out straight away."""
from pathlib import Path

SCRIPT = "/_resolv/static/js/logout-confirm.js"


def test_the_console_loads_the_confirmation(signed_in):
    page = signed_in.get("/app/account").text
    assert 'action="/logout"' in page and SCRIPT in page
    assert signed_in.get(SCRIPT).status_code == 200


def test_the_dialog_asks_the_question():
    script = (Path(__file__).resolve().parents[2] / "resolv/web/static/js/logout-confirm.js").read_text(encoding="utf-8")
    assert "Are you sure you want to log out?" in script
