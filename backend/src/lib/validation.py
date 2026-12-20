"""
PAWWARM - input validation for shelter observations and public requests.
Owner: Member 3

All anonymous input is untrusted. Every public route must pass its body
through these functions before anything is written to DynamoDB.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

# ---------------------------------------------------------------------------
# Shared enums (keep in sync with docs/api.md and the frontend form)
# ---------------------------------------------------------------------------
SHELTER_CONDITIONS = ("GOOD", "FAIR", "DAMAGED", "MISSING")
BEDDING_CONDITIONS = ("DRY", "WET", "DAMAGED", "MISSING")
ANIMALS_PRESENT = ("YES", "NO", "UNSURE")
VULNERABILITY_FLAGS = ("YOUNG", "INJURED", "SICK")
OBSERVATION_STATUSES = ("PENDING", "VERIFIED", "REJECTED")

MAX_ANIMAL_COUNT = 50
MAX_NOTES_LENGTH = 500
MAX_REVIEW_REASON_LENGTH = 200

# QR tokens are random, URL-safe strings (e.g. secrets.token_urlsafe(16) -> 22 chars).
# They never contain the shelter name, community name or coordinates.
QR_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,43}$")
# Photo keys are issued by Member 1's presigned-upload endpoint.
PHOTO_KEY_RE = re.compile(r"^uploads/observations/[A-Za-z0-9_-]{8,64}\.(jpg|jpeg|png|webp)$")

ALLOWED_OBSERVATION_FIELDS = {
    "shelter_condition",
    "bedding_condition",
    "animals_present",
    "animal_count",
    "vulnerable",
    "notes",
    "photo_key",
    "website",  # honeypot field - must stay empty (bots fill every input)
}


class ValidationError(ValueError):
    """Raised when input fails validation. `errors` maps field -> message."""

    def __init__(self, errors: dict[str, str]):
        self.errors = errors
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))


def clean_text(value: Any, max_len: int) -> str:
    """Normalise free text: NFC, strip control characters, collapse whitespace, trim."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise TypeError("expected string")
    text = unicodedata.normalize("NFC", value)
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:max_len]


def validate_qr_token(token: Any) -> str:
    if not isinstance(token, str) or not QR_TOKEN_RE.match(token):
        raise ValidationError({"qr_token": "invalid QR code"})
    return token


def _enum(errors: dict, body: dict, field: str, allowed: tuple, required: bool) -> str | None:
    value = body.get(field)
    if value is None or value == "":
        if required:
            errors[field] = "required"
        return None
    if not isinstance(value, str) or value.upper() not in allowed:
        errors[field] = f"must be one of {', '.join(allowed)}"
        return None
    return value.upper()


def validate_observation(body: Any) -> dict:
    """
    Validate a shelter-condition report (anonymous or authenticated).

    Returns a clean dict containing only known fields. Raises ValidationError.
    """
    if not isinstance(body, dict):
        raise ValidationError({"body": "must be a JSON object"})

    errors: dict[str, str] = {}

    unknown = set(body) - ALLOWED_OBSERVATION_FIELDS
    if unknown:
        errors["body"] = f"unknown fields: {', '.join(sorted(unknown))}"

    if body.get("website"):
        # Honeypot tripped. Report a generic error; don't reveal why.
        errors["body"] = "invalid submission"

    shelter = _enum(errors, body, "shelter_condition", SHELTER_CONDITIONS, required=True)
    bedding = _enum(errors, body, "bedding_condition", BEDDING_CONDITIONS, required=True)
    present = _enum(errors, body, "animals_present", ANIMALS_PRESENT, required=True)

    count = body.get("animal_count")
    if count is not None:
        if isinstance(count, bool) or not isinstance(count, int):
            errors["animal_count"] = "must be a whole number"
        elif not 0 <= count <= MAX_ANIMAL_COUNT:
            errors["animal_count"] = f"must be between 0 and {MAX_ANIMAL_COUNT}"
    if present == "NO" and isinstance(count, int) and count > 0:
        errors["animal_count"] = "must be 0 or empty when animals_present is NO"

    vulnerable_raw = body.get("vulnerable") or []
    vulnerable: list[str] = []
    if not isinstance(vulnerable_raw, list):
        errors["vulnerable"] = "must be a list"
    else:
        for flag in vulnerable_raw:
            if not isinstance(flag, str) or flag.upper() not in VULNERABILITY_FLAGS:
                errors["vulnerable"] = f"allowed values: {', '.join(VULNERABILITY_FLAGS)}"
                break
            if flag.upper() not in vulnerable:
                vulnerable.append(flag.upper())

    try:
        notes = clean_text(body.get("notes"), MAX_NOTES_LENGTH)
    except TypeError:
        errors["notes"] = "must be text"
        notes = ""

    photo_key = body.get("photo_key")
    if photo_key is not None and (not isinstance(photo_key, str) or not PHOTO_KEY_RE.match(photo_key)):
        errors["photo_key"] = "invalid photo reference"

    if errors:
        raise ValidationError(errors)

    return {
        "shelter_condition": shelter,
        "bedding_condition": bedding,
        "animals_present": present,
        "animal_count": count if present != "NO" else 0,
        "vulnerable": vulnerable,
        "notes": notes,
        "photo_key": photo_key,
    }


def validate_review(body: Any) -> dict:
    """Validate a maintainer's verify/reject decision."""
    if not isinstance(body, dict):
        raise ValidationError({"body": "must be a JSON object"})
    errors: dict[str, str] = {}
    decision = _enum(errors, body, "decision", ("VERIFIED", "REJECTED"), required=True)
    try:
        reason = clean_text(body.get("reason"), MAX_REVIEW_REASON_LENGTH)
    except TypeError:
        errors["reason"] = "must be text"
        reason = ""
    if decision == "REJECTED" and not reason:
        errors["reason"] = "required when rejecting"
    if errors:
        raise ValidationError(errors)
    return {"decision": decision, "reason": reason}


def validate_coordinates(lat: Any, lon: Any) -> tuple[float, float]:
    if isinstance(lat, bool) or isinstance(lon, bool):
        raise ValidationError({"location": "latitude and longitude must be numbers"})
    try:
        lat_f, lon_f = float(lat), float(lon)
    except (TypeError, ValueError):
        raise ValidationError({"location": "latitude and longitude must be numbers"})
    if not (6 <= lat_f <= 38 and 68 <= lon_f <= 98):
        raise ValidationError({"location": "coordinates must be within India"})
    return lat_f, lon_f
