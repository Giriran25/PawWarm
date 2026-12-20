import json
from datetime import datetime, timezone

import pytest

from src.handlers import public_api, scheduled_refresh
from src.lib import geo, ratelimit, scoring, validation, weather
from src.handlers.public_api_adapter import handler as public_api_adapter


def test_score_boundaries_and_conservative_missing_data():
    assert scoring.classify(60) == "HIGH"
    assert scoring.classify(59) == "MEDIUM"
    assert scoring.classify(35) == "MEDIUM"
    assert scoring.classify(34) == "LOW"

    result = scoring.compute_score(
        scoring.ScoreInputs(
            shelter_condition=None,
            bedding_condition=None,
        ),
        datetime(2026, 12, 19, tzinfo=timezone.utc),
    )
    assert result["score"] == 85
    assert result["priority"] == "HIGH"
    assert result["lowConfidence"] is True


def test_observation_validation_bounds_and_honeypot():
    valid = {
        "shelter_condition": "FAIR",
        "bedding_condition": "WET",
        "animals_present": "YES",
        "animal_count": 50,
    }
    assert validation.validate_observation(valid)["animal_count"] == 50

    with pytest.raises(validation.ValidationError):
        validation.validate_observation({**valid, "animal_count": 51})
    with pytest.raises(validation.ValidationError):
        validation.validate_observation({**valid, "website": "spam"})


def test_public_community_response_uses_approximate_coordinates(monkeypatch):
    class FakeDatabase:
        def list_public_communities(self, city):
            assert city == "Bangalore"
            return [{
                "communityId": "community-1",
                "name": "Street dogs",
                "city": city,
                "publicLatitude": 12.97,
                "publicLongitude": 77.59,
            }]

        def get_latest_public_score(self, community_id):
            return {
                "score": 72,
                "priority": "HIGH",
                "calculatedAt": "2026-12-19T12:00:00+00:00",
                "components": [{"name": "coldExposure", "points": 25}],
            }

        def get_public_community(self, community_id):
            return None

    monkeypatch.setattr(public_api, "_db_override", FakeDatabase())
    response = public_api.handler({
        "routeKey": "GET /public/communities",
        "queryStringParameters": {"city": "Bangalore"},
    })
    body = json.loads(response["body"])
    item = body["communities"][0]

    assert response["statusCode"] == 200
    assert item["currentScore"] == 72
    assert item["location"]["approximate"] is True
    assert item["publicLatitude"] != 12.9716
    assert "exactLatitude" not in item
    assert "exactLongitude" not in item
    assert "maintainerId" not in item
    assert "maintainerEmail" not in item


def test_public_lookup_rejects_revoked_qr(monkeypatch):
    class FakeDatabase:
        def get_shelter_by_qr(self, token):
            assert token == "opaque-token-123456"
            return None

    monkeypatch.setattr(public_api, "_db_override", FakeDatabase())
    response = public_api.handler({
        "routeKey": "GET /public/qr/{token}",
        "pathParameters": {"token": "opaque-token-123456"},
    })

    assert response["statusCode"] == 404
    assert "opaque-token-123456" not in response["body"]


