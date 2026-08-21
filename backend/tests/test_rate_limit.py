"""Rate limiting.

With no authentication in front of it, this middleware is the only thing between an
open write endpoint and a script that can inflate `affected_count` (and therefore
`priority_score`, and therefore City Pulse) or burn the vision-model budget.
"""
from __future__ import annotations

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app.middleware import DEFAULT_LIMIT, LIMITS, RateLimitMiddleware


def _app(enabled: bool = True) -> TestClient:
    async def ok(request: Request):
        return JSONResponse({"ok": True})

    app = Starlette(
        routes=[
            Route("/api/feedback", ok, methods=["GET", "POST"]),
            Route("/api/reports/analyze", ok, methods=["POST"]),
            Route("/other", ok, methods=["POST"]),
        ]
    )
    app.add_middleware(RateLimitMiddleware, enabled=enabled)
    return TestClient(app)


def test_reads_are_never_limited():
    client = _app()
    assert all(client.get("/api/feedback").status_code == 200 for _ in range(200))


def test_writes_are_limited_and_then_recover_headers():
    client = _app()
    allowed, _window = LIMITS["/api/feedback"]

    for i in range(allowed):
        assert client.post("/api/feedback").status_code == 200, f"blocked early at {i}"

    blocked = client.post("/api/feedback")
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    assert int(blocked.headers["Retry-After"]) > 0
    assert "Too many requests" in blocked.json()["detail"]


def test_the_expensive_endpoint_has_the_tightest_budget():
    """A vision call costs real money, so it must not inherit the generous default."""
    analyze, _ = LIMITS["/api/reports/analyze"]
    assert analyze < DEFAULT_LIMIT[0]
    assert analyze <= LIMITS["/api/issues"][0]


def test_budgets_are_tracked_per_client():
    client = _app()
    allowed, _ = LIMITS["/api/feedback"]
    for _ in range(allowed):
        client.post("/api/feedback", headers={"x-forwarded-for": "1.1.1.1"})

    assert client.post("/api/feedback", headers={"x-forwarded-for": "1.1.1.1"}).status_code == 429
    # A different citizen behind the same proxy must not be punished for it.
    assert client.post("/api/feedback", headers={"x-forwarded-for": "2.2.2.2"}).status_code == 200


def test_forwarded_for_uses_the_original_client():
    client = _app()
    allowed, _ = LIMITS["/api/feedback"]
    chain = "9.9.9.9, 10.0.0.1, 10.0.0.2"
    for _ in range(allowed):
        client.post("/api/feedback", headers={"x-forwarded-for": chain})
    assert client.post("/api/feedback", headers={"x-forwarded-for": chain}).status_code == 429
    assert client.post("/api/feedback", headers={"x-forwarded-for": "9.9.9.8"}).status_code == 200


def test_unlisted_paths_fall_back_to_the_default_budget():
    client = _app()
    for _ in range(DEFAULT_LIMIT[0]):
        assert client.post("/other").status_code == 200
    assert client.post("/other").status_code == 429


def test_can_be_disabled():
    client = _app(enabled=False)
    allowed, _ = LIMITS["/api/feedback"]
    assert all(client.post("/api/feedback").status_code == 200 for _ in range(allowed + 25))


@pytest.mark.parametrize("path", list(LIMITS))
def test_every_budget_is_positive(path):
    max_requests, window = LIMITS[path]
    assert max_requests > 0 and window > 0
