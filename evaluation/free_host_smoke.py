"""Container contract checks with a restricted runtime and synthetic owner.

Run inside the API container in the isolated CI stack. It creates synthetic rows.
"""
import uuid
import requests


def main():
    from db.session import engine
    from identity.accounts import signup
    from sqlalchemy import text

    with engine.connect() as connection:
        assert connection.execute(text("SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")).scalar_one() is True
        assert connection.execute(text("SELECT current_user")).scalar_one() == "d2c_app"
    base = "http://127.0.0.1:8000"
    landing = requests.get(base + "/", timeout=10)
    landing.raise_for_status()
    assert "Live chat that answers" in landing.text
    assert requests.get(base + "/_resolv/static/css/landing.css", timeout=10).status_code == 200
    # Production mail is deliberately disabled in the container check.
    email = "container-" + uuid.uuid4().hex + "@example.test"
    password = uuid.uuid4().hex
    response = requests.post(base + "/signup", timeout=30,
        headers={"accept": "application/json"}, json={
            "email": email, "password": password, "brand": "Container contract test"})
    assert response.status_code == 503 and "d2c_owner" not in response.cookies
    # Internal provisioning in the disposable CI database exercises normal
    # legacy-owner login; no public endpoint can bypass mailbox verification.
    created = signup(email, password, brand_name="Container contract test")
    owner = requests.Session()
    authenticated = owner.post(base + "/login", json={"email": email, "password": password}, timeout=30)
    assert authenticated.status_code == 200 and authenticated.cookies.get("d2c_owner")
    assert authenticated.json()["tenant_id"] == created["tenant_id"]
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
    print("Container contract PASS: production startup, V3 landing and assets, mail-disabled signup, legacy login, tenant settings, role boundaries and worker readiness")


if __name__ == "__main__":
    main()
