import base64
import hashlib
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import email_codes as otp
from app import oauth
from app.core.config import settings
from app.hosted import DevelopmentMail, query, secret
from app.main import app
from app.services.database import SessionLocal
from app.services.redis_client import get_redis_client


def browser():
    return TestClient(
        app,
        base_url=settings.origin,
        headers={"Origin": settings.origin, "X-Guardrail": "1"},
        client=("test-" + uuid4().hex, 5000),
        follow_redirects=False,
    )


@pytest.fixture
def flow(monkeypatch):
    inbox = []
    monkeypatch.setattr(settings, "environment", "test")
    monkeypatch.setattr(settings, "origin", "https://testserver")
    monkeypatch.setattr(settings, "github_id", "fixture")
    monkeypatch.setattr(settings, "github_secret", secret())
    monkeypatch.setattr(settings, "google_id", "fixture")
    monkeypatch.setattr(settings, "google_secret", secret())
    monkeypatch.setattr(settings, "mail_backend", "auto")
    monkeypatch.setattr(
        DevelopmentMail,
        "send",
        lambda self, to, subject, body: inbox.append(body.splitlines()[0].split()[-1]),
    )
    return (
        browser(),
        {"email": uuid4().hex + "@example.com", "password": secret()},
        inbox,
    )


def register(flow):
    client, body, inbox = flow
    assert client.post("/api/auth/signup", json=body).status_code == 200
    assert client.post("/api/auth/verify", json={"token": inbox[-1]}).status_code == 200


def test_digits_and_hash(monkeypatch):
    monkeypatch.setattr(otp.secrets, "randbelow", lambda n: 1)
    assert otp.generate().isdigit() and len(otp.generate()) == 6
    assert otp.signature("a", otp.generate()) != otp.signature("b", otp.generate())
    with pytest.raises(ValidationError):
        otp.Code(token="short")


def test_wrong_attempts_and_resend(flow, capsys, caplog):
    client, body, inbox = flow
    client.post("/api/auth/signup", json=body)
    with SessionLocal() as db:
        stored = query(
            db, "SELECT digest FROM email_codes WHERE address=:e", e=body["email"]
        ).scalar_one()
        assert len(stored) == 64
    assert client.post("/api/auth/login", json=body).status_code == 401
    assert client.post("/api/keys").status_code == 401
    assert client.post("/api/v1/chat", json={"message": "hello"}).status_code == 401
    bad = f"{(int(inbox[-1]) + 1) % 1000000:06d}"
    for _ in range(5):
        assert client.post("/api/auth/verify", json={"token": bad}).status_code == 400
    assert (
        "Too many"
        in client.post("/api/auth/verify", json={"token": inbox[-1]}).json()["detail"]
    )
    limit = client.post("/api/auth/resend", json={})
    assert limit.status_code == 429 and int(limit.headers["retry-after"]) > 0
    get_redis_client().delete("otp:cooldown:verify:" + otp.digest(body["email"]))
    assert client.post("/api/auth/resend", json={}).status_code == 200
    assert len(inbox) == 2
    if inbox[0] != inbox[1]:
        assert (
            client.post("/api/auth/verify", json={"token": inbox[0]}).status_code == 400
        )
    assert client.post("/api/auth/verify", json={"token": inbox[-1]}).status_code == 200
    assert client.post("/api/auth/verify", json={"token": inbox[-1]}).status_code == 400
    captured = capsys.readouterr()
    logs = captured.out + captured.err + caplog.text
    assert all(" " + code not in logs for code in inbox)


def test_expiry_cleanup_and_generic_responses(flow):
    client, body, inbox = flow
    client.post("/api/auth/signup", json=body)
    with SessionLocal.begin() as db:
        query(
            db, "UPDATE email_codes SET expires=now() WHERE address=:e", e=body["email"]
        )
        query(
            db,
            "UPDATE accounts SET created_at=now()-interval '10 days' WHERE email=:e",
            e=body["email"],
        )
    result = client.post("/api/auth/verify", json={"token": inbox[-1]})
    assert "expired" in result.json()["detail"]
    with SessionLocal() as db:
        otp.cleanup(db)
        assert not query(
            db, "SELECT id FROM accounts WHERE email=:e", e=body["email"]
        ).scalar()
        assert not query(
            db, "SELECT 1 FROM email_codes WHERE address=:e", e=body["email"]
        ).scalar()


