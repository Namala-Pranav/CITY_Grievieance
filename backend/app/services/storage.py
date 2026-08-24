"""Photo storage. Supabase Storage when configured, local disk otherwise so the
app still runs before anyone has set up credentials.

Talks to Supabase's Storage REST API over httpx rather than through the `supabase`
SDK. Two reasons, one of them forced:

  * The SDK validates the API key against a JWT-shaped regex at client construction —
    `^[A-Za-z0-9-_=]+\\.[A-Za-z0-9-_=]+\\.?...$`. Supabase's current key format,
    `sb_secret_...`, contains no dots, so `create_client` raises
    `SupabaseException("Invalid API key")` before a single request is made. The REST API
    accepts that key perfectly well; only the client-side check rejects it. Talking to
    REST directly works with both the legacy JWT keys and the current ones.
  * The whole integration is one upload and one URL. Pulling in `supabase` — and with it
    gotrue, postgrest, realtime, storage3, supafunc and websockets — to do that is a poor
    trade, and httpx is already here for Nominatim and OpenRouter.
"""
from __future__ import annotations

import mimetypes
import uuid
from pathlib import Path

import httpx

from ..config import get_settings

LOCAL_UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"

UPLOAD_TIMEOUT = 30.0


# Explicit for the three types routers/reports.py accepts. `mimetypes.guess_extension`
# is not dependable here: it returns None for "image/webp" on this platform, so a WebP
# upload was being stored as ".jpg" — harmless to browsers, which read Content-Type, but
# actively misleading to anything that trusts the extension.
_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def _extension(media_type: str) -> str:
    return _EXTENSIONS.get(media_type) or mimetypes.guess_extension(media_type) or ".bin"


def _public_url(base_url: str, bucket: str, filename: str) -> str:
    return f"{base_url.rstrip('/')}/storage/v1/object/public/{bucket}/{filename}"


def store_image(image_bytes: bytes, media_type: str) -> str:
    """Persist an image and return a URL the frontend can render."""
    settings = get_settings()
    filename = f"{uuid.uuid4().hex}{_extension(media_type)}"

    if settings.storage_enabled:
        base = settings.supabase_url.rstrip("/")
        key = settings.supabase_service_key
        response = httpx.post(
            f"{base}/storage/v1/object/{settings.supabase_bucket}/{filename}",
            content=image_bytes,
            headers={
                "apikey": key,
                "Authorization": f"Bearer {key}",
                "Content-Type": media_type,
                # Never silently replace an existing object. Filenames are random UUIDs,
                # so a collision means something is wrong and should surface, not be
                # papered over by overwriting somebody else's photo.
                "x-upsert": "false",
            },
            timeout=UPLOAD_TIMEOUT,
        )
        if response.status_code not in (200, 201):
            raise RuntimeError(
                f"Supabase Storage upload failed ({response.status_code}): "
                f"{response.text[:200]}"
            )
        return _public_url(base, settings.supabase_bucket, filename)

    LOCAL_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    (LOCAL_UPLOAD_DIR / filename).write_bytes(image_bytes)
    return f"/uploads/{filename}"
