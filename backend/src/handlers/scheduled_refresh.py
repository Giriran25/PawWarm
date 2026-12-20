"""Scheduled Open-Meteo refresh, score persistence, and idempotent task creation."""
from __future__ import annotations

import json
import logging
import os
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Callable

from ..lib import geo, observations, scoring, weather
from ..lib import db as database
from ..lib import tasks as task_store

logger = logging.getLogger(__name__)
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

_db_override = None
_tasks_override = None
_fetch_override: Callable[[float, float, datetime], dict] | None = None


def _db():
    return _db_override or database


def _tasks():
    return _tasks_override or task_store


def _fetch(lat: float, lon: float, now: datetime) -> dict:
    return _fetch_override(lat, lon, now) if _fetch_override else weather.get_overnight_forecast(lat, lon, now)


def _community_values(item: dict) -> dict:
    community_id = item.get("communityId", item.get("community_id"))
    lat = item.get("exactLatitude", item.get("latitude", item.get("lat")))
    lon = item.get("exactLongitude", item.get("longitude", item.get("lon")))
    if not community_id or lat is None or lon is None:
        raise ValueError("community is missing its ID or private weather coordinates")
    return {
        **item,
        "community_id": community_id,
        "lat": float(lat),
        "lon": float(lon),
        "name": item.get("name", item.get("communityName")),
    }


def refresh_weather(communities: list[dict], now: datetime, db, *, write: bool = True) -> tuple[dict, int]:
    cells: dict[str, list[dict]] = defaultdict(list)
    for raw in communities:
        community = _community_values(raw)
        cells[geo.weather_cell_id(community["lat"], community["lon"])].append(community)

    results: dict[str, dict] = {}
    failures = 0
    for cell_id in cells:
        lat, lon = geo.weather_cell_centre(cell_id)
        try:
            record = {**_fetch(lat, lon, now), "cell_id": cell_id}
            if write:
                db.put_weather(cell_id, record)
            results[cell_id] = record
        except Exception as error:
            failures += 1
            logger.warning(json.dumps({
                "event": "weather_failed",
                "cell_id": cell_id,
                "error_type": type(error).__name__,
            }))
            try:
                previous = db.get_weather(cell_id)
            except Exception as read_error:
                logger.error(json.dumps({
                    "event": "weather_cache_read_failed",
                    "cell_id": cell_id,
                    "error_type": type(read_error).__name__,
                }))
                continue
            if previous:
                results[cell_id] = previous
    return results, failures


def score_community(community: dict, weather_record: dict | None, now: datetime, db) -> dict:
    community = _community_values(community)
    shelters = db.list_shelters(community["community_id"])
    if not shelters:
        raise ValueError("community has no registered shelters")

    pending_records = db.get_pending_observations(community["community_id"], limit=100)
    shelter_results = []
    for shelter in shelters:
        shelter_id = shelter.get("shelterId", shelter.get("shelter_id"))
        if not shelter_id:
            raise ValueError("shelter record is missing its ID")
        latest = db.get_latest_verified(community["community_id"], shelter_id)
        if latest and not latest.get("lastVerifiedAt") and not latest.get("last_verified_at"):
            latest = None
        pending = [
            item for item in pending_records
            if item.get("shelterId", item.get("shelter_id")) == shelter_id
        ]
        unverified_vulnerability = any(
            item.get("vulnerable") for item in pending
        )
        inputs = observations.to_score_inputs(
            latest,
            weather_record,
            pending_count=len(pending),
            unverified_vulnerability=unverified_vulnerability,
        )
        result = scoring.compute_score(inputs, now)
        result["shelter_id"] = shelter_id
        result["shelter_name"] = shelter.get("name") or shelter.get("type")
        shelter_results.append(result)

    combined = scoring.combine_community(shelter_results)
    combined.update({
        "community_id": community["community_id"],
        "community_name": community.get("name"),
        "lat": community["lat"],
        "lon": community["lon"],
        "weather": {
            "overnight_min_c": (weather_record or {}).get(
                "overnight_min_c", (weather_record or {}).get("temperatureMin")
            ),
            "precipitation_probability": (weather_record or {}).get(
                "overnight_max_precip_probability", (weather_record or {}).get("rainProbability")
            ),
            "kind": (weather_record or {}).get("overnight_kind", (weather_record or {}).get("kind")),
            "fetched_at": (weather_record or {}).get("fetched_at", (weather_record or {}).get("fetchedAt")),
            "source": (weather_record or {}).get("source", "Open-Meteo"),
        },
    })
    return combined


def _refresh_cities(event: dict) -> list[str]:
    configured = event.get("cities") or os.environ.get("REFRESH_CITIES", "")
    cities = [str(city).strip() for city in configured.split(",")] if isinstance(configured, str) else configured
    cities = list(dict.fromkeys(city for city in cities if isinstance(city, str) and city.strip()))
    if not cities:
        raise RuntimeError("REFRESH_CITIES must list the cities queried by the scheduled refresh")
    return cities


def run(event: dict | None = None, now: datetime | None = None) -> dict:
    event = event or {}
    now = now or datetime.now(timezone.utc)
    now = now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc)
    db = _db()
    dry_run = event.get("dry_run", False) is True

    communities_by_id = {}
    discovery_errors = 0
    for city in _refresh_cities(event):
        for item in db.list_communities(city):
            try:
                community = _community_values(item)
            except (TypeError, ValueError) as error:
                discovery_errors += 1
                logger.warning(json.dumps({
                    "event": "community_skipped",
                    "community_id": item.get("communityId", item.get("community_id")),
                    "error_type": type(error).__name__,
                }))
                continue
            communities_by_id[community["community_id"]] = community
    communities = list(communities_by_id.values())
    only = set(event.get("community_ids") or [])
    if only:
        communities = [
            community for community in communities
            if community["community_id"] in only
        ]

    weather_by_cell, weather_errors = refresh_weather(
        communities, now, db, write=not dry_run
    )
    summary = {
        "communities": 0,
        "HIGH": 0,
        "MEDIUM": 0,
        "LOW": 0,
        "tasks_created": 0,
        "errors": discovery_errors + weather_errors,
        "weather_cells": len(weather_by_cell),
    }
    for community in communities:
        try:
            cell_id = geo.weather_cell_id(community["lat"], community["lon"])
            record = score_community(community, weather_by_cell.get(cell_id), now, db)
            if not dry_run:
                db.put_score(community["community_id"], record)
                if record["priority"] == "HIGH":
                    created = _tasks().create_inspection_task(
                        community["community_id"], now.date().isoformat()
                    )
                    summary["tasks_created"] += bool(created)
            summary["communities"] += 1
            summary[record["priority"]] += 1
        except Exception as error:
            summary["errors"] += 1
            logger.error(json.dumps({
                "event": "score_failed",
                "community_id": community["community_id"],
                "error_type": type(error).__name__,
            }))

    event_name = "refresh_complete" if summary["errors"] == 0 else "refresh_partial_failure"
    logger.info(json.dumps({"event": event_name, **summary}))
    return summary


def handler(event: dict, context: Any = None) -> dict:
    summary = run(event)
    if summary["errors"]:
        raise RuntimeError(
            f"Scheduled refresh completed with {summary['errors']} error(s)"
        )
    return summary
