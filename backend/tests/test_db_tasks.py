import pytest
import boto3

from datetime import datetime, timedelta, timezone
from moto import mock_aws
from botocore.exceptions import ClientError

from src.handlers import scheduled_refresh
from src.lib import db, observations, tasks
from scripts.backfill_volunteer_task_index import backfill
from scripts.backfill_community_qr_index import backfill as backfill_qr_index


@pytest.fixture
def dynamodb_table(monkeypatch):

    with mock_aws():

        dynamodb = boto3.resource(
            "dynamodb",
            region_name="ap-south-1"
        )

        table = dynamodb.create_table(
            TableName="pawwarm",

            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"}
            ],

            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
                {"AttributeName": "GSI1PK", "AttributeType": "S"},
                {"AttributeName": "GSI1SK", "AttributeType": "S"},
                {"AttributeName": "GSI2PK", "AttributeType": "S"},
                {"AttributeName": "GSI2SK", "AttributeType": "S"},
                {"AttributeName": "GSI3PK", "AttributeType": "S"},
                {"AttributeName": "GSI3SK", "AttributeType": "S"}
            ],

            GlobalSecondaryIndexes=[
                {
                    "IndexName": "GSI1",
                    "KeySchema": [
                        {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI1SK", "KeyType": "RANGE"}
                    ],
                    "Projection": {"ProjectionType": "ALL"}
                },
                {
                    "IndexName": "GSI2",
                    "KeySchema": [
                        {"AttributeName": "GSI2PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI2SK", "KeyType": "RANGE"}
                    ],
                    "Projection": {"ProjectionType": "ALL"}
                },
                {
                    "IndexName": "GSI3",
                    "KeySchema": [
                        {"AttributeName": "GSI3PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI3SK", "KeyType": "RANGE"}
                    ],
                    "Projection": {"ProjectionType": "ALL"}
                }
            ],

            BillingMode="PAY_PER_REQUEST"
        )

        monkeypatch.setattr(db, "_TABLE", table)
        monkeypatch.setattr(tasks, "get_table", lambda: table)

        yield table

        monkeypatch.setattr(db, "_TABLE", None)


def create_test_community(table, maintainer_id="maintainer-001"):

    return db.put_community(
        {
            "name": "Test Animal Community",
            "city": "Bangalore",
            "maintainerId": maintainer_id,
            "species": ["dog"],
            "estimatedCount": 10,
            "currentScore": 68,
            "priority": "HIGH"
        },
        table=table
    )


def test_community_creation_and_retrieval(dynamodb_table):

    community = create_test_community(dynamodb_table)

    result = db.get_community(
        community["communityId"],
        table=dynamodb_table
    )

    assert result["name"] == "Test Animal Community"
    assert result["city"] == "Bangalore"


def test_community_priority_index(dynamodb_table):

    create_test_community(dynamodb_table)

    communities = db.list_communities(
        "Bangalore",
        table=dynamodb_table
    )

    assert len(communities) == 1
    assert communities[0]["priority"] == "HIGH"


def test_pending_observation(dynamodb_table):

    observation = db.put_observation(
        {
            "communityId": "community-001",
            "shelterId": "shelter-001",
            "shelterCondition": "fair",
            "beddingCondition": "wet",
            "animalsPresent": True
        },
        table=dynamodb_table
    )

    assert observation["trust"] == "PENDING"

    pending = db.get_pending_observations(
        "community-001",
        table=dynamodb_table
    )

    assert len(pending) == 1


def test_weather_storage(dynamodb_table):

    db.put_weather(
        "12.97:77.59",
        {
            "temperatureMin": 5,
            "rainProbability": 30
        },
        table=dynamodb_table
    )

    weather = db.get_weather(
        "12.97:77.59",
        table=dynamodb_table
    )

    assert weather["temperatureMin"] == 5
    assert weather["source"] == "Open-Meteo"


