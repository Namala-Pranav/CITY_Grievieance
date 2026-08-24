"""Reverse geocoding.

Nominatim allows ~1 req/s and, per `docs/TECH_STACK.md`, *will* fail during a live demo.
These tests cover the three things standing between that and a broken report flow: the
cache, the negative cache, and the throttle — plus the bounds fallback that makes a
failure survivable at all.

Nothing here touches the network.
"""
from __future__ import annotations

import asyncio
import time

import httpx
import pytest

from app.services import geocode
from app.services.geocode import (
    MAX_QUEUE_WAIT,
    MIN_REQUEST_INTERVAL,
    GeoResult,
    city_from_bounds,
    clear_cache,
    reverse_geocode,
)

KPHB = (17.4849, 78.3889)

NOMINATIM_OK = {
    "display_name": "KPHB Colony, Kukatpally, Hyderabad, Telangana, India",
    "address": {"suburb": "Kukatpally", "city": "Hyderabad", "state": "Telangana"},
}


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    """Clean cache, and shrink the throttle interval so tests that are not about timing
    do not spend a real second per lookup. Timing tests set their own values."""
    clear_cache()
    monkeypatch.setattr(geocode, "MIN_REQUEST_INTERVAL", 0.01)
    monkeypatch.setattr(geocode, "MAX_QUEUE_WAIT", 5.0)
    yield
    clear_cache()


