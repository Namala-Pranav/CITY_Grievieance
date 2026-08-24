"""Step 1 of the report flow: photo + GPS in, full civic interpretation out."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from ..ai import get_provider
from ..db import get_db
from ..schemas import AnalysisOut, AnalyzeResponse, DuplicateOut, LocationOut
from ..services.authority import coverage_note, resolve_authority
from ..services.duplicates import find_duplicates
from ..services.geocode import reverse_geocode
from ..services.storage import store_image

router = APIRouter(prefix="/api/reports", tags=["reports"])

MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_MEDIA = {"image/jpeg", "image/png", "image/webp"}


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_report(
    image: UploadFile = File(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    note: str | None = Form(None),
    db: Session = Depends(get_db),
) -> AnalyzeResponse:
    media_type = image.content_type or "image/jpeg"
    if media_type not in ALLOWED_MEDIA:
        raise HTTPException(415, f"Unsupported image type {media_type!r}. Use JPEG, PNG or WebP.")

    image_bytes = await image.read()
    if not image_bytes:
        raise HTTPException(400, "Uploaded image is empty.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image is larger than 10 MB.")

    # Location first — the model gets the place name as context.
    geo = await reverse_geocode(latitude, longitude)

    # Constructing the provider can fail on its own -- a missing OPENROUTER_API_KEY or
    # ANTHROPIC_API_KEY, or an unknown AI_PROVIDER. That is a server misconfiguration, not
    # a bad request and not an upstream outage, so it gets its own 503 with the real
    # reason. Left uncaught it surfaced as a bare 500 with nothing to act on.
    try:
        provider = get_provider()
    except (ValueError, ImportError) as exc:
        raise HTTPException(503, f"AI provider is not configured: {exc}") from exc

    try:
        analysis = await provider.analyze(
            image_bytes,
            media_type,
            note=note,
            place_label=geo.address,
        )
    except Exception as exc:  # provider outage must not look like a client error
        raise HTTPException(502, f"Could not analyse the photo: {exc}") from exc

    # store_image, resolve_authority and find_duplicates are all synchronous (disk or
    # network write, then sync SQLAlchemy). Calling them directly from an async endpoint
    # blocks the event loop for every other request, so they go to the threadpool.
    try:
        image_url = await run_in_threadpool(store_image, image_bytes, media_type)
    except Exception as exc:  # a storage outage is not the citizen's fault either
        raise HTTPException(502, f"Could not store the photo: {exc}") from exc

    authority = await run_in_threadpool(resolve_authority, db, geo.city, analysis.category)
    duplicates = await run_in_threadpool(
        find_duplicates,
        db,
        latitude=latitude,
        longitude=longitude,
        category=analysis.category,
        description=analysis.description,
    )

    return AnalyzeResponse(
        image_url=image_url,
        analysis=AnalysisOut(**analysis.model_dump()),
        location=LocationOut(
            latitude=latitude,
            longitude=longitude,
            address=geo.address,
            city=geo.city,
            ward=geo.ward,
        ),
        authority=authority,
        authority_note=coverage_note(authority, geo.city),
        duplicates=[
            DuplicateOut(
                issue_id=c.issue.id,
                title=c.issue.title,
                description=c.issue.description,
                distance_m=round(c.distance_m, 1),
                match_score=round(c.score, 3),
                reason=c.reason,
                affected_count=c.issue.affected_count,
                priority_score=c.issue.priority_score,
                created_at=c.issue.created_at,
            )
            for c in duplicates
        ],
    )
