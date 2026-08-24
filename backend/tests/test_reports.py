"""POST /api/reports/analyze — the first half of the two-call report flow.

This endpoint is where a citizen's photo meets four things that can each fail
independently: the provider factory, the vision model, image storage, and the database.
The tests here are about failure *shape*. A misconfigured server and an upstream outage
are different problems with different fixes, and a bare 500 tells the operator neither.
"""
from __future__ import annotations

import struct
import zlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.base import CivicAnalysis
from app.ai.factory import get_provider
from app.config import get_settings
from app.db import get_db
from app.main import app
from app.models import Base
from app.services import geocode


def _png(width: int = 4, height: int = 4) -> bytes:
    """A real, minimal PNG — the endpoint validates content type, not just the filename."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    raw = b"".join(b"\x00" + b"\x80\x80\x80" * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


@pytest.fixture
def client(monkeypatch, tmp_path):
    """A client on an in-memory database, with the network and disk stubbed out."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def _db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _db

    get_settings.cache_clear()
    get_provider.cache_clear()
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.setattr(geocode, "reverse_geocode", _fake_geocode)
    monkeypatch.setattr("app.routers.reports.store_image", lambda *a, **k: "/uploads/x.png")
    monkeypatch.setattr("app.services.geocode.reverse_geocode", _fake_geocode)

    yield TestClient(app, raise_server_exceptions=False)

    app.dependency_overrides.clear()
    get_settings.cache_clear()
    get_provider.cache_clear()


async def _fake_geocode(latitude, longitude):
    return geocode.GeoResult(address="KPHB, Hyderabad", city="Hyderabad", ward="Kukatpally")


def _post(client, **overrides):
    files = {"image": ("p.png", overrides.pop("image", _png()), overrides.pop("ctype", "image/png"))}
    data = {"latitude": "17.4849", "longitude": "78.3889", **overrides}
    return client.post("/api/reports/analyze", files=files, data=data)


class TestValidation:
    def test_rejects_an_unsupported_image_type(self, client):
        assert _post(client, ctype="image/gif").status_code == 415

    def test_rejects_an_empty_upload(self, client):
        assert _post(client, image=b"", ctype="image/png").status_code == 400

    def test_rejects_an_oversized_upload(self, client):
        assert _post(client, image=b"\x00" * (10 * 1024 * 1024 + 1)).status_code == 413


class TestFailureShape:
    def test_a_misconfigured_provider_is_503_not_500(self, client, monkeypatch):
        """Regression. AI_PROVIDER=openrouter with no key raised out of get_provider(),
        which sat outside the try/except, so the citizen got a bare 500 and the operator
        got nothing to act on. A missing key is a server misconfiguration: 503, with the
        real reason in the body."""
        monkeypatch.setenv("AI_PROVIDER", "openrouter")
        monkeypatch.setenv("OPENROUTER_API_KEY", "")
        get_settings.cache_clear()
        get_provider.cache_clear()

        response = _post(client)
        assert response.status_code == 503
        assert "OPENROUTER_API_KEY" in response.json()["detail"]

    def test_an_unknown_provider_is_also_503(self, client, monkeypatch):
        monkeypatch.setenv("AI_PROVIDER", "not-a-provider")
        get_settings.cache_clear()
        get_provider.cache_clear()

        response = _post(client)
        assert response.status_code == 503
        assert "not configured" in response.json()["detail"]

    def test_a_provider_outage_is_502(self, client, monkeypatch):
        """Distinct from 503: the server is fine, the model is not."""
        class Broken:
            name = "broken"

            async def analyze(self, *a, **k):
                raise RuntimeError("upstream exploded")

        monkeypatch.setenv("AI_PROVIDER", "mock")
        get_settings.cache_clear()
        get_provider.cache_clear()
        monkeypatch.setattr("app.routers.reports.get_provider", lambda: Broken())

        response = _post(client)
        assert response.status_code == 502
        assert "Could not analyse" in response.json()["detail"]

    def test_a_storage_failure_is_502(self, client, monkeypatch):
        monkeypatch.setenv("AI_PROVIDER", "mock")
        get_settings.cache_clear()
        get_provider.cache_clear()

        def boom(*a, **k):
            raise OSError("bucket unreachable")

        monkeypatch.setattr("app.routers.reports.store_image", boom)

        response = _post(client)
        assert response.status_code == 502
        assert "store the photo" in response.json()["detail"]


class TestHappyPath:
    def test_returns_the_whole_interpretation_chain(self, client, monkeypatch):
        monkeypatch.setenv("AI_PROVIDER", "mock")
        get_settings.cache_clear()
        get_provider.cache_clear()

        body = _post(client).json()
        assert set(body) >= {
            "image_url",
            "analysis",
            "location",
            "authority",
            "authority_note",
            "duplicates",
        }
        assert body["location"]["city"] == "Hyderabad"
        assert body["analysis"]["provider"] == "mock"

    def test_persists_nothing_but_the_image(self, client, monkeypatch):
        """The two-call split is what makes duplicate consolidation possible; analyze must
        not create an issue behind the citizen's back."""
        monkeypatch.setenv("AI_PROVIDER", "mock")
        get_settings.cache_clear()
        get_provider.cache_clear()

        _post(client)
        assert client.get("/api/issues").json() == []

    def test_the_returned_analysis_validates_against_the_contract(self, client, monkeypatch):
        monkeypatch.setenv("AI_PROVIDER", "mock")
        get_settings.cache_clear()
        get_provider.cache_clear()

        analysis = _post(client).json()["analysis"]
        assert CivicAnalysis(**analysis)
