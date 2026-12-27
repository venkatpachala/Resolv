"""Container contract checks; no model invocation, external merchant call, or seed data.

Run inside the API container in the isolated CI stack. It creates synthetic rows.
"""
import uuid
import requests


def main():
    from db.session import engine
    from sqlalchemy import text

    with engine.connect() as connection:
        assert connection.execute(text("SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")).scalar_one() is True
        assert connection.execute(text("SELECT current_user")).scalar_one() == "d2c_app"
    base = "http://127.0.0.1:8000"
    landing = requests.get(base + "/", timeout=10)
    landing.raise_for_status()
    assert "Live chat that answers" in landing.text
    assert requests.get(base + "/_resolv/static/css/landing.css", timeout=10).status_code == 200
    response = requests.post(base + "/signup", timeout=30,
        headers={"accept": "application/json"}, json={
            "email": "container-" + uuid.uuid4().hex + "@example.test",
            "password": uuid.uuid4().hex, "brand": "Container contract test"})
    response.raise_for_status()
    created = response.json()
    headers = {"Authorization": "Bearer " + created["supervisor_key"]}
    response = requests.get(base + "/v1/desk/settings", headers=headers, timeout=10)
    response.raise_for_status()
    assert response.json()["brand_name"] == "Container contract test"
    response = requests.get(base + "/v1/desk/cases", headers=headers, timeout=10)
    response.raise_for_status()
    assert response.json()["items"] == []
    assert requests.get(base + "/v1/desk/cases", timeout=10).status_code == 401
    widget_headers = {"Authorization": "Bearer " + created["widget_key"]}
    assert requests.get(base + "/v1/desk/cases", headers=widget_headers, timeout=10).status_code == 403
    response = requests.post(base + f"/w/{created['tenant_id']}/session", json={"customer_ref": "synthetic-container-shopper"}, timeout=10)
    response.raise_for_status()
    session = response.json()["session_id"]
    assert requests.get(base + "/v1/desk/cases", headers={"Authorization": "Session " + session}, timeout=10).status_code == 401
    response = requests.get("http://127.0.0.1:8000/ready", timeout=10)
    response.raise_for_status()
    assert response.json()["worker"] == "ok"
    print("Container contract PASS: production startup, V3 landing and assets, signup, tenant settings, role boundaries and worker readiness")


if __name__ == "__main__":
    main()