def test_task_creation_and_claim(dynamodb_table):

    community = create_test_community(dynamodb_table)

    task = tasks.create_task(
        community_id=community["communityId"],
        title="Inspect shelter",
        table=dynamodb_table
    )

    created_at = datetime.fromisoformat(task["createdAt"])
    expires_at = datetime.fromisoformat(task["expiresAt"])
    assert created_at.utcoffset() == timedelta(0)
    assert expires_at.utcoffset() == timedelta(0)

    claimed = tasks.claim_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    assert claimed["status"] == "CLAIMED"
    assert claimed["claimedBy"] == "volunteer-001"


def test_double_claim_is_prevented(dynamodb_table):

    community = create_test_community(dynamodb_table)

    task = tasks.create_task(
        community_id=community["communityId"],
        title="Replace wet bedding",
        table=dynamodb_table
    )

    tasks.claim_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    with pytest.raises(tasks.TaskConflict):

        tasks.claim_task(
            task["taskId"],
            "volunteer-002",
            table=dynamodb_table
        )


def test_expired_task_cannot_be_claimed(dynamodb_table):

    community = create_test_community(dynamodb_table)

    task = tasks.create_task(
        community_id=community["communityId"],
        title="Inspect shelter",
        table=dynamodb_table
    )

    past = (
        datetime.now(timezone.utc) - timedelta(hours=1)
    ).isoformat()

    dynamodb_table.update_item(
        Key={
            "PK": f"TASK#{task['taskId']}",
            "SK": "META"
        },
        UpdateExpression="SET expiresAt = :expiry",
        ExpressionAttributeValues={
            ":expiry": past
        }
    )

    with pytest.raises(tasks.TaskExpired):

        tasks.claim_task(
            task["taskId"],
            "volunteer-001",
            table=dynamodb_table
        )


def test_expired_claimed_task_cannot_be_started(dynamodb_table):

    community = create_test_community(dynamodb_table)
    task = tasks.create_task(
        community["communityId"],
        "Inspect shelter",
        table=dynamodb_table
    )

    tasks.claim_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    past = (
        datetime.now(timezone.utc) - timedelta(hours=1)
    ).isoformat()
    dynamodb_table.update_item(
        Key={
            "PK": f"TASK#{task['taskId']}",
            "SK": "META"
        },
        UpdateExpression="SET expiresAt = :expiry",
        ExpressionAttributeValues={
            ":expiry": past
        }
    )

    with pytest.raises(tasks.TaskExpired):
        tasks.start_task(
            task["taskId"],
            "volunteer-001",
            table=dynamodb_table
        )


def test_expired_in_progress_task_cannot_be_completed(dynamodb_table):
    community = create_test_community(dynamodb_table)
    task = tasks.create_task(
        community["communityId"],
        "Inspect shelter",
        table=dynamodb_table
    )
    tasks.claim_task(task["taskId"], "volunteer-001", table=dynamodb_table)
    tasks.start_task(task["taskId"], "volunteer-001", table=dynamodb_table)

    past = (
        datetime.now(timezone.utc) - timedelta(hours=1)
    ).isoformat()
    dynamodb_table.update_item(
        Key={"PK": f"TASK#{task['taskId']}", "SK": "META"},
        UpdateExpression="SET expiresAt = :expiry",
        ExpressionAttributeValues={":expiry": past}
    )

    with pytest.raises(tasks.TaskExpired):
        tasks.complete_task(
            task["taskId"],
            "volunteer-001",
            evidence_keys=[],
            table=dynamodb_table
        )


def test_inspection_task_rejects_invalid_date(dynamodb_table):
    community = create_test_community(dynamodb_table)

    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        tasks.create_inspection_task(
            community["communityId"],
            "19-12-2026",
            table=dynamodb_table
        )


