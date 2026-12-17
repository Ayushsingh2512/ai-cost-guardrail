"""Loopback-only browser fixture. Excluded from the API image."""

import os
from html import escape
from urllib.parse import urlencode
from uuid import uuid4

from fastapi import Request
from fastapi.responses import HTMLResponse

if (
    os.environ.get("ENVIRONMENT") != "development"
    or os.environ.get("STUB_PROVIDER") != "true"
):
    raise RuntimeError(
        "Use an isolated development stack with stub billing and provider credentials."
    )
from app import oauth
from app.main import app


# Never talk to an external provider. Local consent returns a fixture
# authorization code to the real state, identity and session handlers.
def mock_exchange(provider, code, data):
    if code == "reject":
        raise oauth.Unverified
    if code != "accept":
        raise ValueError("Unknown fixture")
    uid = uuid4().hex
    return uid, uid + "@example.com"


oauth.exchange = mock_exchange

# Keep authorization and consent local too. No request leaves the CI browser.
for name, (_, token_url, scope) in oauth.PROVIDERS.items():
    oauth.PROVIDERS[name] = ("/api/mock-consent/" + name, token_url, scope)


@app.get("/api/mock-consent/{name}", response_class=HTMLResponse)
def consent(name: str, request: Request):
    if name not in oauth.PROVIDERS:
        return "Unknown provider"
    state = request.query_params["state"]
    if request.query_params["code_challenge_method"] != "S256":
        return "Missing PKCE"
    links = []
    for choice in ["denied", "reject", "accept"]:
        params = {"state": state}
        params["error" if choice == "denied" else "code"] = choice
        target = "/api/auth/" + name + "/callback?" + urlencode(params)
        links.append(f'<a href="{escape(target)}">{choice}</a>')
    return " ".join(links)
