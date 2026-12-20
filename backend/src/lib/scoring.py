"""Experimental, explainable Winter Attention Score calculation."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

ALGORITHM_VERSION = "was-v1.0"
FORMULA_VERSION = ALGORITHM_VERSION


@dataclass
class ScoreInputs:
    overnight_min_c: float | None = None
    precipitation_probability: float | None = None
    weather_fetched_at: datetime | None = None
    shelter_condition: str | None = None
    bedding_condition: str | None = None
    last_verified_at: datetime | None = None
    vulnerable: list[str] = field(default_factory=list)
    unverified_vulnerability: bool = False


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _component(name: str, points: float, maximum: int, reason: str) -> dict:
    return {
        "name": name,
        "points": round(points, 2),
        "max": maximum,
        "reason": reason,
    }


def classify(score: int | float) -> str:
    if score >= 60:
        return "HIGH"
    if score >= 35:
        return "MEDIUM"
    return "LOW"


def staleness_points(hours: float | None) -> int:
    if hours is None or hours > 48:
        return 15
    if hours >= 24:
        return 10
    if hours >= 12:
        return 5
    return 0


def compute_score(inp: ScoreInputs, now: datetime | None = None) -> dict:
    now = _utc(now) or datetime.now(timezone.utc)
    components = []
    low_confidence = False

    temperature = inp.overnight_min_c
    fetched_at = _utc(inp.weather_fetched_at)
    weather_fresh = (
        temperature is not None
        and fetched_at is not None
        and timedelta(0) <= now - fetched_at <= timedelta(hours=6)
    )
    if not weather_fresh:
        cold = 30.0
        low_confidence = True
        cold_reason = "Weather is unavailable or stale; maximum cold-exposure allowance used conservatively"
    else:
        temperature = float(temperature)
        cold = 30 * min(1.0, max(0.0, (15 - temperature) / 15))
        cold_reason = f"Forecast overnight minimum {temperature:.1f} C"

    components.append(_component("coldExposure", cold, 30, cold_reason))

    precipitation = inp.precipitation_probability
    wet = 5 if weather_fresh and precipitation is not None and float(precipitation) >= 60 else 0
    if not weather_fresh or precipitation is None:
        low_confidence = True
        wet_reason = "Overnight precipitation probability unavailable"
    else:
        wet_reason = f"Overnight precipitation probability {float(precipitation):.0f}%"
    components.append(_component("wetWeather", wet, 5, wet_reason))

    shelter_points = {"NONE": 20, "MISSING": 20, "DAMAGED": 14, "FAIR": 6, "GOOD": 0}
    shelter = str(inp.shelter_condition or "").upper()
    if shelter not in shelter_points:
        shelter = "NONE"
        low_confidence = True
        shelter_reason = "Shelter condition unavailable; treated conservatively as no shelter"
    else:
        shelter_reason = f"Verified shelter condition: {shelter.lower()}"
    components.append(_component("shelterCondition", shelter_points[shelter], 20, shelter_reason))

    bedding_points = {"MISSING": 20, "WET": 18, "DAMAGED": 10, "DRY": 0}
    bedding = str(inp.bedding_condition or "").upper()
    if bedding not in bedding_points:
        bedding = "MISSING"
        low_confidence = True
        bedding_reason = "Bedding condition unavailable; treated conservatively as missing"
    else:
        bedding_reason = f"Verified bedding condition: {bedding.lower()}"
    components.append(_component("beddingCondition", bedding_points[bedding], 20, bedding_reason))

    verified_at = _utc(inp.last_verified_at)
    age_hours = (now - verified_at).total_seconds() / 3600 if verified_at else None
    staleness = staleness_points(age_hours)
    if age_hours is None:
        staleness_reason = "No verified observation is available"
        low_confidence = True
    else:
        staleness_reason = f"Latest verified observation is {max(0, age_hours):.1f} hours old"
        if age_hours < 0:
            low_confidence = True
    components.append(_component("verificationStaleness", staleness, 15, staleness_reason))

    verified_vulnerability = bool(inp.vulnerable)
    vulnerability = 10 if verified_vulnerability else 5 if inp.unverified_vulnerability else 0
    if verified_vulnerability:
        vulnerability_reason = "Verified vulnerable-animal indicators were reported"
    elif inp.unverified_vulnerability:
        vulnerability_reason = "Vulnerability is reported but remains unverified"
        low_confidence = True
    else:
        vulnerability_reason = "No verified vulnerability indicators are recorded"
    components.append(_component("vulnerability", vulnerability, 10, vulnerability_reason))

    score = min(100, max(0, round(sum(item["points"] for item in components))))
    priority = classify(score)
    reasons = [item["reason"] for item in components if item["points"] > 0 or low_confidence]
    return {
        "score": score,
        "priority": priority,
        "components": components,
        "reasons": reasons,
        "lowConfidence": low_confidence,
        "low_confidence": low_confidence,
        "algorithmVersion": ALGORITHM_VERSION,
        "formula_version": ALGORITHM_VERSION,
        "scoreAt": now.isoformat(),
        "computed_at": now.isoformat(),
    }


def combine_community(shelter_results: list[dict]) -> dict:
    if not shelter_results:
        raise ValueError("community has no shelters")
    worst = max(shelter_results, key=lambda item: item["score"])
    return {
        **worst,
        "shelters": shelter_results,
        "shelters_high": sum(item["priority"] == "HIGH" for item in shelter_results),
        "shelters_total": len(shelter_results),
    }