def test_qr_token_revoke(dynamodb_table):
    community = create_test_community(dynamodb_table)
    shelter = db.put_shelter(
        community["communityId"],
        {"type": "outdoor_shelter", "notes": ""},
        table=dynamodb_table
    )

    db.put_qr_token(
        "opaque-token",
        community["communityId"],
        shelter["shelterId"],
        table=dynamodb_table
    )
    assert db.get_qr_token("opaque-token", table=dynamodb_table) is not None

    assert db.deactivate_qr_token(
        "opaque-token",
        community["communityId"],
        table=dynamodb_table,
    ) is True
    assert db.deactivate_qr_token(
        "opaque-token",
        community["communityId"],
        table=dynamodb_table,
    ) is True
    assert db.get_qr_token("opaque-token", table=dynamodb_table) is None
    assert db.get_shelter_by_qr("opaque-token", table=dynamodb_table) is None


def test_qr_revoke_cannot_change_a_token_from_another_community(dynamodb_table):
    owner = create_test_community(dynamodb_table)
    other = create_test_community(
        dynamodb_table,
        maintainer_id="maintainer-002",
    )
    shelter = db.put_shelter(
        owner["communityId"],
        {"type": "outdoor_shelter"},
        table=dynamodb_table,
    )
    db.put_qr_token(
        "opaque-token",
        owner["communityId"],
        shelter["shelterId"],
        table=dynamodb_table,
    )

    assert db.deactivate_qr_token(
        "opaque-token",
        other["communityId"],
        table=dynamodb_table,
    ) is False
    assert db.get_qr_token("opaque-token", table=dynamodb_table) is not None


def test_community_qr_listing_uses_gsi_and_returns_active_codes_only(
    dynamodb_table,
):
    db.put_qr_token(
        "community-one-token",
        "community-one",
        "shelter-one",
        table=dynamodb_table,
    )
    db.put_qr_token(
        "community-two-token",
        "community-two",
        "shelter-two",
        table=dynamodb_table,
    )
    db.put_qr_token(
        "revoked-token",
        "community-one",
        "shelter-three",
        table=dynamodb_table,
    )
    db.deactivate_qr_token(
        "revoked-token",
        "community-one",
        table=dynamodb_table,
    )

    qrs = db.list_community_qr_tokens(
        "community-one",
        table=dynamodb_table,
    )

    assert [item["qrToken"] for item in qrs] == ["community-one-token"]
    assert qrs[0]["active"] is True
    assert "PK" not in qrs[0]
    assert "GSI2PK" not in qrs[0]


def test_qr_index_backfill_previews_and_indexes_only_active_legacy_qrs(
    dynamodb_table,
):
    dynamodb_table.put_item(Item={
        "PK": "QR#legacy-active-token",
        "SK": "META",
        "communityId": "legacy-community",
        "shelterId": "legacy-shelter",
        "active": True,
        "createdAt": "2026-12-19T12:00:00+00:00",
    })
    dynamodb_table.put_item(Item={
        "PK": "QR#legacy-revoked-token",
        "SK": "META",
        "communityId": "legacy-community",
        "shelterId": "legacy-shelter",
        "active": False,
        "createdAt": "2026-12-19T12:00:00+00:00",
    })
    dynamodb_table.put_item(Item={
        "PK": "TASK#unrelated",
        "SK": "META",
        "active": True,
    })

    preview = backfill_qr_index(dynamodb_table)
    assert preview["would_index"] == 1
    assert "GSI2PK" not in dynamodb_table.get_item(
        Key={"PK": "QR#legacy-active-token", "SK": "META"}
    )["Item"]

    applied = backfill_qr_index(dynamodb_table, dry_run=False)
    assert applied["indexed"] == 1
    repeated = backfill_qr_index(dynamodb_table, dry_run=False)
    assert repeated["indexed"] == 0
    assert repeated["would_index"] == 0
    assert [
        item["qrToken"]
        for item in db.list_community_qr_tokens(
            "legacy-community",
            table=dynamodb_table,
        )
    ] == ["legacy-active-token"]


