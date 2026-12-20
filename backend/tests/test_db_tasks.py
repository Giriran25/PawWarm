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

# --------------------------------------------------------------------------
# Task updates: ReturnValues="NONE" plus a strongly consistent read-back
# --------------------------------------------------------------------------

TASK_VOLUNTEER = "volunteer-001"
TASK_MAINTAINER = "maintainer-001"
TASK_EVIDENCE = ["evidence/test.jpg"]


class RecordingTable:
    """Delegate to the real (moto) table and record every DynamoDB call."""

    def __init__(self, table):
        self._table = table
        self.calls = []

    def update_item(self, **kwargs):
        self.calls.append(("update_item", kwargs))
        return self._table.update_item(**kwargs)

    def get_item(self, **kwargs):
        self.calls.append(("get_item", kwargs))
        return self._table.get_item(**kwargs)

    def __getattr__(self, name):
        return getattr(self._table, name)


class FailingUpdateTable(RecordingTable):
    """Table whose update_item always fails with the given error code."""

    def __init__(self, table, code):
        super().__init__(table)
        self._code = code

    def update_item(self, **kwargs):
        self.calls.append(("update_item", kwargs))
        raise ClientError(
            {"Error": {"Code": self._code, "Message": "simulated failure"}},
            "UpdateItem"
        )


def _task_at(table, status):
    """Create a task and advance it, using the real table, to `status`."""
    community = create_test_community(table)
    task = tasks.create_task(
        community["communityId"],
        "Inspect shelter",
        table=table
    )

    if status == "OPEN":
        return task

    tasks.claim_task(task["taskId"], TASK_VOLUNTEER, table=table)
    if status == "CLAIMED":
        return task

    tasks.start_task(task["taskId"], TASK_VOLUNTEER, table=table)
    if status == "IN_PROGRESS":
        return task

    tasks.complete_task(
        task["taskId"],
        TASK_VOLUNTEER,
        evidence_keys=TASK_EVIDENCE,
        table=table
    )
    return task


def _task_key(task_id):
    return {"PK": f"TASK#{task_id}", "SK": "META"}


def _expire_task(table, task_id):
    past = (
        datetime.now(timezone.utc) - timedelta(hours=1)
    ).isoformat()
    table.update_item(
        Key=_task_key(task_id),
        UpdateExpression="SET expiresAt = :expiry",
        ExpressionAttributeValues={":expiry": past}
    )


# operation -> (status before, how to run it, status after, ConditionExpression)
TASK_OPERATIONS = {
    "claim": (
        "OPEN",
        lambda task_id, table: tasks.claim_task(
            task_id, TASK_VOLUNTEER, table=table
        ),
        "CLAIMED",
        "#status = :open AND expiresAt > :now",
    ),
    "start": (
        "CLAIMED",
        lambda task_id, table: tasks.start_task(
            task_id, TASK_VOLUNTEER, table=table
        ),
        "IN_PROGRESS",
        "#status = :claimed AND claimedBy = :volunteer "
        "AND expiresAt > :now",
    ),
    "complete": (
        "IN_PROGRESS",
        lambda task_id, table: tasks.complete_task(
            task_id,
            TASK_VOLUNTEER,
            evidence_keys=TASK_EVIDENCE,
            table=table
        ),
        "AWAITING_CONFIRMATION",
        "#status = :in_progress AND claimedBy = :volunteer "
        "AND expiresAt > :now",
    ),
    "confirm": (
        "AWAITING_CONFIRMATION",
        lambda task_id, table: tasks.confirm_task(
            task_id, TASK_MAINTAINER, table=table
        ),
        "COMPLETED",
        "#status = :awaiting AND expiresAt > :now",
    ),
    "release": (
        "CLAIMED",
        lambda task_id, table: tasks.release_task(
            task_id, TASK_VOLUNTEER, table=table
        ),
        "OPEN",
        "#status IN (:claimed, :in_progress) "
        "AND claimedBy = :volunteer AND expiresAt > :now",
    ),
}


def test_get_task_uses_strongly_consistent_read(dynamodb_table):
    task = _task_at(dynamodb_table, "OPEN")
    spy = RecordingTable(dynamodb_table)

    tasks.get_task(task["taskId"], spy)

    assert spy.calls == [(
        "get_item",
        {"Key": _task_key(task["taskId"]), "ConsistentRead": True}
    )]


@pytest.mark.parametrize("operation", list(TASK_OPERATIONS))
def test_task_operation_requests_no_return_values_and_reads_back_consistently(
    dynamodb_table,
    operation
):
    status_before, run, status_after, condition = TASK_OPERATIONS[operation]
    task = _task_at(dynamodb_table, status_before)
    before = tasks.get_task(task["taskId"], dynamodb_table)
    spy = RecordingTable(dynamodb_table)

    result = run(task["taskId"], spy)

    # Exactly one conditional update, asking DynamoDB for nothing back.
    updates = [kw for name, kw in spy.calls if name == "update_item"]
    assert len(updates) == 1
    assert updates[0]["ReturnValues"] == "NONE"
    assert updates[0]["ConditionExpression"] == condition

    # The last call is a strongly consistent read of the task, and every
    # read of the task item is strongly consistent.
    last_name, last_kwargs = spy.calls[-1]
    assert last_name == "get_item"
    assert last_kwargs["Key"] == _task_key(task["taskId"])
    assert last_kwargs["ConsistentRead"] is True
    task_reads = [
        kw for name, kw in spy.calls
        if name == "get_item" and kw["Key"] == _task_key(task["taskId"])
    ]
    assert task_reads
    assert all(kw.get("ConsistentRead") is True for kw in task_reads)

    # The caller still receives the complete stored task, not an empty
    # DynamoDB update response.
    stored = tasks.get_task(task["taskId"], dynamodb_table)
    assert result == stored
    assert result["status"] == status_after
    assert result["version"] == before["version"] + 1
    for field in (
        "taskId", "communityId", "city", "title", "createdAt", "expiresAt"
    ):
        assert result[field] == before[field]


