"""Optional Supabase authentication.

Supabase signs access tokens HS256 with the project's JWT secret, so the whole
verification path is testable here with locally minted tokens — no Supabase project and
no network. That matters: this is the code that decides whose vote counts.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.auth import EXPECTED_AUDIENCE, AuthedUser, optional_user
from app.config import get_settings

SECRET = "test-jwt-secret-not-a-real-one"


@pytest.fixture(autouse=True)
def _configured(monkeypatch):
    """Point the settings cache at a known secret for the duration of each test."""
    get_settings.cache_clear()
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SECRET)
    yield
    get_settings.cache_clear()


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()

    @app.get("/whoami")
    def whoami(user: AuthedUser | None = Depends(optional_user)):
        return {"anonymous": user is None, "id": user.id if user else None}

    return TestClient(app, raise_server_exceptions=False)


def _token(secret: str = SECRET, *, ttl_seconds: int = 3600, audience=EXPECTED_AUDIENCE, **claims):
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(uuid.uuid4()),
        "aud": audience,
        "iat": now,
        "exp": now + timedelta(seconds=ttl_seconds),
        "phone": "+919999999999",
        **claims,
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_no_header_is_anonymous_not_an_error(client):
    body = client.get("/whoami").json()
    assert body["anonymous"] is True


def test_valid_token_is_accepted(client):
    user_id = str(uuid.uuid4())
    response = client.get("/whoami", headers=_bearer(_token(sub=user_id)))
    assert response.status_code == 200
    assert response.json() == {"anonymous": False, "id": user_id}


def test_token_signed_with_the_wrong_secret_is_rejected(client):
    """The whole point: an attacker minting their own token must not become a voter."""
    response = client.get("/whoami", headers=_bearer(_token(secret="attacker-secret")))
    assert response.status_code == 401


def test_expired_token_is_rejected(client):
    response = client.get("/whoami", headers=_bearer(_token(ttl_seconds=-60)))
    assert response.status_code == 401


def test_wrong_audience_is_rejected(client):
    """A Supabase anon/service key is not an end-user session."""
    response = client.get("/whoami", headers=_bearer(_token(audience="anon")))
    assert response.status_code == 401


def test_unsigned_token_is_rejected(client):
    """`alg: none` is the classic JWT bypass; PyJWT must refuse it."""
    forged = jwt.encode({"sub": str(uuid.uuid4()), "aud": EXPECTED_AUDIENCE}, key="", algorithm="none")
    assert client.get("/whoami", headers=_bearer(forged)).status_code == 401


def test_token_without_expiry_is_rejected(client):
    now = datetime.now(timezone.utc)
    no_exp = jwt.encode(
        {"sub": str(uuid.uuid4()), "aud": EXPECTED_AUDIENCE, "iat": now}, SECRET, algorithm="HS256"
    )
    assert client.get("/whoami", headers=_bearer(no_exp)).status_code == 401


@pytest.mark.parametrize("header", ["", "Bearer", "Bearer ", "Token abc", "abc"])
def test_malformed_authorization_headers_are_rejected(client, header):
    assert client.get("/whoami", headers={"Authorization": header}).status_code == 401


def test_token_arriving_at_an_unconfigured_server_fails_loudly(client, monkeypatch):
    """Accepting an unverifiable identity would write a forged voter into the record."""
    get_settings.cache_clear()
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "")
    assert client.get("/whoami", headers=_bearer(_token())).status_code == 503
    # ...but an anonymous request on the same server is still perfectly fine.
    assert client.get("/whoami").json()["anonymous"] is True


def test_contact_prefers_phone_then_email():
    assert AuthedUser(id="1", phone="+9199", email="a@b.c").contact == "+9199"
    assert AuthedUser(id="1", phone=None, email="a@b.c").contact == "a@b.c"
    assert AuthedUser(id="1", phone=None, email=None).contact is None