def test_shelter_listing_and_qr_resolution(dynamodb_table):
    community = create_test_community(dynamodb_table)
    shelter = db.put_shelter(
        community["communityId"],
        {"type": "outdoor_shelter", "notes": "maintainer-only"},
        table=dynamodb_table
    )
    db.put_qr_token(
        "opaque-token",
        community["communityId"],
        shelter["shelterId"],
        table=dynamodb_table
    )

    shelters = db.list_shelters(community["communityId"], table=dynamodb_table)
    resolved = db.get_shelter_by_qr("opaque-token", table=dynamodb_table)

    assert [item["shelterId"] for item in shelters] == [shelter["shelterId"]]
    assert resolved["community_id"] == community["communityId"]
    assert resolved["shelter_id"] == shelter["shelterId"]
    assert resolved["status"] == "ACTIVE"


def test_inspection_task_is_idempotent(dynamodb_table):

    community = create_test_community(dynamodb_table)

    date = "2026-12-19"

    first = tasks.create_inspection_task(
        community["communityId"],
        date,
        table=dynamodb_table
    )

    second = tasks.create_inspection_task(
        community["communityId"],
        date,
        table=dynamodb_table
    )

    assert first["taskId"] == second["taskId"]
    assert len([
        item for item in tasks.list_open_tasks(
            "Bangalore",
            table=dynamodb_table
        )
        if item["taskId"] == first["taskId"]
    ]) == 1


def test_scheduled_refresh_retries_do_not_duplicate_daily_inspection_task(
    monkeypatch,
    dynamodb_table,
):
    community = db.put_community(
        {
            "name": "Cold weather group",
            "city": "Bangalore",
            "maintainerId": "maintainer-001",
            "species": ["dog"],
            "estimatedCount": 10,
            "latitude": 12.9716,
            "longitude": 77.5946,
        },
        table=dynamodb_table,
    )
    db.put_shelter(
        community["communityId"],
        {"type": "outdoor_shelter"},
        table=dynamodb_table,
    )
    monkeypatch.setenv("REFRESH_CITIES", "Bangalore")
    monkeypatch.setattr(scheduled_refresh, "_db_override", None)
    monkeypatch.setattr(scheduled_refresh, "_tasks_override", tasks)
    monkeypatch.setattr(
        scheduled_refresh,
        "_fetch_override",
        lambda lat, lon, timestamp: {
            "overnight_min_c": 3,
            "overnight_max_precip_probability": 70,
            "fetched_at": timestamp.isoformat(),
            "source": "test",
        },
    )
    first_run = scheduled_refresh.run(
        now=datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
    )
    second_run = scheduled_refresh.run(
        now=datetime(2026, 12, 19, 15, tzinfo=timezone.utc)
    )

    assert first_run["errors"] == 0
    assert second_run["errors"] == 0
    inspection_tasks = [
        item for item in tasks.list_open_tasks(
            "Bangalore",
            table=dynamodb_table
        )
        if item["type"] == "INSPECTION"
        and item["communityId"] == community["communityId"]
    ]
    assert len(inspection_tasks) == 1


def test_complete_task_lifecycle(dynamodb_table):
    """Test claim -> start -> complete -> confirm."""

    community = create_test_community(dynamodb_table)

    task = tasks.create_task(
        community_id=community["communityId"],
        title="Replace wet bedding",
        table=dynamodb_table
    )

    claimed = tasks.claim_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    assert claimed["status"] == "CLAIMED"

    started = tasks.start_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    assert started["status"] == "IN_PROGRESS"

    completed = tasks.complete_task(
        task["taskId"],
        "volunteer-001",
        evidence_keys=["evidence/test.jpg"],
        table=dynamodb_table
    )

    assert completed["status"] == "AWAITING_CONFIRMATION"

    confirmed = tasks.confirm_task(
        task["taskId"],
        "maintainer-001",
        table=dynamodb_table
    )

    assert confirmed["status"] == "COMPLETED"
    assert confirmed["GSI3PK"] == "VOLUNTEER#volunteer-001"


