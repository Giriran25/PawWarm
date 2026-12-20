
import json
from pathlib import Path

import pytest
import yaml

from src.handlers import app_api
from src.handlers.app_api import handler
from src.handlers.public_api_adapter import handler as public_api_handler


class _CloudFormationLoader(yaml.SafeLoader):
    pass


def _construct_intrinsic(loader, _tag_suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return loader.construct_scalar(node)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    return loader.construct_mapping(node, deep=True)


_CloudFormationLoader.add_multi_constructor("!", _construct_intrinsic)


def create_event(method, path, user_id=None):
    event = {
        "rawPath": path,
        "requestContext": {
            "http": {
                "method": method
            },
            "authorizer": {
                "jwt": {
                    "claims": {}
                }
            }
        }
    }

    if user_id:
        event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"] = user_id

    return event


def test_health_endpoint():
    event = create_event("GET", "/health")

    result = handler(event, None)

    assert result["statusCode"] == 200

    body = json.loads(result["body"])

    assert body["success"] is True
    assert body["data"]["project"] == "PAWWARM"
    assert body["data"]["status"] == "healthy"


def test_protected_endpoint_without_authentication():
    event = create_event("POST", "/communities")

    result = handler(event, None)

    assert result["statusCode"] == 401

    body = json.loads(result["body"])

    assert body["error"]["code"] == "UNAUTHORIZED"


def test_task_history_uses_authenticated_subject(monkeypatch):
    observed = {}
    monkeypatch.setattr(
        app_api.tasks,
        "list_my_tasks",
        lambda volunteer_id, limit: observed.update(
            volunteer_id=volunteer_id,
            limit=limit,
        ) or [{
            "taskId": "owned-task",
            "claimedBy": volunteer_id,
            "confirmedBy": "private-maintainer-id",
            "GSI3PK": f"VOLUNTEER#{volunteer_id}",
            "status": "CLAIMED",
        }],
    )

    result = handler(
        create_event("GET", "/tasks/mine", user_id="volunteer-001"),
        None
    )

    assert result["statusCode"] == 200
    assert observed == {"volunteer_id": "volunteer-001", "limit": 100}
    assert json.loads(result["body"])["data"]["tasks"] == [
        {"taskId": "owned-task", "status": "CLAIMED"}
    ]


def test_task_history_requires_authentication():
    result = handler(create_event("GET", "/tasks/mine"), None)
    assert result["statusCode"] == 401


def test_shelter_listing_requires_community_ownership_and_projects_fields(monkeypatch):
    monkeypatch.setattr(
        app_api.db,
        "get_community",
        lambda community_id: {
            "communityId": community_id,
            "maintainerId": "maintainer-001",
        },
    )
    monkeypatch.setattr(
        app_api.db,
        "list_shelters",
        lambda community_id: [{
            "shelterId": "shelter-001",
            "communityId": community_id,
            "type": "covered_shelter",
            "notes": "Dry bedding needed",
            "createdAt": "2026-12-19T12:00:00+00:00",
            "lastVerifiedAt": None,
            "shelterCondition": None,
            "beddingCondition": None,
            "PK": "COMM#community-001",
            "SK": "SHELTER#shelter-001",
            "exactLatitude": 12.9716,
        }],
    )

    own_response = handler(
        create_event(
            "GET",
            "/communities/community-001/shelters",
            user_id="maintainer-001"
        ),
        None
    )
    own_body = json.loads(own_response["body"])
    assert own_response["statusCode"] == 200
    assert own_body["data"]["shelters"] == [{
        "shelterId": "shelter-001",
        "type": "covered_shelter",
        "notes": "Dry bedding needed",
        "createdAt": "2026-12-19T12:00:00+00:00",
        "lastVerifiedAt": None,
        "shelterCondition": None,
        "beddingCondition": None,
    }]
    assert "exactLatitude" not in json.dumps(own_body)

    other_response = handler(
        create_event(
            "GET",
            "/communities/community-001/shelters",
            user_id="maintainer-002"
        ),
        None
    )
    assert other_response["statusCode"] == 403


def test_shelter_listing_requires_authentication():
    result = handler(
        create_event("GET", "/communities/community-001/shelters"),
        None
    )
    assert result["statusCode"] == 401


def test_qr_listing_returns_only_owner_codes_and_safe_fields(monkeypatch, caplog):
    token = "opaque-token-123456"
    monkeypatch.setattr(
        app_api.db,
        "get_community",
        lambda community_id: {
            "communityId": community_id,
            "maintainerId": "maintainer-001",
        },
    )
    monkeypatch.setattr(
        app_api.db,
        "list_community_qr_tokens",
        lambda community_id: [{
            "qrToken": token,
            "shelterId": "shelter-001",
            "active": True,
            "createdAt": "2026-12-19T12:00:00+00:00",
            "PK": f"QR#{token}",
            "GSI2PK": f"COMMQR#{community_id}",
            "communityId": community_id,
        }],
    )

    result = handler(
        create_event(
            "GET",
            "/communities/community-001/qrs",
            user_id="maintainer-001",
        ),
        None,
    )
    body = json.loads(result["body"])

    assert result["statusCode"] == 200
    assert body["data"]["qrs"] == [{
        "qrToken": token,
        "shelterId": "shelter-001",
        "active": True,
        "createdAt": "2026-12-19T12:00:00+00:00",
    }]
    assert "PK" not in result["body"]
    assert token not in caplog.text

    other_owner = handler(
        create_event(
            "GET",
            "/communities/community-001/qrs",
            user_id="maintainer-002",
        ),
        None,
    )
    assert other_owner["statusCode"] == 403


def test_qr_listing_requires_authentication():
    result = handler(
        create_event("GET", "/communities/community-001/qrs"),
        None,
    )
    assert result["statusCode"] == 401


def test_qr_revocation_succeeds_for_owning_maintainer_without_echoing_token(
    monkeypatch,
):
    observed = {}
    monkeypatch.setattr(
        app_api.db,
        "get_community",
        lambda community_id: {
            "communityId": community_id,
            "maintainerId": "maintainer-001",
        },
    )
    monkeypatch.setattr(
        app_api.db,
        "deactivate_qr_token",
        lambda token, community_id: observed.update(
            token=token,
            community_id=community_id,
        ) or True,
    )
    event = create_event(
        "POST",
        "/communities/community-001/qr/revoke",
        user_id="maintainer-001",
    )
    event["body"] = json.dumps({"qrToken": "opaque-token-123456"})

    result = handler(event, None)

    body = json.loads(result["body"])
    assert result["statusCode"] == 200
    assert body["data"] == {"revoked": True}
    assert observed == {
        "token": "opaque-token-123456",
        "community_id": "community-001",
    }
    assert "opaque-token-123456" not in result["body"]
    assert "PK" not in result["body"]


def test_qr_revocation_requires_authentication():
    event = create_event("POST", "/communities/community-001/qr/revoke")
    event["body"] = json.dumps({"qrToken": "opaque-token-123456"})

    assert handler(event, None)["statusCode"] == 401


def test_other_community_maintainer_cannot_revoke_qr(monkeypatch):
    monkeypatch.setattr(
        app_api.db,
        "get_community",
        lambda community_id: {
            "communityId": community_id,
            "maintainerId": "maintainer-001",
        },
    )
    monkeypatch.setattr(
        app_api.db,
        "deactivate_qr_token",
        lambda *args: pytest.fail("unauthorized caller must not update QR data"),
    )
    event = create_event(
        "POST",
        "/communities/community-001/qr/revoke",
        user_id="maintainer-002",
    )
    event["body"] = json.dumps({"qrToken": "opaque-token-123456"})

    result = handler(event, None)

    assert result["statusCode"] == 403


@pytest.mark.parametrize("community_id", ["community-001", "community-002"])
def test_missing_or_foreign_qr_returns_not_found_without_echoing_token(
    monkeypatch,
    community_id,
):
    monkeypatch.setattr(
        app_api.db,
        "get_community",
        lambda requested_id: {
            "communityId": requested_id,
            "maintainerId": "maintainer-001",
        },
    )
    monkeypatch.setattr(
        app_api.db,
        "deactivate_qr_token",
        lambda token, requested_id: False,
    )
    event = create_event(
        "POST",
        f"/communities/{community_id}/qr/revoke",
        user_id="maintainer-001",
    )
    event["body"] = json.dumps({"qrToken": "opaque-token-123456"})

    result = handler(event, None)

    assert result["statusCode"] == 404
    assert "opaque-token-123456" not in result["body"]


def test_qr_update_iam_permission_is_limited_to_qr_records():
    template_path = Path(__file__).resolve().parents[2] / "infra" / "template.yaml"
    with template_path.open(encoding="utf-8") as template_file:
        template = yaml.load(template_file, Loader=_CloudFormationLoader)

    statements = template["Resources"]["AppApiExecutionRole"]["Properties"][
        "Policies"
    ][0]["PolicyDocument"]["Statement"]
    qr_updates = [
        statement
        for statement in statements
        if statement.get("Action") == ["dynamodb:UpdateItem"]
        and statement.get("Condition", {}).get(
            "ForAllValues:StringLike", {}
        ).get("dynamodb:LeadingKeys") == ["QR#*"]
    ]

    assert len(qr_updates) == 1
    qr_update = qr_updates[0]
    assert qr_update["Resource"] == "PawWarmTable.Arn"

    # Application attributes touched by deactivate_qr_token() plus every table/GSI key attribute.
    assert set(qr_update["Condition"]["ForAllValues:StringEquals"][
        "dynamodb:Attributes"
    ]) == {
        "PK", "SK", "GSI1PK", "GSI1SK", "GSI2PK", "GSI2SK", "GSI3PK", "GSI3SK",
        "communityId", "active",
    }
    assert qr_update["Condition"]["Null"]["dynamodb:LeadingKeys"] == "false"
    assert qr_update["Condition"]["Null"]["dynamodb:Attributes"] == "false"
    assert qr_update["Condition"]["StringEqualsIfExists"][
        "dynamodb:ReturnValues"
    ] == "NONE"


def test_qr_listing_iam_query_is_limited_to_community_qr_index():
    template_path = Path(__file__).resolve().parents[2] / "infra" / "template.yaml"
    with template_path.open(encoding="utf-8") as template_file:
        template = yaml.load(template_file, Loader=_CloudFormationLoader)

    statements = template["Resources"]["AppApiExecutionRole"]["Properties"][
        "Policies"
    ][0]["PolicyDocument"]["Statement"]
    assert any(
        statement.get("Action") == ["dynamodb:Query"]
        and statement.get("Resource")
        == "${PawWarmTable.Arn}/index/GSI2"
        and "COMMQR#*" in statement.get("Condition", {}).get(
            "ForAllValues:StringLike", {}
        ).get("dynamodb:LeadingKeys", [])
        for statement in statements
    )


def test_public_community_iam_read_requires_allowlisted_attributes():
    template_path = Path(__file__).resolve().parents[2] / "infra" / "template.yaml"
    with template_path.open(encoding="utf-8") as template_file:
        template = yaml.load(template_file, Loader=_CloudFormationLoader)

    statements = template["Resources"]["PublicApiExecutionRole"]["Properties"][
        "Policies"
    ][0]["PolicyDocument"]["Statement"]
    public_community_reads = [
        statement
        for statement in statements
        if statement.get("Action") == ["dynamodb:GetItem"]
        and "COMM#*" in statement.get("Condition", {}).get(
            "ForAllValues:StringLike", {}
        ).get("dynamodb:LeadingKeys", [])
        and "publicLatitude" in statement.get("Condition", {}).get(
            "ForAllValues:StringEquals", {}
        ).get("dynamodb:Attributes", [])
    ]

    assert len(public_community_reads) == 1
    condition = public_community_reads[0]["Condition"]
    attributes = condition["ForAllValues:StringEquals"]["dynamodb:Attributes"]
    assert {"name", "city", "publicLatitude", "publicLongitude"} <= set(attributes)
    assert not {"exactLatitude", "exactLongitude", "maintainerId"} & set(attributes)
    assert condition["Null"]["dynamodb:Attributes"] == "false"


def test_transaction_iam_uses_scoped_item_actions():
    template_path = Path(__file__).resolve().parents[2] / "infra" / "template.yaml"
    with template_path.open(encoding="utf-8") as template_file:
        template = yaml.load(template_file, Loader=_CloudFormationLoader)

    roles = {
        role_name: template["Resources"][role_name]["Properties"]["Policies"][0][
            "PolicyDocument"
        ]["Statement"]
        for role_name in (
            "AppApiExecutionRole",
            "PublicApiExecutionRole",
            "ScheduledRefreshExecutionRole",
        )
    }
    all_actions = {
        action
        for statements in roles.values()
        for statement in statements
        for action in (
            statement["Action"]
            if isinstance(statement["Action"], list)
            else [statement["Action"]]
        )
    }

    assert "dynamodb:TransactWriteItems" not in all_actions
    assert "dynamodb:Scan" not in all_actions

    app_shelter_update = next(
        statement
        for statement in roles["AppApiExecutionRole"]
        if statement.get("Action") == ["dynamodb:UpdateItem"]
        and statement.get("Condition", {}).get(
            "ForAllValues:StringLike", {}
        ).get("dynamodb:LeadingKeys") == ["SHELTER#*"]
    )
    assert {
        "trust",
        "status",
        "reviewedBy",
        "reviewedAt",
        "reviewReason",
        "GSI2PK",
        "GSI2SK",
    } <= set(
        app_shelter_update["Condition"]["ForAllValues:StringEquals"][
            "dynamodb:Attributes"
        ]
    )

    scheduled_transaction_actions = {
        statement["Action"][0]
        for statement in roles["ScheduledRefreshExecutionRole"]
        if statement.get("Condition", {}).get(
            "ForAllValues:StringLike", {}
        ).get("dynamodb:LeadingKeys") == ["COMM#*"]
        and statement["Action"][0] in {
            "dynamodb:PutItem",
            "dynamodb:UpdateItem",
        }
    }
    assert scheduled_transaction_actions == {
        "dynamodb:PutItem",
        "dynamodb:UpdateItem",
    }


def test_unknown_route():
    event = create_event(
        "GET",
        "/unknown",
        user_id="test-user-123"
    )

    result = handler(event, None)

    assert result["statusCode"] == 404


def test_protected_endpoint_with_invalid_body():
    event = create_event(
        "POST",
        "/communities",
        user_id="test-user-123"
    )

    event["body"] = "{invalid-json}"

    result = handler(event, None)

    assert result["statusCode"] == 400


def test_complete_rejects_evidence_from_another_task(monkeypatch):
    event = create_event(
        "POST",
        "/tasks/task-001/complete",
        user_id="volunteer-001"
    )
    event["body"] = json.dumps({
        "evidenceKeys": [
            "evidence/task-002/0123456789abcdef0123456789abcdef.jpg"
        ]
    })

    monkeypatch.setattr(
        "src.handlers.app_api.tasks.complete_task",
        lambda *args, **kwargs: pytest.fail(
            "task completion must not run for foreign evidence"
        )
    )

    result = handler(event, None)

    assert result["statusCode"] == 400
    assert json.loads(result["body"])["error"]["code"] == "VALIDATION_ERROR"


def test_complete_rejects_evidence_missing_from_s3(monkeypatch):
    task_id = "task-001"
    evidence_key = (
        "evidence/task-001/0123456789abcdef0123456789abcdef.jpg"
    )
    event = create_event(
        "POST",
        f"/tasks/{task_id}/complete",
        user_id="volunteer-001"
    )
    event["body"] = json.dumps({"evidenceKeys": [evidence_key]})
    monkeypatch.setenv("PHOTO_BUCKET_NAME", "evidence-bucket")

    def reject_missing_object(received_task_id, keys, bucket_name):
        assert received_task_id == task_id
        assert keys == [evidence_key]
        assert bucket_name == "evidence-bucket"
        raise LookupError("Evidence object not found")

    monkeypatch.setattr(
        app_api,
        "validate_evidence_keys",
        reject_missing_object
    )
    monkeypatch.setattr(
        app_api.tasks,
        "complete_task",
        lambda *args, **kwargs: pytest.fail(
            "task completion must not run when evidence is missing"
        )
    )

    result = handler(event, None)

    assert result["statusCode"] == 404
    assert json.loads(result["body"])["error"]["message"] == (
        "Evidence object not found"
    )


def test_upload_presign_requires_task_owner(monkeypatch):
    event = create_event(
        "POST",
        "/uploads/presign",
        user_id="volunteer-001"
    )
    event["body"] = json.dumps({
        "taskId": "task-001",
        "contentType": "image/jpeg",
        "fileSize": 100
    })

    monkeypatch.setattr(
        "src.handlers.app_api.tasks.get_task",
        lambda task_id: {
            "claimedBy": "volunteer-002",
            "status": "IN_PROGRESS",
            "expiresAt": "2099-01-01T00:00:00+00:00"
        }
    )

    result = handler(event, None)

    assert result["statusCode"] == 403
    assert json.loads(result["body"])["error"]["code"] == "FORBIDDEN"


def test_upload_presign_requires_in_progress_task(monkeypatch):
    event = create_event(
        "POST",
        "/uploads/presign",
        user_id="volunteer-001"
    )
    event["body"] = json.dumps({
        "taskId": "task-001",
        "contentType": "image/jpeg",
        "fileSize": 100
    })

    monkeypatch.setattr(
        "src.handlers.app_api.tasks.get_task",
        lambda task_id: {
            "claimedBy": "volunteer-001",
            "status": "CLAIMED",
            "expiresAt": "2099-01-01T00:00:00+00:00"
        }
    )

    result = handler(event, None)

    assert result["statusCode"] == 400
    assert json.loads(result["body"])["error"]["code"] == "VALIDATION_ERROR"


def test_public_api_adapter_routes_to_json_handler():
    result = public_api_handler(
        {
            "routeKey": "GET /public/communities",
            "queryStringParameters": {}
        },
        None
    )

    assert result["statusCode"] == 400
    assert result["headers"]["Content-Type"] == "application/json"
    assert json.loads(result["body"])["error"]["code"] == "VALIDATION_ERROR"


def test_observation_review_uses_authenticated_maintainer(monkeypatch):
    observed = {}
    pending = {
        "PK": "SHELTER#shelter-1",
        "SK": "OBS#2026-12-19T12:00:00+00:00#observation-1",
        "communityId": "community-1",
        "shelterId": "shelter-1",
        "observationId": "observation-1",
        "status": "PENDING",
        "trust": "PENDING",
    }
    monkeypatch.setattr(
        app_api.db,
        "get_community",
        lambda community_id: {
            "communityId": community_id,
            "maintainerId": "maintainer-1",
        },
    )
    monkeypatch.setattr(
        app_api.db,
        "get_pending_observations",
        lambda community_id, limit: [pending],
    )

    def persist(observation):
        observed.update(observation)
        return observation

    monkeypatch.setattr(app_api.db, "review_observation", persist)
    event = create_event(
        "POST",
        "/observations/observation-1/decision",
        user_id="maintainer-1",
    )
    event["body"] = json.dumps({
        "communityId": "community-1",
        "decision": "VERIFIED",
        "reason": "",
    })

    result = handler(event, None)

    assert result["statusCode"] == 200
    assert observed["reviewed_by"] == "maintainer-1"
    assert observed["status"] == "VERIFIED"


def test_observation_rejection_requires_audit_reason(monkeypatch):
    monkeypatch.setattr(
        app_api.db,
        "get_community",
        lambda community_id: {
            "communityId": community_id,
            "maintainerId": "maintainer-1",
        },
    )
    monkeypatch.setattr(
        app_api.db,
        "get_pending_observations",
        lambda community_id, limit: [{
            "observationId": "observation-1",
            "status": "PENDING",
        }],
    )
    event = create_event(
        "POST",
        "/observations/observation-1/decision",
        user_id="maintainer-1",
    )
    event["body"] = json.dumps({
        "communityId": "community-1",
        "decision": "REJECTED",
        "reason": "",
    })

    result = handler(event, None)

    assert result["statusCode"] == 400
    assert json.loads(result["body"])["error"]["code"] == "VALIDATION_ERROR"


def test_valid_evidence_key_shape_and_s3_object(monkeypatch):
    class FakeS3:
        def head_object(self, Bucket, Key):
            assert Bucket == "evidence-bucket"
            assert Key.startswith("evidence/task-001/")

    monkeypatch.setattr(
        "src.handlers.app_api.boto3.client",
        lambda service: FakeS3()
    )

    app_api.validate_evidence_keys(
        "task-001",
        ["evidence/task-001/0123456789abcdef0123456789abcdef.jpg"],
        "evidence-bucket"
    )
