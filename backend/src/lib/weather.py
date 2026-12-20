"""
PAWWARM - Open-Meteo weather integration.
Owner: Member 3

Open-Meteo Forecast API: https://open-meteo.com/en/docs (free, no API key for
non-commercial use - check their terms before any commercial use).

Measured vs forecast:
    Open-Meteo returns MODEL data. Its "current" block is a modelled value for
    the current time, not a reading from a weather station. PAWWARM therefore
    stores both values with an explicit `kind`:
        overnight_min  -> kind = "FORECAST"
        current        -> kind = "MODEL_CURRENT" (not a station measurement)
    The MVP has no measured station observations; the UI must not call any of
    these values "measured".

Overnight window: 18:00 local today -> 08:00 local tomorrow. If called between
00:00 and 08:00 local, the window is now -> 08:00 today.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from .validation import validate_coordinates

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT_S = 6
RETRIES = 2
NIGHT_START_HOUR = 18
NIGHT_END_HOUR = 8


class WeatherError(Exception):
    pass


def build_url(lat: float, lon: float) -> str:
    lat, lon = validate_coordinates(lat, lon)
    params = {
        "latitude": f"{lat:.3f}",
        "longitude": f"{lon:.3f}",
        "hourly": "temperature_2m,precipitation_probability",
        "current": "temperature_2m",
        "timezone": "auto",
        "forecast_days": 2,
    }
    return f"{OPEN_METEO_URL}?{urllib.parse.urlencode(params)}"


def fetch_raw(lat: float, lon: float) -> dict:
    url = build_url(lat, lon)
    last_err: Exception | None = None
    for attempt in range(RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "PAWWARM/1.0 (hackathon)"})
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
                return json.loads(resp.read().decode())
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
            last_err = e
            time.sleep(0.5 * (attempt + 1))
    raise WeatherError(f"Open-Meteo request failed ({type(last_err).__name__})")


def overnight_window(now_local: datetime) -> tuple[datetime, datetime]:
    """Return (start, end) naive local datetimes for 'tonight'."""
    today = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    if now_local.hour < NIGHT_END_HOUR:
        return now_local.replace(minute=0, second=0, microsecond=0), today + timedelta(hours=NIGHT_END_HOUR)
    return today + timedelta(hours=NIGHT_START_HOUR), today + timedelta(days=1, hours=NIGHT_END_HOUR)


def parse_forecast(raw: dict, now_utc: datetime | None = None) -> dict:
    """Turn an Open-Meteo response into a PAWWARM weather record (no keys)."""
    try:
        offset = int(raw.get("utc_offset_seconds", 0))
        times = raw["hourly"]["time"]
        temps = raw["hourly"]["temperature_2m"]
    except (KeyError, TypeError) as e:
        raise WeatherError(f"unexpected Open-Meteo response: missing {type(e).__name__}")

    now_utc = now_utc or datetime.now(timezone.utc)
    now_local = (now_utc + timedelta(seconds=offset)).replace(tzinfo=None)
    start, end = overnight_window(now_local)

    window = []
    for t, temp in zip(times, temps):
        if temp is None:
            continue
        try:
            ts, temp_value = datetime.fromisoformat(t), float(temp)
        except (TypeError, ValueError):
            raise WeatherError("Open-Meteo returned an invalid hourly forecast value")
        if start <= ts <= end:
            window.append((ts, temp_value))
    if not window:
        raise WeatherError("no hourly forecast values inside the overnight window")

    min_ts, min_temp = min(window, key=lambda x: x[1])

    precip = raw["hourly"].get("precipitation_probability") or []
    try:
        precip_window = [
            float(p) for t, p in zip(times, precip)
            if p is not None and start <= datetime.fromisoformat(t) <= end
        ]
    except (TypeError, ValueError):
        raise WeatherError("Open-Meteo returned an invalid precipitation probability")
    if any(not 0 <= probability <= 100 for probability in precip_window):
        raise WeatherError("Open-Meteo returned an out-of-range precipitation probability")

    current = raw.get("current") or {}
    return {
        "overnight_min_c": round(min_temp, 1),
        "overnight_min_at_local": min_ts.isoformat(),
        "overnight_window_local": [start.isoformat(), end.isoformat()],
        "overnight_max_precip_probability": max(precip_window) if precip_window else None,
        "overnight_kind": "FORECAST",
        "current_temp_c": current.get("temperature_2m"),
        "current_kind": "MODEL_CURRENT",
        "timezone": raw.get("timezone"),
        "source": "open-meteo",
        "fetched_at": now_utc.isoformat(),
        "hours_in_window": len(window),
    }


def get_overnight_forecast(lat: float, lon: float, now_utc: datetime | None = None) -> dict:
    return parse_forecast(fetch_raw(lat, lon), now_utc)
