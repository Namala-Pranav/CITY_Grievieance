"""Reverse geocoding: GPS -> address, city, ward.

Primary source is OpenStreetMap Nominatim. It rate-limits aggressively (roughly
one request per second) and can be unreachable, so a bundled bounding-box table
for the covered cities backs it up. Failure here must never block a report — the
citizen already gave us coordinates, which is the part that matters.
"""
from __future__ import annotations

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


async def reverse_geocode(latitude: float, longitude: float) -> GeoResult:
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
        async with httpx.AsyncClient(timeout=6.0) as client:
            response = await client.get(NOMINATIM_URL, params=params, headers=headers)
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError):
        payload = {}

    address = payload.get("address", {}) or {}
    city = next((address[k] for k in _CITY_KEYS if address.get(k)), None)
    ward = next((address[k] for k in _WARD_KEYS if address.get(k)), None)
    display = payload.get("display_name")

    if city:
        return GeoResult(address=display, city=city, ward=ward)

    # Nominatim unavailable or unhelpful — fall back to coordinates alone.
    fallback_city = city_from_bounds(latitude, longitude)
    return GeoResult(
        address=display or (f"{fallback_city} ({latitude:.5f}, {longitude:.5f})" if fallback_city else None),
        city=fallback_city,
        ward=ward,
        source="bounds" if fallback_city else "none",
    )
