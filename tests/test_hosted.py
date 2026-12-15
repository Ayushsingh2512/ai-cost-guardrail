import hashlib
import hmac
import json
import secrets
import time

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.hosted import DevelopmentMail, query, secret
from app.main import app, create_app
from app.services.database import SessionLocal


@pytest.fixture
def inbox(monkeypatch):
    mail = []
    monkeypatch.setattr(
        DevelopmentMail,
        "send",
        lambda self, to, subject, body: mail.append(body.split("#")[-1]),
    )
    monkeypatch.setattr(settings, "stub_provider", True)
    monkeypatch.setattr(settings, "environment", "test")
    monkeypatch.setattr(settings, "encryption_key", secrets.token_urlsafe(32) + "=")
    return mail


def register(inbox):
    client = TestClient(
        app,
        base_url="https://testserver",
        headers={"Origin": settings.origin, "X-Guardrail": "1"},
    )
    body = {"email": secret().lower() + "@example.com", "password": secret()}
    assert client.post("/api/auth/signup", json=body).status_code == 200
    result = client.post("/api/auth/verify", json={"token": inbox[-1]})
    assert result.status_code == 200, result.text
    assert (
        "HttpOnly" in result.headers["set-cookie"]
        and "Secure" in result.headers["set-cookie"]
    )
    return client, body, result.json()["tenant_id"]


def test_production_gating():
    client = TestClient(
        create_app(settings.model_copy(update={"environment": "production"}))
    )
    for path in ("/token", "/tenants/"):
        assert client.post(path).status_code == 404


def test_journey(inbox):
    a, body, t = register(inbox)
    b, other, _ = register(inbox)
    assert (
        a.post("/api/keys", headers={"Origin": "https://wrong.example"}).status_code
        == 403
    )
    assert a.get("/api/me").json()["tenant_id"] == t
    assert b.post("/api/active", json={"tenant_id": t}).status_code == 403
    provider = secret()
    assert a.put("/api/provider", json={"key": provider}).status_code == 200
    assert not b.get("/api/provider").json()["configured"]
    key = a.post("/api/keys").json()["key"]
    k = a.get("/api/keys").json()[0]["id"]
    assert b.get("/api/keys").json() == []
    assert b.delete(f"/api/keys/{k}").status_code == 404
    assert b.post(f"/api/keys/{k}/rotate").status_code == 404
    assert (
        a.put(
            "/api/budget", json={"budget": "11.123456", "thresholds": [80]}
        ).status_code
        == 200
    )
    assert a.get("/api/budget").json()["budget"] == "11.123456"
    response = b.post(
        "/api/v1/chat",
        headers={"Authorization": "Bearer " + key},
        json={"message": "test"},
    )
    assert response.status_code == 200, response.text
    rid = response.json()["request_id"]
    assert a.get("/api/usage?status=completed&sort=actual_cost").json()["total"] == 1
    assert b.get("/api/usage?request_id=" + rid).json()["total"] == 0
    assert a.get("/api/summary").json()["spent"] != "0"
    assert a.get("/api/billing").json()["used"] == 1
    assert b.get("/api/billing").json()["used"] == 0
    export = a.get("/api/export")
    assert rid in export.text and key not in export.text and provider not in export.text
    assert a.post(f"/api/keys/{k}/rotate").status_code == 200
    assert (
        a.post(
            "/api/v1/chat", headers={"Authorization": "Bearer " + key}, json={}
        ).status_code
        == 401
    )
    assert (
        a.post(
            "/api/members", json={"email": other["email"], "role": "member"}
        ).status_code
        == 200
    )
    uid = a.get("/api/members").json()[-1]["user_id"]
    assert b.post("/api/active", json={"tenant_id": t}).status_code == 200
    assert b.get("/api/keys").status_code == 403
    assert a.delete(f"/api/members/{uid}").status_code == 200
    assert b.get("/api/me").status_code == 401
    old = a.cookies["refresh"]
    assert a.post("/api/auth/refresh").status_code == 200
    assert old != a.cookies["refresh"]
    assert a.post("/api/auth/logout").status_code == 200
    assert a.get("/api/me").status_code == 401
    assert a.post("/api/auth/login", json=body).status_code == 200
    assert a.post("/api/auth/forgot", json={"email": body["email"]}).status_code == 200
    assert (
        a.post(
            "/api/auth/reset", json={"password": body["password"], "token": inbox[-1]}
        ).status_code
        == 200
    )
    assert a.get("/api/me").status_code == 401
    assert a.post("/api/auth/login", json=body).status_code == 200
    assert (
        a.request("DELETE", "/api/organisation", json={"confirm": "DELETE"}).status_code
        == 200
    )


def test_webhook(inbox, monkeypatch):
    a, _, t = register(inbox)
    monkeypatch.setattr(settings, "stripe_webhook", secret())
    monkeypatch.setattr(settings, "stripe_secret", "")
    monkeypatch.setattr(settings, "stripe_pro", "price_fixture")
    customer = secret()
    with SessionLocal() as db:
        query(db, "UPDATE controls SET customer=:c WHERE tenant_id=:t", c=customer, t=t)
        db.commit()
    stamp = int(time.time())
    data = json.dumps(
        {
            "id": secret(),
            "object": "event",
            "created": stamp,
            "type": "customer.subscription.updated",
            "data": {
                "object": {
                    "customer": customer,
                    "id": secret(),
                    "status": "active",
                    "items": {"data": [{"price": {"id": "price_fixture"}}]},
                }
            },
        }
    )
    signature = hmac.new(
        settings.stripe_webhook.encode(), f"{stamp}.{data}".encode(), hashlib.sha256
    ).hexdigest()
    assert a.post("/api/webhook", content=data).status_code == 400
    for i in range(2):
        response = a.post(
            "/api/webhook",
            content=data,
            headers={"stripe-signature": f"t={stamp},v1={signature}"},
        )
        assert response.status_code == 200, response.text
        if i:
            assert response.json()["duplicate"]
    assert a.get("/api/billing").json()["plan"] == "Pro"
