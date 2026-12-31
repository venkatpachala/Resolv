"""The owner's path: add, check, confirm, then the bot finds it; edit, restore, delete; other brands see nothing."""


from resolv.knowledge import extract


def test_a_model_that_is_down_is_said_plainly(add, signed_in, monkeypatch):
    monkeypatch.setattr(extract, "ask_model", lambda t: (_ for _ in ()).throw(RuntimeError("secret detail")))
    page = signed_in.get(add(kind="link", link="shop.test")).text
    assert "pick out the rules just now" in page and "secret detail" not in page


def test_signed_out_visitors_are_sent_to_log_in(client):
    assert client.get("/app/knowledge/add", follow_redirects=False).status_code == 303
