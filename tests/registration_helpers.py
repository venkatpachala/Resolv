"""Synthetic registration helpers shared by the authentication tests."""


def captured_registration_code(token):
    from sqlalchemy import select
    from controlplane.vault import open_seal
    from db.models import OutboxRow
    from db.session import SessionLocal
    from identity.security_sessions import digest

    with SessionLocal() as db:
        job = db.scalar(select(OutboxRow).where(
            OutboxRow.kind == "signup_verification",
            OutboxRow.dedup_key.like("signup-verification:" + digest(token) + ":%"),
            OutboxRow.status == "pending",
        ).order_by(OutboxRow.created_at.desc()).limit(1))
        assert job is not None
        return open_seal(job.payload_json["sealed_text"])


def complete_registration(client, email, password, *, form=False):
    from identity.registration import COOKIE, flow_csrf

    data = {"email": email, "password": password}
    response = client.post("/signup", **({"data": data} if form else {"json": data}), follow_redirects=False)
    assert response.status_code == (303 if form else 202)
    assert response.cookies.get("d2c_owner") is None
    token = response.cookies[COOKIE]
    code = captured_registration_code(token)
    proof = flow_csrf(token) if form else response.json()["csrf_token"]
    if form:
        return client.post("/v1/auth/verify-email", data={"code": code, "_csrf": proof}, follow_redirects=False)
    return client.post("/v1/auth/verify-email", json={"code": code}, headers={"X-CSRF-Token": proof})
