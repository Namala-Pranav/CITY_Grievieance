"""Request rate limiting.

There is no authentication, so every write endpoint is open to anyone who can reach the
host. `affected_count` drives `priority_score`, which drives City Pulse — the numbers the
product asks judges and citizens to trust — and `/api/reports/analyze` spends real money
on a vision model per call. A limiter is not defence in depth here; it is the only thing
standing in front of both.

Deliberately in-process: a fixed-window counter in a dict, no Redis, no extra service.
That is honest about what it buys — it stops casual abuse and runaway clients, and it
resets per process, so it does NOT hold across a multi-worker or multi-instance deploy.
Real protection arrives with authentication (see docs/TECH_STACK.md, "Decisions still
open"); until then this is the floor, not the ceiling.
"""
from __future__ import annotations

import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

# Per-client budgets, chosen to be invisible to a real citizen filing a report and
# obvious to a script. A person files a handful of reports a day, not sixty an hour.
LIMITS: dict[str, tuple[int, int]] = {
    # path prefix        (max requests, window seconds)
    "/api/reports/analyze": (20, 3600),   # each call costs a vision-model request
    "/api/issues": (60, 3600),            # covers create and support
    "/api/feedback": (30, 3600),
}
DEFAULT_LIMIT = (300, 3600)

# Stop the bookkeeping dict from growing without bound on a long-running process.
MAX_TRACKED_CLIENTS = 10_000


def _client_key(request: Request) -> str:
    """Best-effort client identity.

    X-Forwarded-For is trusted only because this is expected to sit behind exactly one
    proxy (Railway/Render/Fly all set it). A client can forge the header, which is
    another reason this is a floor rather than a security boundary.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _budget_for(path: str) -> tuple[int, int]:
    for prefix, limit in LIMITS.items():
        if path.startswith(prefix):
            return limit
    return DEFAULT_LIMIT


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, enabled: bool = True) -> None:
        super().__init__(app)
        self.enabled = enabled
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        # Reads are cheap and public; only meter the writes.
        if not self.enabled or request.method in ("GET", "HEAD", "OPTIONS"):
            return await call_next(request)

        path = request.url.path
        max_requests, window = _budget_for(path)
        bucket = (_client_key(request), path.rsplit("/", 1)[0] if path.count("/") > 3 else path)

        now = time.monotonic()
        hits = self._hits[bucket]
        while hits and now - hits[0] > window:
            hits.popleft()

        if len(hits) >= max_requests:
            retry_after = int(window - (now - hits[0])) + 1
            return JSONResponse(
                status_code=429,
                content={
                    "detail": (
                        "Too many requests from this address. "
                        f"Try again in about {max(1, retry_after // 60)} minute(s)."
                    )
                },
                headers={"Retry-After": str(retry_after)},
            )

        hits.append(now)

        if len(self._hits) > MAX_TRACKED_CLIENTS:
            self._evict_idle(now)

        return await call_next(request)

    def _evict_idle(self, now: float) -> None:
        """Drop buckets whose window has fully elapsed."""
        stale = [
            key
            for key, hits in self._hits.items()
            if not hits or now - hits[-1] > max(w for _, w in [*LIMITS.values(), DEFAULT_LIMIT])
        ]
        for key in stale:
            del self._hits[key]