def test_volunteer_task_history_is_scoped_to_claiming_volunteer(dynamodb_table):
    community = create_test_community(dynamodb_table)

    def create_and_claim(volunteer_id, title):
        task = tasks.create_task(
            community["communityId"],
            title,
            table=dynamodb_table
        )
        tasks.claim_task(
            task["taskId"],
            volunteer_id,
            table=dynamodb_table
        )
        return task["taskId"]

    claimed_id = create_and_claim("volunteer-001", "Claimed task")
    in_progress_id = create_and_claim("volunteer-001", "In progress task")
    tasks.start_task(in_progress_id, "volunteer-001", table=dynamodb_table)
    awaiting_id = create_and_claim("volunteer-001", "Awaiting task")
    tasks.start_task(awaiting_id, "volunteer-001", table=dynamodb_table)
    tasks.complete_task(awaiting_id, "volunteer-001", table=dynamodb_table)
    completed_id = create_and_claim("volunteer-001", "Completed task")
    tasks.start_task(completed_id, "volunteer-001", table=dynamodb_table)
    tasks.complete_task(completed_id, "volunteer-001", table=dynamodb_table)
    tasks.confirm_task(completed_id, "maintainer-001", table=dynamodb_table)
    other_volunteer_id = create_and_claim("volunteer-002", "Private task")

    result = tasks.list_my_tasks(
        "volunteer-001",
        table=dynamodb_table
    )

    assert {task["taskId"] for task in result} == {
        claimed_id,
        in_progress_id,
        awaiting_id,
        completed_id,
    }
    assert {task["status"] for task in result} == {
        "CLAIMED",
        "IN_PROGRESS",
        "AWAITING_CONFIRMATION",
        "COMPLETED",
    }
    assert other_volunteer_id not in {task["taskId"] for task in result}


def test_task_history_rechecks_current_owner_after_stale_index_result(
    dynamodb_table,
):
    community = create_test_community(dynamodb_table)
    task = tasks.create_task(
        community["communityId"],
        "Reassigned task",
        table=dynamodb_table,
    )
    tasks.claim_task(
        task["taskId"],
        "volunteer-002",
        table=dynamodb_table,
    )

    class StaleIndex:
        def query(self, **kwargs):
            return {"Items": [{
                "PK": f"TASK#{task['taskId']}",
                "SK": "META",
            }]}

        def get_item(self, **kwargs):
            return dynamodb_table.get_item(**kwargs)

    assert tasks.list_my_tasks(
        "volunteer-001",
        table=StaleIndex(),
    ) == []