def _mock_httpx(monkeypatch, handler):
    """Route every AsyncClient through a mock transport, counting calls."""
    calls = {"n": 0}
    original = httpx.AsyncClient

    def counting(request):
        calls["n"] += 1
        return handler(request)

    transport = httpx.MockTransport(counting)

    def patched(*args, **kwargs):
        kwargs["transport"] = transport
        return original(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", patched)
    return calls


class TestCityFromBounds:
    def test_recognises_the_three_registry_cities(self):
        assert city_from_bounds(*KPHB) == "Hyderabad"
        assert city_from_bounds(12.9716, 77.5946) == "Bengaluru"
        assert city_from_bounds(28.6139, 77.2090) == "Delhi"

    def test_returns_none_outside_coverage(self):
        assert city_from_bounds(19.0760, 72.8777) is None  # Mumbai
        assert city_from_bounds(0.0, 0.0) is None


@pytest.mark.asyncio
class TestReverseGeocode:
    async def test_uses_nominatim_when_it_answers(self, monkeypatch):
        _mock_httpx(monkeypatch, lambda r: httpx.Response(200, json=NOMINATIM_OK))
        result = await reverse_geocode(*KPHB)
        assert result.city == "Hyderabad"
        assert result.ward == "Kukatpally"
        assert result.source == "nominatim"

    async def test_falls_back_to_bounds_on_failure(self, monkeypatch):
        """Without this, city resolves to null and authority routing silently drops."""
        _mock_httpx(monkeypatch, lambda r: httpx.Response(503))
        result = await reverse_geocode(*KPHB)
        assert result.city == "Hyderabad"
        assert result.source == "bounds"
        assert "17.48490" in result.address

    async def test_reports_none_when_outside_coverage_and_nominatim_is_down(self, monkeypatch):
        _mock_httpx(monkeypatch, lambda r: httpx.Response(503))
        result = await reverse_geocode(19.0760, 72.8777)
        assert result.city is None
        assert result.source == "none"

    async def test_malformed_json_is_survivable(self, monkeypatch):
        _mock_httpx(monkeypatch, lambda r: httpx.Response(200, text="not json"))
        assert (await reverse_geocode(*KPHB)).source == "bounds"

    async def test_a_success_is_cached(self, monkeypatch):
        calls = _mock_httpx(monkeypatch, lambda r: httpx.Response(200, json=NOMINATIM_OK))
        first = await reverse_geocode(*KPHB)
        second = await reverse_geocode(*KPHB)
        assert calls["n"] == 1, "second lookup must not hit the network"
        assert first == second

    async def test_nearby_coordinates_share_a_cache_entry(self, monkeypatch):
        """Two people reporting one pothole are metres apart — exactly the spike case."""
        calls = _mock_httpx(monkeypatch, lambda r: httpx.Response(200, json=NOMINATIM_OK))
        await reverse_geocode(*KPHB)
        await reverse_geocode(KPHB[0] + 0.00002, KPHB[1] - 0.00003)  # ~3 m away
        assert calls["n"] == 1

    async def test_distant_coordinates_do_not(self, monkeypatch):
        calls = _mock_httpx(monkeypatch, lambda r: httpx.Response(200, json=NOMINATIM_OK))
        await reverse_geocode(*KPHB)
        await reverse_geocode(KPHB[0] + 0.05, KPHB[1])  # ~5.5 km away
        assert calls["n"] == 2

    async def test_failures_are_negatively_cached(self, monkeypatch):
        """An outage must not cost every report another doomed 6-second wait."""
        calls = _mock_httpx(monkeypatch, lambda r: httpx.Response(503))
        await reverse_geocode(*KPHB)
        await reverse_geocode(*KPHB)
        assert calls["n"] == 1

    async def test_a_failure_expires_faster_than_a_success(self):
        assert geocode.FAILURE_TTL_SECONDS < geocode.CACHE_TTL_SECONDS

    async def test_expired_entries_are_refetched(self, monkeypatch):
        calls = _mock_httpx(monkeypatch, lambda r: httpx.Response(200, json=NOMINATIM_OK))
        await reverse_geocode(*KPHB)
        # Rewrite the entry's expiry rather than sleeping for a day.
        key = next(iter(geocode._cache))
        _, result = geocode._cache[key]
        geocode._cache[key] = (time.monotonic() - 1, result)
        await reverse_geocode(*KPHB)
        assert calls["n"] == 2

    async def test_cache_is_bounded(self, monkeypatch):
        _mock_httpx(monkeypatch, lambda r: httpx.Response(200, json=NOMINATIM_OK))
        monkeypatch.setattr(geocode, "CACHE_MAX_ENTRIES", 5)
        for i in range(12):
            await reverse_geocode(KPHB[0] + i * 0.01, KPHB[1])
        assert len(geocode._cache) <= 5


@pytest.mark.asyncio
class TestThrottle:
    async def test_requests_are_spaced(self, monkeypatch):
        """Honours Nominatim's ~1 req/s policy instead of trusting luck."""
        _mock_httpx(monkeypatch, lambda r: httpx.Response(200, json=NOMINATIM_OK))
        interval = 0.1
        monkeypatch.setattr(geocode, "MIN_REQUEST_INTERVAL", interval)
        monkeypatch.setattr(geocode, "MAX_QUEUE_WAIT", 5.0)

        start = time.monotonic()
        for i in range(4):
            await reverse_geocode(KPHB[0] + i * 0.01, KPHB[1])  # distinct keys, no cache
        elapsed = time.monotonic() - start

        # Four calls means three waits, so the theoretical floor is 3 * interval. Asserted
        # against half of that: Windows' ~15 ms timer granularity makes an exact-boundary
        # assertion flaky, and what is being proved is that spacing happens at all, not
        # that asyncio.sleep is precise.
        assert elapsed >= interval * 1.5, f"expected spacing, took {elapsed:.3f}s"

    async def test_a_deep_queue_skips_nominatim_rather_than_making_people_wait(self, monkeypatch):
        """A citizen waiting eight seconds for a ward name is worse than no ward name."""
        calls = _mock_httpx(monkeypatch, lambda r: httpx.Response(200, json=NOMINATIM_OK))
        monkeypatch.setattr(geocode, "MIN_REQUEST_INTERVAL", 1.0)
        monkeypatch.setattr(geocode, "MAX_QUEUE_WAIT", 0.0)

        results = await asyncio.gather(
            *(reverse_geocode(KPHB[0] + i * 0.01, KPHB[1]) for i in range(6))
        )
        # The first gets the free slot; the rest are shed to the bounds fallback.
        assert calls["n"] == 1
        assert sum(1 for r in results if r.source == "bounds") == 5
        assert all(r.city == "Hyderabad" for r in results), "shedding must not lose the city"

    async def test_shed_results_are_not_cached(self, monkeypatch):
        """Congestion is transient; the next request may well get a slot."""
        _mock_httpx(monkeypatch, lambda r: httpx.Response(200, json=NOMINATIM_OK))
        monkeypatch.setattr(geocode, "MAX_QUEUE_WAIT", -1.0)  # shed everything
        await reverse_geocode(*KPHB)
        assert len(geocode._cache) == 0

    async def test_defaults_respect_the_published_policy(self):
        assert MIN_REQUEST_INTERVAL >= 1.0, "Nominatim allows about one request per second"
        assert MAX_QUEUE_WAIT <= 3.0, "a citizen is waiting on this call"


@pytest.mark.asyncio
async def test_cache_hit_does_not_consume_a_throttle_slot(monkeypatch):
    """Otherwise a busy spot would rate-limit itself out of its own cache."""
    _mock_httpx(monkeypatch, lambda r: httpx.Response(200, json=NOMINATIM_OK))
    monkeypatch.setattr(geocode, "MIN_REQUEST_INTERVAL", 1.0)
    monkeypatch.setattr(geocode, "MAX_QUEUE_WAIT", 0.0)

    first = await reverse_geocode(*KPHB)
    assert first.source == "nominatim"

    start = time.monotonic()
    results = [await reverse_geocode(*KPHB) for _ in range(20)]
    assert time.monotonic() - start < 0.5, "cached lookups must not queue"
    assert all(r == first for r in results)
    assert isinstance(first, GeoResult)
