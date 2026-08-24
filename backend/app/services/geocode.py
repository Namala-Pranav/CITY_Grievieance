"""Reverse geocoding: GPS -> address, city, ward.

Primary source is OpenStreetMap Nominatim. Its usage policy allows roughly one request
per second and asks for a real contact string in the User-Agent. Failure here must never
block a report -- the citizen already gave us coordinates, which is the part that matters
-- so a bundled bounding-box table for the covered cities backs it up.

Three protections sit in front of the network call, in this order:

  * **Cache.** Coordinates are rounded to ~11 m before lookup. Two citizens reporting the
    same pothole resolve to the same key, which is exactly the case the Duplicate Issue
    Engine exists for, so the hit rate is highest precisely when traffic spikes.
  * **Negative cache.** A failure is remembered briefly, so an outage does not turn every
    incoming report into another doomed 6-second wait.
  * **Throttle.** Requests are spaced to honour the ~1 req/s policy. Slots are reserved
    under a lock and slept for outside it, so the wait is bounded rather than growing with
    queue depth -- and if the next free slot is further out than MAX_QUEUE_WAIT, the call
    is skipped entirely in favour of the bounds fallback. Making a citizen wait eight
    seconds for a ward name is worse than not having the ward name.
"""
from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from dataclasses import dataclass

import httpx

from ..config import get_settings

NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"

# Nominatim returns city names in several fields depending on the place type.
_CITY_KEYS = ("city", "town", "municipality", "state_district", "county")
_WARD_KEYS = ("suburb", "neighbourhood", "city_district", "ward", "village")

# (city, min_lat, max_lat, min_lon, max_lon) — generous metropolitan bounds, used
# only when Nominatim gives us nothing. Must stay in step with the registry cities.
_CITY_BOUNDS = [
    ("Hyderabad", 17.20, 17.65, 78.20, 78.70),
    ("Bengaluru", 12.80, 13.15, 77.40, 77.80),
    ("Delhi", 28.40, 28.90, 76.80, 77.40),
]

# 4 decimal places is about 11 m — finer than a ward boundary, coarse enough that repeat
# reports of one problem share a cache entry.
CACHE_PRECISION = 4
CACHE_MAX_ENTRIES = 5_000
CACHE_TTL_SECONDS = 24 * 3600
# Failures expire fast: Nominatim outages are usually short, and a stale "unknown" would
# outlast the problem.
FAILURE_TTL_SECONDS = 60

MIN_REQUEST_INTERVAL = 1.0
MAX_QUEUE_WAIT = 2.0
REQUEST_TIMEOUT = 6.0

_cache: OrderedDict[tuple[float, float], tuple[float, "GeoResult"]] = OrderedDict()
_throttle_lock = asyncio.Lock()
_next_slot = 0.0


@dataclass
class GeoResult:
    address: str | None
    city: str | None
    ward: str | None
    source: str = "nominatim"


def city_from_bounds(latitude: float, longitude: float) -> str | None:
    for city, min_lat, max_lat, min_lon, max_lon in _CITY_BOUNDS:
        if min_lat <= latitude <= max_lat and min_lon <= longitude <= max_lon:
            return city
    return None


def clear_cache() -> None:
    """Drop cached lookups and release the throttle. For tests and for `--reload`."""
    global _next_slot
    _cache.clear()
    _next_slot = 0.0


def _cache_key(latitude: float, longitude: float) -> tuple[float, float]:
    return (round(latitude, CACHE_PRECISION), round(longitude, CACHE_PRECISION))


def _cache_get(key: tuple[float, float]) -> GeoResult | None:
    entry = _cache.get(key)
    if entry is None:
        return None
    expires_at, result = entry
    if time.monotonic() >= expires_at:
        del _cache[key]
        return None
    _cache.move_to_end(key)
    return result


def _cache_put(key: tuple[float, float], result: GeoResult) -> None:
    ttl = CACHE_TTL_SECONDS if result.source == "nominatim" else FAILURE_TTL_SECONDS
    _cache[key] = (time.monotonic() + ttl, result)
    _cache.move_to_end(key)
    while len(_cache) > CACHE_MAX_ENTRIES:
        _cache.popitem(last=False)


async def _reserve_slot() -> bool:
    """Reserve the next request slot. False means the queue is too deep to bother."""
    global _next_slot
    async with _throttle_lock:
        now = time.monotonic()
        slot = max(now, _next_slot)
        if slot - now > MAX_QUEUE_WAIT:
            return False
        _next_slot = slot + MIN_REQUEST_INTERVAL
        delay = slot - now

    # Sleep outside the lock so waiting callers do not serialise on each other's delay.
    if delay > 0:
        await asyncio.sleep(delay)
    return True


def _fallback(latitude: float, longitude: float, display: str | None, ward: str | None) -> GeoResult:
    city = city_from_bounds(latitude, longitude)
    return GeoResult(
        address=display or (f"{city} ({latitude:.5f}, {longitude:.5f})" if city else None),
        city=city,
        ward=ward,
        source="bounds" if city else "none",
    )


async def reverse_geocode(latitude: float, longitude: float) -> GeoResult:
    key = _cache_key(latitude, longitude)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    if not await _reserve_slot():
        # Congested. Do not queue behind a rate limit the citizen cannot see; answer from
        # bounds now. Not cached — the next request may well get a slot.
        return _fallback(latitude, longitude, None, None)

    params = {
        "lat": latitude,
        "lon": longitude,
        "format": "jsonv2",
        "zoom": 18,
        "addressdetails": 1,
    }
    headers = {"User-Agent": get_settings().nominatim_user_agent}

    payload: dict = {}
    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.get(NOMINATIM_URL, params=params, headers=headers)
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError):
        payload = {}

    address = payload.get("address", {}) or {}
    city = next((address[k] for k in _CITY_KEYS if address.get(k)), None)
    ward = next((address[k] for k in _WARD_KEYS if address.get(k)), None)
    display = payload.get("display_name")

    result = (
        GeoResult(address=display, city=city, ward=ward)
        if city
        else _fallback(latitude, longitude, display, ward)
    )
    _cache_put(key, result)
    return result
