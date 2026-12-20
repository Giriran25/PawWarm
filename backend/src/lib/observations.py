"""
PAWWARM - shelter observation business logic.
Owner: Member 3 (Member 1 calls the review/maintainer functions from the
authenticated routes in app_api.py and persists the results).

Lifecycle:
    anonymous QR report      -> PENDING  (never affects the score)
    maintainer verifies      -> VERIFIED (feeds the Winter Attention Score)
    maintainer rejects       -> REJECTED (kept for audit, ignored by scoring)
    maintainer's own report  -> VERIFIED immediately (authenticated, role-checked by Member 1)

Database access goes through Member 1's lib/db.py. Every function accepts a
`db` argument so tests can pass a fake; production code leaves it as None.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Any

from . import ratelimit, validation
from .scoring import ScoreInputs


class NotFound(Exception):
    pass


class ObservationStateError(Exception):
    """Raised when a review is attempted on an observation that isn't PENDING."""


def _db(db):
    if db is not None:
        return db
    from . import db as real_db
    return real_db


def new_observation_id(now: datetime) -> str:
    """Time-sortable id: 13-digit epoch ms + random suffix."""
    return f"{int(now.timestamp() * 1000):013d}-{secrets.token_hex(4)}"


def _base_record(shelter: dict, clean: dict, now: datetime) -> dict:
    return {
        "observation_id": new_observation_id(now),
        "shelter_id": shelter["shelter_id"],
        "community_id": shelter["community_id"],
        "submitted_at": now.isoformat(),
        **clean,
    }


def submit_anonymous(qr_token: str, body: Any, source_ip: str, *, db=None,
                     counter_store=None, now: datetime | None = None) -> dict:
    """
    Handle POST /public/qr/{token}/observations.

    Order matters: validate token -> look up shelter -> rate-limit -> validate
    body -> write. Raises validation.ValidationError, NotFound or
    ratelimit.RateLimitExceeded.
    """
    now = now or datetime.now(timezone.utc)
    d = _db(db)
    validation.validate_qr_token(qr_token)

    shelter = d.get_shelter_by_qr(qr_token)
    if not shelter or shelter.get("status", "ACTIVE") != "ACTIVE":
        raise NotFound("unknown or inactive QR code")

    store = counter_store or ratelimit.DynamoCounterStore()
    ratelimit.check(source_ip, shelter["shelter_id"], store)

    clean = validation.validate_observation(body)
    record = {
        **_base_record(shelter, clean, now),
        "status": "PENDING",
        "source": "ANONYMOUS",
        # One-way hash so maintainers can spot repeat spam without seeing IPs
        "reporter_hash": ratelimit.hash_source(source_ip or "unknown", "reporter")[:16],
    }
    d.put_observation(record)
    return {
        "observation_id": record["observation_id"],
        "status": "PENDING",
        "message": "Thank you. A shelter maintainer will review this report.",
    }


def create_maintainer_observation(shelter: dict, body: Any, user_id: str, *,
                                  db=None, now: datetime | None = None) -> dict:
    """Authenticated maintainer report. Caller (Member 1) must check the role first."""
    now = now or datetime.now(timezone.utc)
    clean = validation.validate_observation(body)
    record = {
        **_base_record(shelter, clean, now),
        "status": "VERIFIED",
        "source": "MAINTAINER",
        "reported_by": user_id,
        "reviewed_by": user_id,
        "reviewed_at": now.isoformat(),
    }
    _db(db).put_observation(record)
    return record


def review(observation: dict, body: Any, reviewer_id: str,
           now: datetime | None = None) -> dict:
    """
    Pure function: return the updated observation after a verify/reject decision.

    Member 1 must persist it with a condition `status = PENDING` so two
    maintainers can't review the same report twice.
    """
    now = now or datetime.now(timezone.utc)
    decision = validation.validate_review(body)
    if observation.get("status") != "PENDING":
        raise ObservationStateError(
            f"observation is {observation.get('status')}, only PENDING can be reviewed")
    return {
        **observation,
        "status": decision["decision"],
        "reviewed_by": reviewer_id,
        "reviewed_at": now.isoformat(),
        "review_reason": decision["reason"],
    }


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def to_score_inputs(latest_verified: dict | None, weather: dict | None,
                    pending_count: int = 0,
                    unverified_vulnerability: bool = False) -> ScoreInputs:
    """Build scoring inputs from the newest VERIFIED observation and weather record."""
    if latest_verified and latest_verified.get("status") != "VERIFIED":
        raise ValueError("scoring only accepts VERIFIED observations")
    lv = latest_verified or {}
    w = weather or {}
    return ScoreInputs(
        overnight_min_c=w.get("overnight_min_c", w.get("temperatureMin")),
        precipitation_probability=w.get(
            "overnight_max_precip_probability",
            w.get("rainProbability"),
        ),
        weather_fetched_at=_parse_dt(w.get("fetched_at") or w.get("fetchedAt")),
        shelter_condition=lv.get("shelter_condition", lv.get("shelterCondition")),
        bedding_condition=lv.get("bedding_condition", lv.get("beddingCondition")),
        last_verified_at=_parse_dt(
            lv.get("reviewed_at")
            or lv.get("reviewedAt")
            or lv.get("lastVerifiedAt")
            or lv.get("submitted_at")
            or lv.get("createdAt")
        ),
        vulnerable=list(lv.get("vulnerable") or []),
        unverified_vulnerability=unverified_vulnerability,
    )


PUBLIC_FIELDS = ("observation_id", "status", "submitted_at", "shelter_condition",
                 "bedding_condition", "animals_present", "animal_count")


def public_view(observation: dict) -> dict:
    """Strip reporter hash, notes, photo keys and reviewer ids for public output."""
    result = {k: observation.get(k) for k in PUBLIC_FIELDS}
    if result["observation_id"] is None:
        result["observation_id"] = observation.get("observationId")
    if result["submitted_at"] is None:
        result["submitted_at"] = observation.get("createdAt")
    if result["shelter_condition"] is None:
        result["shelter_condition"] = observation.get("shelterCondition")
    if result["bedding_condition"] is None:
        result["bedding_condition"] = observation.get("beddingCondition")
    if result["animal_count"] is None:
        result["animal_count"] = observation.get("approxCount")
    if result["status"] is None:
        result["status"] = observation.get("trust")
    return result
