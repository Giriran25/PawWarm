"""Unauthenticated, privacy-filtered community and QR reporting API."""
from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any, Callable

from ..lib import db, geo, observations, ratelimit, validation

logger = logging.getLogger(__name__)
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))
MAX_BODY_BYTES = 8192
_db_override = None
_counter_store_override = None


def _database():
    return _db_override or db


def _response(status: int, body: Any, headers: dict | None = None) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", **(headers or {})},
        "body": json.dumps(body, default=str),
    }


def _error(status: int, code: str, message: str, details: Any = None, headers=None) -> dict:
    result = {"error": {"code": code, "message": message}}
    if details:
        result["error"]["details"] = details
    return _response(status, result, headers)


def _json_body(event: dict) -> Any:
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        try:
            raw = base64.b64decode(raw, validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            raise validation.ValidationError({"body": "invalid encoded JSON"})
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_BODY_BYTES:
        raise validation.ValidationError({"body": "request too large"})
    try:
        body = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        raise validation.ValidationError({"body": "invalid JSON"})
    if not isinstance(body, dict):
        raise validation.ValidationError({"body": "must be a JSON object"})
    return body


def _source_ip(event: dict) -> str:
    return (
        event.get("requestContext", {})
        .get("http", {})
        .get("sourceIp", "")
    )


def _public_community(item: dict, database) -> dict:
    community_id = item.get("communityId", item.get("community_id"))
    latitude = item.get("publicLatitude")
    longitude = item.get("publicLongitude")
    if latitude is None or longitude is None:
        public_location = None
    else:
        public_location = geo.public_location(float(latitude), float(longitude))

    score = database.get_latest_public_score(community_id) if community_id else None
    current_score = score.get("score", score.get("total")) if score else None
    computed_at = (
        score.get("computed_at")
        or score.get("calculatedAt")
        or score.get("scoreAt")
    ) if score else None
    has_score = current_score is not None and computed_at is not None
    weather_data = score.get("weather") if score and has_score else None
    result = {
        "communityId": community_id,
        "name": item.get("name"),
        "city": item.get("city"),
        "species": item.get("species", []),
        "estimatedCount": item.get("estimatedCount", 0),
        "publicLatitude": public_location["lat"] if public_location else None,
        "publicLongitude": public_location["lon"] if public_location else None,
        "location": public_location,
        "currentScore": current_score if has_score else None,
        "priority": score.get("priority") if has_score else None,
        "scoreAt": computed_at if has_score else None,
        "components": score.get("components", []) if has_score else [],
        "reasons": score.get("reasons", []) if has_score else [],
        "lowConfidence": score.get("lowConfidence", True) if has_score else True,
        "algorithmVersion": score.get("algorithmVersion") if has_score else None,
        "weather": weather_data,
    }
    return result


def get_public_communities(event: dict) -> dict:
    city = (event.get("queryStringParameters") or {}).get("city")
    if not isinstance(city, str) or not city.strip():
        raise validation.ValidationError({"city": "required"})
    database = _database()
    communities = database.list_public_communities(city.strip())
    items = [_public_community(item, database) for item in communities]
    return _response(200, {"communities": items, "count": len(items)})


def get_qr_summary(event: dict) -> dict:
    token = validation.validate_qr_token((event.get("pathParameters") or {}).get("token"))
    database = _database()
    shelter = database.get_shelter_by_qr(token)
    if not shelter or shelter.get("status", "ACTIVE") != "ACTIVE":
        return _error(404, "NOT_FOUND", "Unknown or inactive QR code")

    community_id = shelter.get("community_id", shelter.get("communityId"))
    community = database.get_public_community(community_id) or {}
    score = database.get_latest_public_score(community_id)
    score_date = (
        score.get("computed_at") or score.get("calculatedAt")
    ) if score else None
    current_priority = None
    if score and score.get("score", score.get("total")) is not None and score_date:
        current_priority = {
            "priority": score.get("priority"),
            "score": score.get("score", score.get("total")),
            "computed_at": score_date,
            "lowConfidence": score.get("lowConfidence", True),
        }

    location = None
    if shelter.get("lat") is not None and shelter.get("lon") is not None:
        location = geo.public_location(float(shelter["lat"]), float(shelter["lon"]))
    return _response(200, {
        "shelter": {
            "name": shelter.get("name") or shelter.get("shelter_type") or shelter.get("type"),
            "type": shelter.get("shelter_type") or shelter.get("type"),
            "communityName": community.get("name"),
            "city": community.get("city"),
            "location": location,
        },
        "current_priority": current_priority,
        "form": {
            "shelter_condition": list(validation.SHELTER_CONDITIONS),
            "bedding_condition": list(validation.BEDDING_CONDITIONS),
            "animals_present": list(validation.ANIMALS_PRESENT),
            "vulnerable": list(validation.VULNERABILITY_FLAGS),
            "max_animal_count": validation.MAX_ANIMAL_COUNT,
            "max_notes_length": validation.MAX_NOTES_LENGTH,
        },
    })


def _report_payload(body: dict) -> dict:
    mapping = {
        "shelterCondition": "shelter_condition",
        "beddingCondition": "bedding_condition",
        "animalsPresent": "animals_present",
        "animalCount": "animal_count",
        "photoKey": "photo_key",
    }
    result = {mapping.get(key, key): value for key, value in body.items()}
    result.setdefault("website", "")
    result.setdefault("vulnerable", [])
    return result


def post_report(event: dict) -> dict:
    token = (event.get("pathParameters") or {}).get("token")
    body = _report_payload(_json_body(event))
    result = observations.submit_anonymous(
        token,
        body,
        _source_ip(event),
        db=_database(),
        counter_store=_counter_store_override,
    )
    logger.info(json.dumps({"event": "observation_submitted"}))
    return _response(202, result)


def handler(event: dict, context: Any = None) -> dict:
    route = event.get("routeKey", "")
    routes: dict[str, Callable[[dict], dict]] = {
        "GET /public/communities": get_public_communities,
        "GET /public/qr/{token}": get_qr_summary,
        "POST /public/qr/{token}/reports": post_report,
    }
    endpoint = routes.get(route)
    if endpoint is None:
        return _error(404, "NOT_FOUND", "Route not found")
    try:
        return endpoint(event)
    except validation.ValidationError as error:
        return _error(400, "VALIDATION_ERROR", "Invalid input", error.errors)
    except observations.NotFound as error:
        return _error(404, "NOT_FOUND", str(error))
    except ratelimit.RateLimitExceeded as error:
        return _error(
            429,
            "RATE_LIMITED",
            "Too many reports. Please try again later.",
            headers={"Retry-After": str(error.retry_after)},
        )
    except Exception as error:
        logger.error("Public API failed (%s)", type(error).__name__)
        return _error(500, "INTERNAL_ERROR", "Something went wrong")