def test_public_report_is_persisted_pending(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_SALT", "test-only-salt")
    counter_store = ratelimit.InMemoryCounterStore()

    class FakeDatabase:
        saved = None

        def get_shelter_by_qr(self, token):
            assert token == "opaque-token-123456"
            return {
                "shelter_id": "shelter-1",
                "community_id": "community-1",
                "status": "ACTIVE",
            }

        def put_observation(self, record):
            self.saved = record

    fake_db = FakeDatabase()
    monkeypatch.setattr(public_api, "_db_override", fake_db)
    monkeypatch.setattr(public_api, "_counter_store_override", counter_store)
    response = public_api_adapter({
        "routeKey": "POST /public/qr/{token}/reports",
        "pathParameters": {"token": "opaque-token-123456"},
        "requestContext": {"http": {"sourceIp": "192.0.2.10"}},
        "body": json.dumps({
            "shelterCondition": "FAIR",
            "beddingCondition": "WET",
            "animalsPresent": "YES",
            "animalCount": 2,
            "notes": "Short note",
        }),
    }, None)

    body = json.loads(response["body"])
    assert response["statusCode"] == 202
    assert body["status"] == "PENDING"
    assert fake_db.saved["status"] == "PENDING"
    assert fake_db.saved["shelter_condition"] == "FAIR"
    assert fake_db.saved["animal_count"] == 2
    assert "192.0.2.10" not in json.dumps(fake_db.saved)


def test_public_community_route_requires_city():
    response = public_api.handler({
        "routeKey": "GET /public/communities",
        "queryStringParameters": {},
    })
    assert response["statusCode"] == 400


def test_public_qr_lookup_omits_private_shelter_data(monkeypatch):
    class FakeDatabase:
        def get_shelter_by_qr(self, token):
            return {
                "shelter_id": "private-shelter-id",
                "community_id": "community-1",
                "shelter_type": "outdoor_shelter",
                "name": "Outdoor shelter",
                "notes": "private notes",
                "lat": 12.9716,
                "lon": 77.5946,
                "status": "ACTIVE",
            }

        def get_public_community(self, community_id):
            return {
                "name": "Street dogs",
                "city": "Bangalore",
            }

        def get_latest_public_score(self, community_id):
            return None

    monkeypatch.setattr(public_api, "_db_override", FakeDatabase())
    response = public_api.handler({
        "routeKey": "GET /public/qr/{token}",
        "pathParameters": {"token": "opaque-token-123456"},
    })
    body = json.loads(response["body"])

    assert response["statusCode"] == 200
    assert body["shelter"]["location"]["approximate"] is True
    assert body["shelter"]["location"]["lat"] != 12.9716
    assert "notes" not in body["shelter"]
    assert "shelterId" not in body["shelter"]
    assert "exactLatitude" not in json.dumps(body)
    assert "maintainerId" not in json.dumps(body)


def test_rate_limit_has_fixed_window_and_retry_after(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_SALT", "test-only-salt")
    store = ratelimit.InMemoryCounterStore()
    only_shelter_limit = (ratelimit.Limit("shelter", 1, 600),)
    ratelimit.check("192.0.2.10", "shelter-1", store, lambda: 1250, only_shelter_limit)

    with pytest.raises(ratelimit.RateLimitExceeded) as error:
        ratelimit.check("192.0.2.10", "shelter-1", store, lambda: 1250, only_shelter_limit)
    assert error.value.retry_after == 550


def test_rate_limit_reads_configured_secret_once_per_check(monkeypatch):
    import boto3

    monkeypatch.delenv("RATE_LIMIT_SALT", raising=False)
    monkeypatch.setenv("RATE_LIMIT_SECRET_ARN", "arn:aws:secretsmanager:region:account:secret:salt")
    calls = []

    class FakeSecretsManager:
        def get_secret_value(self, SecretId):
            calls.append(SecretId)
            return {"SecretString": "local-test-salt"}

    monkeypatch.setattr(
        boto3,
        "client",
        lambda service: FakeSecretsManager(),
    )
    store = ratelimit.InMemoryCounterStore()
    ratelimit.check(
        "192.0.2.10",
        "shelter-1",
        store,
        lambda: 1250,
        (
            ratelimit.Limit("shelter", 3, 600),
            ratelimit.Limit("global", 20, 3600),
        ),
    )

    assert calls == ["arn:aws:secretsmanager:region:account:secret:salt"]
    assert len(store.counts) == 2


def test_public_report_fails_closed_when_rate_limit_secret_is_unavailable(monkeypatch):
    monkeypatch.delenv("RATE_LIMIT_SALT", raising=False)
    monkeypatch.delenv("RATE_LIMIT_SECRET_ARN", raising=False)
    writes = []

    class FakeDatabase:
        def get_shelter_by_qr(self, token):
            return {"shelter_id": "shelter-1", "status": "ACTIVE"}

    class FakeCounterStore:
        def increment(self, *args, **kwargs):
            writes.append((args, kwargs))
            return True

    monkeypatch.setattr(public_api, "_db_override", FakeDatabase())
    monkeypatch.setattr(public_api, "_counter_store_override", FakeCounterStore())
    result = public_api.handler({
        "routeKey": "POST /public/qr/{token}/reports",
        "pathParameters": {"token": "abcdefghijklmnop"},
        "requestContext": {"http": {"sourceIp": "192.0.2.10"}},
        "body": "{}",
    })

    assert result["statusCode"] == 500
    assert json.loads(result["body"])["error"]["code"] == "INTERNAL_ERROR"
    assert writes == []


def test_weather_parser_returns_overnight_forecast():
    raw = {
        "utc_offset_seconds": 0,
        "timezone": "UTC",
        "hourly": {
            "time": ["2026-12-19T18:00", "2026-12-19T21:00", "2026-12-20T08:00"],
            "temperature_2m": [8, 3, 5],
            "precipitation_probability": [10, 70, 20],
        },
        "current": {"temperature_2m": 10},
    }
    result = weather.parse_forecast(
        raw,
        datetime(2026, 12, 19, 18, tzinfo=timezone.utc),
    )
    assert result["overnight_min_c"] == 3
    assert result["overnight_max_precip_probability"] == 70
    assert result["overnight_kind"] == "FORECAST"
    assert result["current_kind"] == "MODEL_CURRENT"


def test_scheduled_refresh_persists_weather_score_and_inspection(monkeypatch):
    now = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
    community = {
        "communityId": "community-1",
        "name": "Street dogs",
        "city": "Bangalore",
        "exactLatitude": 12.9716,
        "exactLongitude": 77.5946,
    }

    class FakeDatabase:
        weather = None
        score = None

        def list_communities(self, city):
            assert city == "Bangalore"
            return [community]

        def put_weather(self, cell, record):
            self.weather = (cell, record)

        def get_weather(self, cell):
            return None

        def list_shelters(self, community_id):
            return [{"shelterId": "shelter-1", "type": "outside"}]

        def get_latest_verified(self, community_id, shelter_id):
            return None

        def get_pending_observations(self, community_id, limit):
            return []

        def put_score(self, community_id, record):
            self.score = (community_id, record)

    class FakeTasks:
        created = []

        def create_inspection_task(self, community_id, date):
            self.created.append((community_id, date))
            return {"taskId": "task-1"}

    fake_db = FakeDatabase()
    fake_tasks = FakeTasks()
    monkeypatch.setenv("REFRESH_CITIES", "Bangalore")
    monkeypatch.setattr(scheduled_refresh, "_db_override", fake_db)
    monkeypatch.setattr(scheduled_refresh, "_tasks_override", fake_tasks)
    monkeypatch.setattr(
        scheduled_refresh,
        "_fetch_override",
        lambda lat, lon, timestamp: {
            "overnight_min_c": 3,
            "overnight_max_precip_probability": 70,
            "fetched_at": timestamp.isoformat(),
            "source": "open-meteo",
        },
    )

    summary = scheduled_refresh.run(now=now)

    assert summary["communities"] == 1
    assert summary["errors"] == 0
    assert fake_db.weather is not None
    assert fake_db.score[1]["priority"] == "HIGH"
    assert fake_tasks.created == [("community-1", "2026-12-19")]


def test_scheduled_refresh_reports_and_skips_community_without_coordinates(monkeypatch):
    class FakeDatabase:
        def list_communities(self, city):
            return [{
                "communityId": "community-no-location",
                "city": city,
                "name": "No coordinates",
            }]

    monkeypatch.setenv("REFRESH_CITIES", "Bangalore")
    monkeypatch.setattr(scheduled_refresh, "_db_override", FakeDatabase())
    result = scheduled_refresh.run(
        now=datetime(2026, 12, 19, 12, tzinfo=timezone.utc),
    )
    assert result["communities"] == 0
    assert result["errors"] == 1
    assert result["weather_cells"] == 0


def test_scheduled_refresh_handler_surfaces_partial_failures(monkeypatch):
    monkeypatch.setattr(
        scheduled_refresh,
        "run",
        lambda event: {"errors": 2},
    )

    with pytest.raises(RuntimeError, match="2 error"):
        scheduled_refresh.handler({}, None)


def test_public_location_is_rounded_and_validated():
    location = geo.public_location(12.9716, 77.5946)
    assert location["approximate"] is True
    assert location["lat"] != 12.9716
    with pytest.raises(ValueError):
        geo.public_location(45, 77)
