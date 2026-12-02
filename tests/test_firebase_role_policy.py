"""Test Flask role policy with the Firebase services replaced by local doubles."""

from backend.nexatech import create_app
from backend.nexatech.presentation import authentication, quotations


def test_firebase_role_policy(monkeypatch):
    monkeypatch.setattr("backend.nexatech.configure_firebase", lambda app: None)
    monkeypatch.setattr(authentication, "resolve_identity", lambda token: {
        "buyer": {"uid": "mine", "role": "customer"},
        "other": {"uid": "someone-else", "role": "customer"},
        "staff": {"uid": "staff", "role": "sales"},
        "admin": {"uid": "admin", "role": "administrator"},
    }.get(token))
    reference = "NXQ-" + "A" * 32
    lookup = {
        "reference": reference, "created_at": "2026-12-01T12:00:00Z", "owner_uid": "mine",
        "pricing": {
            "currency": "KES", "items": [], "subtotal_minor": 0,
            "assembly_charge_minor": 250_000, "total_minor": 250_000,
        },
    }
    monkeypatch.setattr("backend.nexatech.data.firebase_store.find_quotation", lambda ref: lookup)
    app = create_app({"TESTING": True, "FIREBASE_PROJECT_ID": "demo-policy"})
    assert app.test_client().get("/sign-in").status_code == 200
    route = "/quotations/" + reference
    assert app.test_client().get(route).status_code == 404
    assert app.test_client().post("/api/quotations", json={"selections": {}}).status_code == 401
    for token, expected in (("buyer", 200), ("other", 404), ("staff", 200), ("admin", 404)):
        client = app.test_client()
        client.set_cookie("nexatech_firebase_id", token)
        assert client.get(route).status_code == expected
        if token in ("staff", "admin"):
            assert client.post("/api/quotations", json={"selections": {}}).status_code == 403


def test_firebase_login_cookie_and_logout(monkeypatch):
    monkeypatch.setattr("backend.nexatech.configure_firebase", lambda app: None)
    monkeypatch.setattr(authentication, "authenticate", lambda email, password: "token")
    monkeypatch.setattr(authentication, "resolve_identity", lambda token: {"uid": "buyer", "role": "customer"})
    app = create_app({"TESTING": True, "FIREBASE_PROJECT_ID": "demo-policy"})
    client = app.test_client()
    response = client.post("/api/session", json={"email": "buyer@example.test", "password": "test-only"})
    assert response.status_code == 200
    cookie = response.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert client.post("/api/session/end", json={}).status_code == 200
    assert client.get_cookie("nexatech_firebase_id") is None
