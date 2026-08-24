"""AskMyCity API entrypoint."""
from __future__ import annotations

import asyncio
import sys

# Ensure subprocesses (used by Playwright) work under asyncio on Windows
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .middleware import RateLimitMiddleware
from .routers import authorities, feedback, ghmc, issues, pulse, reports
from .services.storage import LOCAL_UPLOAD_DIR

settings = get_settings()

app = FastAPI(
    title="AskMyCity API",
    description=(
        "AI civic intelligence and coordination layer. AskMyCity is an independent "
        "civic-technology platform and is not affiliated with any government body."
    ),
    version="0.1.0",
)

# Outermost: reject over-limit writes before they reach a handler or the DB.
app.add_middleware(RateLimitMiddleware, enabled=settings.rate_limit_enabled)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(reports.router)
app.include_router(issues.router)
app.include_router(ghmc.router)
app.include_router(pulse.router)
app.include_router(authorities.router)
app.include_router(feedback.router)

# Serves photos only in the no-Supabase local fallback path.
if not settings.storage_enabled:
    LOCAL_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=LOCAL_UPLOAD_DIR), name="uploads")


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "ai_provider": settings.ai_provider,
        "storage": "supabase" if settings.storage_enabled else "local",
        # "live" means pressing Submit files a real complaint with GHMC.
        "ghmc_mode": "mock" if settings.ghmc_mock_mode else "live",
    }
