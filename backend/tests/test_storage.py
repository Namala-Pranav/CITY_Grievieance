"""Photo storage.

Covers the branch that decides between Supabase and local disk, and the shape of the
Supabase REST call. Nothing here touches the network or a real bucket.

Context for why this talks to REST rather than the `supabase` SDK: the SDK validates the
API key against a JWT-shaped regex inside `create_client`, and Supabase's current key
format (`sb_secret_…`) has no dots, so it raised `Invalid API key` before making a single
request. The key was fine — only the client-side check rejected it.
"""
from __future__ import annotations

import httpx
import pytest

from app.config import get_settings
from app.services import storage
from app.services.storage import _extension, _public_url, store_image

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture(autouse=True)
def _fresh_settings(monkeypatch, tmp_path):
    get_settings.cache_clear()
    monkeypatch.setattr(storage, "LOCAL_UPLOAD_DIR", tmp_path / "uploads")
    yield
    get_settings.cache_clear()


def _supabase_env(monkeypatch, key="sb_secret_" + "x" * 31):
    monkeypatch.setenv("SUPABASE_URL", "https://abcdefghijkl.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", key)
    monkeypatch.setenv("SUPABASE_BUCKET", "civic-photos")
    get_settings.cache_clear()


class TestLocalFallback:
    def test_writes_to_disk_when_supabase_is_unconfigured(self, monkeypatch, tmp_path):
        monkeypatch.setenv("SUPABASE_URL", "")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "")
        get_settings.cache_clear()

        url = store_image(PNG, "image/png")
        assert url.startswith("/uploads/")
        written = (tmp_path / "uploads") / url.rsplit("/", 1)[1]
        assert written.read_bytes() == PNG

    def test_a_url_without_a_key_still_falls_back(self, monkeypatch):
        """storage_enabled is bool(url and key) — half-configured must not half-work."""
        monkeypatch.setenv("SUPABASE_URL", "https://abcdefghijkl.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "")
        get_settings.cache_clear()
        assert store_image(PNG, "image/png").startswith("/uploads/")

    def test_filenames_are_unique(self, monkeypatch):
        monkeypatch.setenv("SUPABASE_URL", "")
        get_settings.cache_clear()
        assert store_image(PNG, "image/png") != store_image(PNG, "image/png")


class TestSupabaseUpload:
    def test_posts_to_the_object_endpoint_with_both_auth_headers(self, monkeypatch):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["headers"] = dict(request.headers)
            seen["body"] = request.content
            return httpx.Response(200, json={"Key": "civic-photos/x.png"})

        _supabase_env(monkeypatch)
        monkeypatch.setattr(httpx, "post", _routed(handler))

        url = store_image(PNG, "image/png")

        assert "/storage/v1/object/civic-photos/" in seen["url"]
        assert seen["headers"]["apikey"].startswith("sb_secret_")
        assert seen["headers"]["authorization"].startswith("Bearer sb_secret_")
        assert seen["headers"]["content-type"] == "image/png"
        assert seen["body"] == PNG
        assert url.startswith("https://abcdefghijkl.supabase.co/storage/v1/object/public/civic-photos/")

    def test_never_overwrites_an_existing_object(self, monkeypatch):
        """Filenames are random UUIDs, so a collision means something is wrong. Silently
        replacing would destroy another citizen's photo."""
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen.update(dict(request.headers))
            return httpx.Response(200, json={})

        _supabase_env(monkeypatch)
        monkeypatch.setattr(httpx, "post", _routed(handler))
        store_image(PNG, "image/png")
        assert seen["x-upsert"] == "false"

    def test_a_legacy_jwt_key_works_too(self, monkeypatch):
        """The SDK only accepted this format; REST accepts both, so neither is excluded."""
        _supabase_env(monkeypatch, key="eyJhbGciOi.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.sig")
        monkeypatch.setattr(httpx, "post", _routed(lambda r: httpx.Response(200, json={})))
        assert store_image(PNG, "image/png").startswith("https://")

    @pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 500])
    def test_a_failed_upload_raises_with_the_status(self, monkeypatch, status):
        """reports.py turns this into a 502 rather than an uncaught 500."""
        _supabase_env(monkeypatch)
        monkeypatch.setattr(
            httpx, "post", _routed(lambda r: httpx.Response(status, text="nope"))
        )
        with pytest.raises(RuntimeError, match=str(status)):
            store_image(PNG, "image/png")

    def test_a_missing_bucket_surfaces_the_real_message(self, monkeypatch):
        """The failure that actually happened: bucket not created."""
        _supabase_env(monkeypatch)
        body = '{"statusCode":"404","error":"Bucket not found","message":"Bucket not found"}'
        monkeypatch.setattr(httpx, "post", _routed(lambda r: httpx.Response(400, text=body)))
        with pytest.raises(RuntimeError, match="Bucket not found"):
            store_image(PNG, "image/png")

    def test_201_is_also_success(self, monkeypatch):
        _supabase_env(monkeypatch)
        monkeypatch.setattr(httpx, "post", _routed(lambda r: httpx.Response(201, json={})))
        assert store_image(PNG, "image/png").startswith("https://")


class TestHelpers:
    @pytest.mark.parametrize(
        "media_type,expected",
        [("image/png", ".png"), ("image/jpeg", ".jpg"), ("image/webp", ".webp")],
    )
    def test_extension_matches_the_allowed_media_types(self, media_type, expected):
        assert _extension(media_type) == expected

    def test_webp_is_not_silently_stored_as_jpg(self):
        """Regression: mimetypes.guess_extension returns None for image/webp on some
        platforms, and the old fallback turned every WebP into a .jpg."""
        assert _extension("image/webp") == ".webp"

    def test_unknown_media_type_gets_a_neutral_extension(self):
        ext = _extension("application/x-nonsense")
        assert ext.startswith(".")
        assert ext not in (".jpg", ".png", ".webp"), "must not claim to be an image"

    def test_public_url_survives_a_trailing_slash_on_the_base(self):
        a = _public_url("https://x.supabase.co", "b", "f.png")
        b = _public_url("https://x.supabase.co/", "b", "f.png")
        assert a == b
        assert "//storage" not in a.replace("https://", "")


def _routed(handler):
    """Wrap a MockTransport handler so it can stand in for `httpx.post`."""
    transport = httpx.MockTransport(handler)

    def post(url, **kwargs):
        kwargs.pop("timeout", None)
        with httpx.Client(transport=transport) as client:
            return client.post(url, **kwargs)

    return post