def test_backfill_indexes_legacy_assigned_tasks_without_expired_tasks(dynamodb_table):
    community = create_test_community(dynamodb_table)
    active = tasks.create_task(
        community["communityId"],
        "Legacy active task",
        table=dynamodb_table
    )
    tasks.claim_task(
        active["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )
    dynamodb_table.update_item(
        Key={"PK": f"TASK#{active['taskId']}", "SK": "META"},
        UpdateExpression="REMOVE GSI3PK, GSI3SK",
    )
    completed = tasks.create_task(
        community["communityId"],
        "Legacy completed task",
        table=dynamodb_table
    )
    tasks.claim_task(
        completed["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )
    dynamodb_table.update_item(
        Key={"PK": f"TASK#{completed['taskId']}", "SK": "META"},
        UpdateExpression="SET #status = :old_status REMOVE GSI3PK, GSI3SK",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={":old_status": "CONFIRMED"},
    )
    expired = tasks.create_task(
        community["communityId"],
        "Legacy expired task",
        table=dynamodb_table
    )
    tasks.claim_task(
        expired["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )
    dynamodb_table.update_item(
        Key={"PK": f"TASK#{expired['taskId']}", "SK": "META"},
        UpdateExpression="SET expiresAt = :past REMOVE GSI3PK, GSI3SK",
        ExpressionAttributeValues={
            ":past": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        },
    )

    counts = backfill(dynamodb_table, datetime.now(timezone.utc))

    assert counts == {
        "indexed": 2,
        "would_index": 0,
        "skipped": 1,
        "changed_during_run": 0,
    }
    indexed = tasks.list_my_tasks("volunteer-001", table=dynamodb_table)
    assert {item["taskId"] for item in indexed} == {
        active["taskId"],
        completed["taskId"],
    }
    assert tasks.get_task(completed["taskId"], table=dynamodb_table)["status"] == (
        "COMPLETED"
    )


def test_backfill_defaults_to_read_only_preview_and_is_idempotent(dynamodb_table):
    community = create_test_community(dynamodb_table)
    task = tasks.create_task(
        community["communityId"],
        "Legacy active task",
        table=dynamodb_table,
    )
    tasks.claim_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table,
    )
    dynamodb_table.update_item(
        Key={"PK": f"TASK#{task['taskId']}", "SK": "META"},
        UpdateExpression="REMOVE GSI3PK, GSI3SK",
    )
    now = datetime.now(timezone.utc)

    preview = backfill(dynamodb_table, now, dry_run=True)
    assert preview == {
        "indexed": 0,
        "would_index": 1,
        "skipped": 0,
        "changed_during_run": 0,
    }
    assert "GSI3PK" not in tasks.get_task(task["taskId"], table=dynamodb_table)

    applied = backfill(dynamodb_table, now)
    assert applied["indexed"] == 1
    assert applied["would_index"] == 0
    repeated = backfill(dynamodb_table, now)
    assert repeated == {
        "indexed": 0,
        "would_index": 0,
        "skipped": 0,
        "changed_during_run": 0,
    }


def test_another_volunteer_cannot_start_task(dynamodb_table):
    community = create_test_community(dynamodb_table)

    task = tasks.create_task(
        community["communityId"],
        "Inspect shelter",
        table=dynamodb_table
    )

    tasks.claim_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    with pytest.raises(tasks.TaskConflict):
        tasks.start_task(
            task["taskId"],
            "volunteer-002",
            table=dynamodb_table
        )


def test_another_volunteer_cannot_complete_task(dynamodb_table):
    community = create_test_community(dynamodb_table)

    task = tasks.create_task(
        community["communityId"],
        "Inspect shelter",
        table=dynamodb_table
    )

    tasks.claim_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    tasks.start_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    with pytest.raises(tasks.TaskConflict):
        tasks.complete_task(
            task["taskId"],
            "volunteer-002",
            table=dynamodb_table
        )


def test_only_maintainer_can_confirm_task(dynamodb_table):
    community = create_test_community(dynamodb_table)

    task = tasks.create_task(
        community["communityId"],
        "Inspect shelter",
        table=dynamodb_table
    )

    tasks.claim_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    tasks.start_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    tasks.complete_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    with pytest.raises(tasks.TaskPermissionError):
        tasks.confirm_task(
            task["taskId"],
            "wrong-maintainer",
            table=dynamodb_table
        )


def test_volunteer_can_release_own_task(dynamodb_table):
    community = create_test_community(dynamodb_table)

    task = tasks.create_task(
        community["communityId"],
        "Inspect shelter",
        table=dynamodb_table
    )

    tasks.claim_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    released = tasks.release_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    assert released["status"] == "OPEN"
    assert "claimedBy" not in released
    assert released["GSI2PK"] == "OPENTASK#Bangalore"
    assert released["GSI2SK"].startswith(task["expiresAt"])
    assert "GSI3PK" not in released
    assert "GSI3SK" not in released
    assert task["taskId"] not in {
        item["taskId"]
        for item in tasks.list_my_tasks(
            "volunteer-001",
            table=dynamodb_table
        )
    }

    # Confirm task is available in the open-task index.
    open_tasks = tasks.list_open_tasks(
        "Bangalore",
        table=dynamodb_table
    )

    assert any(
        item["taskId"] == task["taskId"]
        for item in open_tasks
    )


def test_volunteer_can_release_own_in_progress_task(dynamodb_table):
    community = create_test_community(dynamodb_table)
    task = tasks.create_task(
        community["communityId"],
        "Inspect shelter",
        table=dynamodb_table
    )

    tasks.claim_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )
    tasks.start_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    released = tasks.release_task(
        task["taskId"],
        "volunteer-001",
        table=dynamodb_table
    )

    assert released["status"] == "OPEN"
    assert "startedAt" not in released
    assert released["GSI2PK"] == "OPENTASK#Bangalore"


def test_score_updates_history_and_priority(dynamodb_table):

    community = create_test_community(dynamodb_table)

    result = db.put_score(
        community["communityId"],
        {
            "score": 80,
            "priority": "HIGH",
            "components": {
                "coldExposure": 25
            },
            "reasons": [
                "Cold weather expected"
            ]
        },
        table=dynamodb_table
    )

    assert result["total"] == 80

    history = db.get_score_history(
        community["communityId"],
        table=dynamodb_table
    )
    latest = db.get_latest_score(
        community["communityId"],
        table=dynamodb_table
    )

    assert len(history) == 1
    assert history[0]["total"] == 80
    assert history[0]["components"] == {"coldExposure": 25}
    assert latest["score"] == 80
    assert latest["priority"] == "HIGH"

    updated = db.get_community(
        community["communityId"],
        table=dynamodb_table
    )

    assert updated["currentScore"] == 80
    assert updated["priority"] == "HIGH"
    assert updated["scoreAt"] == history[0]["calculatedAt"]
    assert updated["GSI1PK"] == "CITY#Bangalore"
    assert updated["GSI1SK"] == "0#020#" + community["communityId"]


def test_score_transaction_error_propagates(monkeypatch, dynamodb_table):
    community = create_test_community(dynamodb_table)

    def fail_transaction(**kwargs):
        raise ClientError(
            {
                "Error": {
                    "Code": "InternalServerError",
                    "Message": "Transaction failed"
                }
            },
            "TransactWriteItems"
        )

    monkeypatch.setattr(
        dynamodb_table.meta.client,
        "transact_write_items",
        fail_transaction
    )

    with pytest.raises(ClientError, match="InternalServerError"):
        db.put_score(
            community["communityId"],
            {
                "score": 80,
                "priority": "HIGH",
                "components": {}
            },
            table=dynamodb_table
        )


def test_observation_review_updates_shelter_atomically(dynamodb_table):
    community = create_test_community(dynamodb_table)
    shelter = db.put_shelter(
        community["communityId"],
        {"type": "outdoor_shelter"},
        table=dynamodb_table
    )
    pending = db.put_observation(
        {
            "communityId": community["communityId"],
            "shelterId": shelter["shelterId"],
            "shelterCondition": "FAIR",
            "beddingCondition": "WET",
            "animalsPresent": "YES",
            "animal_count": 2,
            "status": "PENDING",
        },
        table=dynamodb_table
    )
    assert len(db.get_pending_observations(community["communityId"], table=dynamodb_table)) == 1

    updated = observations.review(
        pending,
        {"decision": "VERIFIED", "reason": ""},
        "maintainer-001",
        now=datetime(2026, 12, 19, 12, tzinfo=timezone.utc),
    )
    reviewed = db.review_observation(updated, table=dynamodb_table)

    assert reviewed["status"] == "VERIFIED"
    assert reviewed["reviewedBy"] == "maintainer-001"
    assert db.get_pending_observations(community["communityId"], table=dynamodb_table) == []
    summary = db.get_latest_verified(
        community["communityId"],
        shelter["shelterId"],
        table=dynamodb_table
    )
    assert summary["status"] == "VERIFIED"
    assert summary["shelterCondition"] == "fair"
    assert summary["beddingCondition"] == "wet"
    assert summary["lastVerifiedAt"] == "2026-12-19T12:00:00+00:00"

    with pytest.raises(db.ObservationConflict):
        db.review_observation(updated, table=dynamodb_table)