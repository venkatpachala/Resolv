"""The shopper widget screens are what a shop's page actually gets."""
import uuid

from fastapi.testclient import TestClient

from controlplane.keys import ensure_tenant
from db.session import init_db
from gateway.main import app


def test_loader_and_chat_window_are_served():
    init_db()
    tenant = "widget_" + uuid.uuid4().hex[:10]
    ensure_tenant(tenant, "Widget Brand")
    with TestClient(app) as client:
        loader = client.get(f"/widget.js?tenant={tenant}")
        assert loader.status_code == 200 and "data-resolv-widget" in loader.text
        window = client.get(f"/w/{tenant}")
        assert window.status_code == 200
        assert f'data-tenant="{tenant}"' in window.text
        assert "/_resolv/static/js/widget-chat.js" in window.text
        assert client.get("/w/no-such-brand").status_code == 404