def test_recovery_does_not_disclose_registration(flow):
    register(flow)
    client, body, inbox = flow
    real = client.post("/api/auth/forgot", json={"email": body["email"]})
    fake = browser().post(
        "/api/auth/forgot", json={"email": uuid4().hex + "@example.com"}
    )
    assert real.status_code == fake.status_code == 200 and real.json() == fake.json()
    assert len(inbox) == 2


def test_concurrent_code_consumption(flow):
    client, body, inbox = flow
    client.post("/api/auth/signup", json=body)

    def attempt(_):
        other = browser()
        other.cookies.update(client.cookies)
        return other.post("/api/auth/verify", json={"token": inbox[-1]}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == [200, 400]


def test_console_impossible_in_production(monkeypatch, capsys):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "mail_backend", "console")
    with pytest.raises(RuntimeError):
        settings.check()
    DevelopmentMail().send("x@example.com", "subject", secret())
    assert not capsys.readouterr().out


def test_captcha_and_portfolio(flow, monkeypatch):
    client, body, _ = flow
    monkeypatch.setattr(settings, "deployment_mode", "portfolio")
    assert client.post("/api/auth/signup", json=body).status_code == 403
    monkeypatch.setattr(settings, "signup_enabled", True)
    monkeypatch.setattr(settings, "turnstile_enabled", True)
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **k: (_ for _ in ()).throw(httpx.ReadTimeout("timeout")),
    )
    assert client.post("/api/auth/signup", json=body).status_code == 400
    monkeypatch.setattr(settings, "turnstile_enabled", False)
    monkeypatch.setattr(settings, "blocked_email_domains", "example.com")
    assert client.post("/api/auth/signup", json=body).status_code == 400


def start(client, provider="github", link=False):
    result = (
        client.post("/api/auth/providers/" + provider)
        if link
        else client.get("/api/auth/" + provider)
    )
    url = result.json()["url"] if link else result.headers["location"]
    params = parse_qs(urlsplit(url).query)
    assert params["code_challenge_method"] == ["S256"]
    return params


def finish(client, params, provider="github", **options):
    return client.get(
        "/api/auth/" + provider + "/callback",
        params={"code": "fixture", "state": params["state"][0], **options},
    )


def test_state_denial_and_replay(flow):
    client, _, _ = flow
    params = start(client)
    assert finish(browser(), params).status_code == 403
    assert finish(client, params, state="").status_code == 403
    assert finish(client, params, state="other").status_code == 403
    assert "denied" in finish(client, params, error="access_denied").headers["location"]
    assert finish(client, params).status_code == 403


def test_github_verified_primary_and_pkce(flow, monkeypatch):
    client, body, _ = flow
    primary = False

    def send(self, req, **kwargs):
        if req.method == "POST":
            verifier = parse_qs(req.content.decode())["code_verifier"][0]
            assert (
                base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                .decode()
                .rstrip("=")
                == params["code_challenge"][0]
            )
            payload = {"access_token": secret()}
        elif req.url.path == "/user":
            payload = {"id": uid}
        else:
            payload = [{"email": body["email"], "verified": primary, "primary": True}]
        return httpx.Response(200, request=req, json=payload)

    uid = uuid4().int
    # Patch only provider clients. TestClient uses its own ASGI transport.
    real = httpx.Client.send
    monkeypatch.setattr(
        httpx.Client,
        "send",
        lambda self, req, **kwargs: (
            real(self, req, **kwargs)
            if isinstance(self, TestClient)
            else send(self, req, **kwargs)
        ),
    )
    params = start(client)
    assert "unverified" in finish(client, params).headers["location"]
    primary = True
    params = start(client)
    assert finish(client, params).headers["location"].endswith("/onboarding")
    assert client.delete("/api/auth/providers/github").status_code == 409
    assert client.get("/api/me").json()["email"] == body["email"]


