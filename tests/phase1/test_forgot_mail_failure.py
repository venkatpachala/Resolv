"""A mail outage must not show which emails have an account."""
import logging
import smtplib


def test_a_failed_send_looks_the_same_as_an_unknown_email(client, owner, monkeypatch, caplog):
    def refuse(to, subject, text):
        raise smtplib.SMTPRecipientsRefused({to: (550, b"refused")})

    monkeypatch.setattr("resolv.mail.send", refuse)
    client.cookies.clear()
    with caplog.at_level(logging.ERROR, logger="resolv.reset"):
        known = client.post("/forgot-password", json={"email": owner["email"]})
    unknown = client.post("/forgot-password", json={"email": "nobody@example.com"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json()) == (200, known.json())
    assert "SMTPRecipientsRefused" in caplog.text
    assert owner["email"] not in caplog.text and "token=" not in caplog.text
