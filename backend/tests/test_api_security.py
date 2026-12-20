import json
import pytest

from src.handlers import app_api


def test_community_owner_can_access(monkeypatch):

    community = {
        "communityId": "community-001",
        "maintainerId": "user-001",
        "name": "Street Dogs",
        "city": "Bangalore"
    }

    monkeypatch.setattr(
        app_api.db,
        "get_community",
        lambda community_id: community
    )

    result = app_api.get_owned_community(
        "community-001",
        "user-001"
    )

    assert result["communityId"] == "community-001"


def test_non_owner_cannot_access_community(monkeypatch):

    community = {
        "communityId": "community-001",
        "maintainerId": "user-001"
    }

    monkeypatch.setattr(
        app_api.db,
        "get_community",
        lambda community_id: community
    )

    with pytest.raises(PermissionError):

        app_api.get_owned_community(
            "community-001",
            "user-002"
        )


def test_missing_community_returns_not_found(monkeypatch):

    monkeypatch.setattr(
        app_api.db,
        "get_community",
        lambda community_id: None
    )

    with pytest.raises(LookupError):

        app_api.get_owned_community(
            "unknown-community",
            "user-001"
        )


def test_community_uses_authenticated_user_as_maintainer(monkeypatch):

    captured = {}

    def fake_put_community(data):

        captured.update(data)

        return {
            "communityId": "community-001",
            **data
        }

    monkeypatch.setattr(
        app_api.db,
        "put_community",
        fake_put_community
    )

    event = {
        "body": json.dumps({
            "name": "Street Dogs",
            "city": "Bangalore",
            "maintainerId": "attacker-user"
        })
    }

    app_api.create_community(
        event,
        "authenticated-user"
    )

    assert captured["maintainerId"] == "authenticated-user"


def test_priority_response_hides_private_information(monkeypatch):

    communities = [
        {
            "communityId": "community-001",
            "name": "Street Dogs",
            "city": "Bangalore",
            "exactLatitude": 12.9716,
            "exactLongitude": 77.5946,
            "latitude": 12.9716,
            "longitude": 77.5946,
            "maintainerId": "user-001",
            "maintainerEmail": "private@example.test",
            "publicLatitude": 12.97,
            "publicLongitude": 77.59
        }
    ]

    monkeypatch.setattr(
        app_api.db,
        "list_communities",
        lambda city: communities
    )

    event = {
        "queryStringParameters": {
            "city": "Bangalore"
        }
    }

    result = app_api.get_priority_communities(event)

    body = json.loads(result["body"])

    community = body["data"]["communities"][0]

    assert "exactLatitude" not in community
    assert "exactLongitude" not in community
    assert "latitude" not in community
    assert "longitude" not in community
    assert "maintainerId" not in community
    assert "maintainerEmail" not in community
    assert community["publicLatitude"] == 12.97


def test_score_response_includes_latest_breakdown(monkeypatch):
    monkeypatch.setattr(
        app_api.db,
        "get_community",
        lambda community_id: {
            "communityId": community_id,
            "maintainerId": "user-001",
            "currentScore": 80,
            "priority": "HIGH",
            "scoreAt": "2026-12-19T12:00:00+00:00"
        }
    )
    monkeypatch.setattr(
        app_api.db,
        "get_score_history",
        lambda community_id, limit: [{
            "lowConfidence": True,
            "components": {"coldExposure": 25},
            "reasons": ["Cold weather expected"]
        }]
    )

    result = app_api.get_community_score(
        "community-001",
        "user-001"
    )
    score = json.loads(result["body"])["data"]

    assert score["lowConfidence"] is True
    assert score["components"] == {"coldExposure": 25}
    assert score["reasons"] == ["Cold weather expected"]