def test_no_automatic_link_and_explicit_link(flow, monkeypatch):
    register(flow)
    owner, body, _ = flow
    stranger = browser()
    subject = uuid4().hex
    monkeypatch.setattr(oauth, "exchange", lambda *_: (subject, body["email"]))
    assert "oauth=link" in finish(stranger, start(stranger)).headers["location"]
    assert stranger.get("/api/me").status_code == 401
    old = owner.cookies["refresh"]
    assert (
        finish(owner, start(owner, link=True)).headers["location"].endswith("/settings")
    )
    assert owner.cookies["refresh"] != old
    assert owner.get("/api/auth/providers").json()["linked"] == ["github"]
    assert owner.delete("/api/auth/providers/github").status_code == 200
    assert owner.post("/api/auth/logout-all").status_code == 200
    assert owner.get("/api/me").status_code == 401


def test_google_validation_and_takeover(flow, monkeypatch):
    register(flow)
    _, body, _ = flow
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(
        oauth.keys,
        "get_signing_key_from_jwt",
        lambda _: SimpleNamespace(key=key.public_key()),
    )
    claims = {
        "iat": int(time.time()),
        "exp": int(time.time()) + 120,
        "sub": uuid4().hex,
        "aud": "fixture",
        "iss": "https://accounts.google.com",
        "nonce": secret(),
        "email": body["email"],
        "email_verified": True,
    }

    def signed(**changes):
        return jwt.encode({**claims, **changes}, key, algorithm="RS256")

    assert oauth.google_identity(signed(), claims["nonce"])[1] == body["email"]
    for change in ({"iss": "other"}, {"aud": "other"}, {"exp": 1}, {"nonce": "other"}):
        with pytest.raises((ValueError, jwt.PyJWTError)):
            oauth.google_identity(signed(**change), claims["nonce"])
    attacker = browser()
    monkeypatch.setattr(
        oauth,
        "exchange",
        lambda p, c, data: oauth.google_identity(
            signed(email_verified=False, nonce=data["nonce"]), data["nonce"]
        ),
    )
    assert (
        "unverified"
        in finish(attacker, start(attacker, "google"), "google").headers["location"]
    )
    assert attacker.get("/api/me").status_code == 401


def test_address_change_rotates_session(flow):
    register(flow)
    client, body, inbox = flow
    recovery = browser()
    recovery.post("/api/auth/forgot", json={"email": body["email"]})
    pending = {"token": inbox[-1], "password": secret()}
    old = client.cookies["refresh"]
    new = uuid4().hex + "@example.com"
    assert (
        client.post("/api/auth/confirm", json={"purpose": "reauth"}).status_code == 200
    )
    assert (
        client.post(
            "/api/auth/email", json={"token": inbox[-1], "email": new}
        ).status_code
        == 200
    )
    assert (
        client.post("/api/auth/email/verify", json={"token": inbox[-1]}).status_code
        == 200
    )
    assert client.cookies["refresh"] != old
    assert client.get("/api/me").json()["email"] == new
    assert recovery.post("/api/auth/reset", json=pending).status_code == 400


def test_address_conflict_consumes_proof(flow):
    register(flow)
    client, body, inbox = flow
    other = {"email": uuid4().hex + "@example.com", "password": secret()}
    register((browser(), other, inbox))
    client.post("/api/auth/confirm", json={"purpose": "reauth"})
    result = client.post(
        "/api/auth/email", json={"token": inbox[-1], "email": other["email"]}
    )
    assert result.status_code == 200
    assert client.post("/api/auth/resend", json={}).status_code == 429
    proof = {"token": inbox[-1]}
    assert client.post("/api/auth/email/verify", json=proof).status_code == 400
    assert client.post("/api/auth/email/verify", json=proof).status_code == 400
    assert client.get("/api/auth/config").json().get("pending") is None
    assert client.get("/api/me").json()["email"] == body["email"]


