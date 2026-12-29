"""The disposable WSL mailbox helper opens the Windows browser without exposing the URL."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tests import browser_fixture_access


@pytest.mark.parametrize("status", [0, 1])
def test_wsl_reset_link_is_passed_to_powershell_on_stdin(monkeypatch, status):
    url = "http://127.0.0.1:18080/reset-password#token=synthetic-fixture"
    launch = Mock(return_value=SimpleNamespace(returncode=status))
    monkeypatch.setattr(browser_fixture_access.platform, "system", lambda: "Linux")
    monkeypatch.setattr(browser_fixture_access.platform, "release", lambda: "6.18.58-microsoft-standard-WSL2")
    monkeypatch.setattr(browser_fixture_access.subprocess, "run", launch)

    if status:
        with pytest.raises(RuntimeError, match="Could not open the Windows default browser") as error:
            browser_fixture_access.open_reset_link(url)
        assert url not in str(error.value)
    else:
        browser_fixture_access.open_reset_link(url)

    (command,), options = launch.call_args
    assert command[0] == "powershell.exe"
    assert all(url not in argument for argument in command)
    assert options["input"] == url + "\n"
    assert options["stdout"] == options["stderr"] == browser_fixture_access.subprocess.DEVNULL