def test_claim_returns_owner_and_task_index_fields(dynamodb_table):
    task = _task_at(dynamodb_table, "OPEN")

    claimed = tasks.claim_task(
        task["taskId"], TASK_VOLUNTEER, table=dynamodb_table
    )

    assert claimed["claimedBy"] == TASK_VOLUNTEER
    assert claimed["GSI3PK"] == f"VOLUNTEER#{TASK_VOLUNTEER}"
    assert "GSI2PK" not in claimed
    assert "GSI2SK" not in claimed


def test_complete_returns_saved_evidence_keys(dynamodb_table):
    task = _task_at(dynamodb_table, "IN_PROGRESS")

    completed = tasks.complete_task(
        task["taskId"],
        TASK_VOLUNTEER,
        evidence_keys=TASK_EVIDENCE,
        table=dynamodb_table
    )

    assert completed["evidenceKeys"] == TASK_EVIDENCE
    assert completed["claimedBy"] == TASK_VOLUNTEER


def test_only_one_volunteer_wins_a_claim(dynamodb_table):
    task = _task_at(dynamodb_table, "OPEN")
    spy = RecordingTable(dynamodb_table)

    winner = tasks.claim_task(task["taskId"], "volunteer-001", table=spy)

    with pytest.raises(tasks.TaskConflict):
        tasks.claim_task(task["taskId"], "volunteer-002", table=spy)

    stored = tasks.get_task(task["taskId"], dynamodb_table)
    assert stored["claimedBy"] == "volunteer-001"
    assert stored["version"] == winner["version"]
    assert stored["GSI3PK"] == "VOLUNTEER#volunteer-001"

    # No read-then-write: the first call is the conditional update itself,
    # and both attempts were conditional writes returning nothing.
    assert spy.calls[0][0] == "update_item"
    updates = [kw for name, kw in spy.calls if name == "update_item"]
    assert len(updates) == 2
    assert all(u["ReturnValues"] == "NONE" for u in updates)
    assert all("ConditionExpression" in u for u in updates)


@pytest.mark.parametrize(
    "operation, status",
    [("start", "CLAIMED"), ("complete", "IN_PROGRESS"), ("release", "CLAIMED")]
)
def test_other_volunteer_cannot_change_someone_elses_task(
    dynamodb_table,
    operation,
    status
):
    task = _task_at(dynamodb_table, status)
    before = tasks.get_task(task["taskId"], dynamodb_table)
    action = {
        "start": tasks.start_task,
        "complete": tasks.complete_task,
        "release": tasks.release_task,
    }[operation]
    extra = {"evidence_keys": TASK_EVIDENCE} if operation == "complete" else {}

    with pytest.raises(tasks.TaskConflict):
        action(task["taskId"], "volunteer-002", table=dynamodb_table, **extra)

    assert tasks.get_task(task["taskId"], dynamodb_table) == before


def test_confirm_requires_maintainer_and_returns_full_task(dynamodb_table):
    task = _task_at(dynamodb_table, "AWAITING_CONFIRMATION")
    spy = RecordingTable(dynamodb_table)

    with pytest.raises(tasks.TaskPermissionError):
        tasks.confirm_task(task["taskId"], "wrong-maintainer", table=spy)

    assert not [name for name, _ in spy.calls if name == "update_item"]

    confirmed = tasks.confirm_task(
        task["taskId"], TASK_MAINTAINER, table=spy
    )

    assert confirmed["status"] == "COMPLETED"
    assert confirmed["confirmedBy"] == TASK_MAINTAINER
    assert confirmed["claimedBy"] == TASK_VOLUNTEER
    assert confirmed["evidenceKeys"] == TASK_EVIDENCE
    assert confirmed["GSI3PK"] == f"VOLUNTEER#{TASK_VOLUNTEER}"


@pytest.mark.parametrize("operation", list(TASK_OPERATIONS))
def test_expired_task_is_rejected_by_every_operation(
    dynamodb_table,
    operation
):
    status_before, run, _, _ = TASK_OPERATIONS[operation]
    task = _task_at(dynamodb_table, status_before)
    _expire_task(dynamodb_table, task["taskId"])
    before = tasks.get_task(task["taskId"], dynamodb_table)

    with pytest.raises(tasks.TaskExpired):
        run(task["taskId"], dynamodb_table)

    assert tasks.get_task(task["taskId"], dynamodb_table) == before


def test_missing_task_still_raises_not_found(dynamodb_table):
    with pytest.raises(tasks.TaskNotFound):
        tasks.claim_task(
            "does-not-exist", TASK_VOLUNTEER, table=dynamodb_table
        )


def test_non_conditional_update_errors_are_not_masked(dynamodb_table):
    task = _task_at(dynamodb_table, "OPEN")
    failing = FailingUpdateTable(
        dynamodb_table, "ProvisionedThroughputExceededException"
    )

    with pytest.raises(ClientError) as error:
        tasks.claim_task(task["taskId"], TASK_VOLUNTEER, table=failing)

    assert (
        error.value.response["Error"]["Code"]
        == "ProvisionedThroughputExceededException"
    )
    # No read-back was attempted and nothing changed.
    assert [name for name, _ in failing.calls] == ["update_item"]
    assert tasks.get_task(task["taskId"], dynamodb_table)["status"] == "OPEN"