@pytest.mark.parametrize("scope", ["address", "source", "global"])
def test_daily_limits(scope):
    unique = uuid4().hex
    otp.limit(scope, unique, 1, 86400)
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        otp.limit(scope, unique, 1, 86400)
    assert exc.value.status_code == 429
    assert 0 < int(exc.value.headers["Retry-After"]) <= 86400


def test_expired_oauth_code_and_outage(flow, monkeypatch):
    client, _, _ = flow
    for error in (ValueError("expired"), httpx.ReadTimeout("timeout")):

        def fail(*args, exc=error):
            raise exc

        monkeypatch.setattr(oauth, "exchange", fail)
        params = start(client, "google")
        assert (
            finish(client, params, "google")
            .headers["location"]
            .endswith("oauth=unavailable")
        )
        assert finish(client, params, "google").status_code == 403
        assert client.get("/api/me").status_code == 401


def test_password_reset_cannot_change_a_different_account(flow):
    register(flow)
    client, body, inbox = flow
    client.post("/api/auth/forgot", json={"email": body["email"]})
    outsider = browser()
    data = {"token": inbox[-1], "password": secret()}
    assert outsider.post("/api/auth/reset", json=data).status_code == 400
    assert client.post("/api/auth/reset", json=data).status_code == 200
    assert client.post("/api/auth/reset", json=data).status_code == 400


def test_mail_delivery_is_multipart_and_tls(flow, monkeypatch):
    from app import hosted

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            assert port == 2525 and timeout < 10

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def starttls(self, context):
            self.secure = context.check_hostname

        def login(self, user, password):
            assert self.secure

        def send_message(self, message):
            sent.append(message)

    sent = []
    monkeypatch.setattr(hosted.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(settings, "mail_backend", "smtp")
    monkeypatch.setattr(settings, "smtp_port", 2525)
    monkeypatch.setattr(settings, "mail_from", "sender@example.com")
    otp.deliver("x@example.com", otp.generate(), "verify")
    assert len(sent) == 1
    assert [part.get_content_type() for part in sent[0].iter_parts()] == [
        "text/plain",
        "text/html",
    ]
    assert sent[0]["Subject"] == "Your Guardrail verification code"


def test_delivery_failure_is_generic(flow, monkeypatch, capsys, caplog):
    client, body, _ = flow

    def failure(*args):
        raise RuntimeError("private delivery diagnostics")

    monkeypatch.setattr(DevelopmentMail, "send", failure)
    result = client.post("/api/auth/signup", json=body)
    assert result.status_code == 200 and result.json()["message"] == otp.SENT
    captured = capsys.readouterr()
    assert (
        "private delivery diagnostics" not in captured.out + captured.err + caplog.text
    )


def test_oauth_collision_with_second_provider(flow, monkeypatch):
    client, body, _ = flow
    monkeypatch.setattr(oauth, "exchange", lambda *_: (uuid4().hex, body["email"]))
    assert finish(client, start(client)).headers["location"].endswith("/onboarding")
    other = browser()
    assert (
        "oauth=link"
        in finish(other, start(other, "google"), "google").headers["location"]
    )
    assert other.get("/api/me").status_code == 401


def test_deleted_identity_removes_credentials_and_codes(flow, monkeypatch):
    register(flow)
    client, body, inbox = flow
    subject = uuid4().hex
    monkeypatch.setattr(oauth, "exchange", lambda *_: (subject, body["email"]))
    finish(client, start(client, link=True))
    client.post("/api/auth/forgot", json={"email": body["email"]})
    client.post("/api/auth/confirm", json={"purpose": "delete"})
    assert (
        client.request(
            "DELETE",
            "/api/organisation",
            json={"confirm": "DELETE", "token": inbox[-1]},
        ).status_code
        == 200
    )
    with SessionLocal() as db:
        assert not query(
            db, "SELECT 1 FROM provider_identities WHERE subject=:s", s=subject
        ).scalar()
        assert not query(
            db, "SELECT 1 FROM email_codes WHERE address=:e", e=body["email"]
        ).scalar()
