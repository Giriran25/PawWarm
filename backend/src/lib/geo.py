"""
PAWWARM - location privacy and geographic helpers.
Owner: Member 3

Rules:
* Exact shelter coordinates are stored once (shelter record, Member 1) and are
  only returned to authenticated maintainers / the volunteer assigned to a task.
* Every public response uses `public_location()`, which rounds to 2 decimals
  (roughly 1.1 km north-south) - enough to show the neighbourhood, not the spot.
* Weather is fetched per grid cell (0.1 degree, roughly 11 km) so nearby
  communities share one Open-Meteo call.
"""
from __future__ import annotations

import math
from math import isfinite

EARTH_RADIUS_KM = 6371.0088
PUBLIC_DECIMALS = 2
WEATHER_CELL_DEGREES = 0.1


def _validate_point(lat: float, lon: float) -> tuple[float, float]:
    lat, lon = float(lat), float(lon)
    if not isfinite(lat) or not isfinite(lon) or not 6 <= lat <= 38 or not 68 <= lon <= 98:
        raise ValueError("coordinates must be finite values within India")
    return lat, lon


def round_coord(value: float, decimals: int = PUBLIC_DECIMALS) -> float:
    if not isfinite(float(value)) or decimals < 0:
        raise ValueError("coordinate and precision must be valid")
    # Use floor-to-cell centre instead of round() so values never "snap" toward
    # the true point in a predictable way at boundaries.
    step = 10 ** -decimals
    return round(math.floor(value / step) * step + step / 2, decimals + 3)


def public_location(lat: float, lon: float) -> dict:
    """Approximate location that is safe to expose on public maps/lists."""
    lat, lon = _validate_point(lat, lon)
    return {
        "lat": round_coord(lat),
        "lon": round_coord(lon),
        "precision_km": 1.1,
        "approximate": True,
    }


def weather_cell_id(lat: float, lon: float) -> str:
    """Grid cell id used to deduplicate weather requests, e.g. 'CELL#12.9#77.5'."""
    lat, lon = _validate_point(lat, lon)
    lat_c = math.floor(lat / WEATHER_CELL_DEGREES) * WEATHER_CELL_DEGREES
    lon_c = math.floor(lon / WEATHER_CELL_DEGREES) * WEATHER_CELL_DEGREES
    return f"CELL#{lat_c:.1f}#{lon_c:.1f}"


def weather_cell_centre(cell_id: str) -> tuple[float, float]:
    _, lat_s, lon_s = cell_id.split("#")
    half = WEATHER_CELL_DEGREES / 2
    return round(float(lat_s) + half, 3), round(float(lon_s) + half, 3)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1, lon1 = _validate_point(lat1, lon1)
    lat2, lon2 = _validate_point(lat2, lon2)
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def within_radius(items: list[dict], lat: float, lon: float, radius_km: float,
                  lat_key: str = "lat", lon_key: str = "lon") -> list[dict]:
    """Return items within radius, sorted nearest first, with `distance_km` added."""
    lat, lon = _validate_point(lat, lon)
    if not isfinite(float(radius_km)) or radius_km <= 0:
        raise ValueError("radius must be a positive finite number")
    out = []
    for item in items:
        d = haversine_km(lat, lon, float(item[lat_key]), float(item[lon_key]))
        if d <= radius_km:
            out.append({**item, "distance_km": round(d, 2)})
    return sorted(out, key=lambda x: x["distance_km"])
