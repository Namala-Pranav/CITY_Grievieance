"""Photo storage. Supabase Storage when configured, local disk otherwise so the
app still runs before anyone has set up credentials."""
from __future__ import annotations

import mimetypes
import uuid
from pathlib import Path

from ..config import get_settings

LOCAL_UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"


def _extension(media_type: str) -> str:
    return mimetypes.guess_extension(media_type) or ".jpg"


def store_image(image_bytes: bytes, media_type: str) -> str:
    """Persist an image and return a URL the frontend can render."""
    settings = get_settings()
    filename = f"{uuid.uuid4().hex}{_extension(media_type)}"

    if settings.storage_enabled:
        from supabase import create_client

        client = create_client(settings.supabase_url, settings.supabase_service_key)
        client.storage.from_(settings.supabase_bucket).upload(
            filename,
            image_bytes,
            {"content-type": media_type, "upsert": "false"},
        )
        return client.storage.from_(settings.supabase_bucket).get_public_url(filename)

    LOCAL_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    (LOCAL_UPLOAD_DIR / filename).write_bytes(image_bytes)
    return f"/uploads/{filename}"
