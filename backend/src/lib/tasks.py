"""
PAWWARM - Volunteer Task Management

Member 1 owns this module.

Handles task creation, claiming, completion,
confirmation, expiry and release.
"""

import hashlib

from datetime import datetime, timedelta, timezone

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from .db import (
    get_table,
    get_community,
    current_timestamp,
    generate_id,
    from_dynamodb,
)


# --------------------------------------------------
# CUSTOM EXCEPTIONS
# --------------------------------------------------

class TaskError(Exception):
    pass


class TaskNotFound(TaskError):
    pass


class TaskConflict(TaskError):
    pass


class TaskExpired(TaskError):
    pass


class TaskPermissionError(TaskError):
    pass


# --------------------------------------------------
# COMMON HELPERS
# --------------------------------------------------

def _now():
    return datetime.now(timezone.utc)


def _get_task(task_id, table):
    result = table.get_item(
        Key={
            "PK": f"TASK#{task_id}",
            "SK": "META"
        },
        ConsistentRead=True
    )

    return from_dynamodb(result.get("Item"))


def _handle_conditional_error(error, task_id, table):

    code = error.response.get(
        "Error", {}
    ).get("Code")

    if code != "ConditionalCheckFailedException":
        raise error

    task = _get_task(task_id, table)

    if not task:
        raise TaskNotFound("Task not found")

    expires_at = task.get("expiresAt")

    if expires_at and expires_at <= current_timestamp():
        raise TaskExpired("Task has expired")

    raise TaskConflict(
        "Task status changed or another volunteer claimed it"
    )


# --------------------------------------------------
# 1. CREATE TASK
# --------------------------------------------------

def create_task(
    community_id,
    title,
    task_type="GENERAL",
    description="",
    expires_in_hours=12,
    task_id=None,
    table=None
):
    """Create a volunteer task."""

    table = table or get_table()

    if not isinstance(title, str) or not title.strip():
        raise ValueError("Task title must be a non-empty string")

    if not 1 <= expires_in_hours <= 168:
        raise ValueError("Expiry must be between 1 and 168 hours")

    community = get_community(community_id, table)

    if not community:
        raise ValueError("Community not found")

    now = _now()

    expires_at = (
        now + timedelta(hours=expires_in_hours)
    )

    task_id = task_id or generate_id()

    timestamp = now.isoformat()
    expiry = expires_at.isoformat()

    item = {
        "PK": f"TASK#{task_id}",
        "SK": "META",

        "taskId": task_id,
        "communityId": community_id,

        "city": community["city"],

        "title": title.strip(),
        "type": task_type,
        "description": description,

        "status": "OPEN",

        "createdAt": timestamp,
        "expiresAt": expiry,

        "ttl": int(expires_at.timestamp()),

        "version": 1,

        "GSI2PK": f"OPENTASK#{community['city']}",
        "GSI2SK": f"{expiry}#{task_id}"
    }

    table.put_item(
        Item=item,
        ConditionExpression=(
            "attribute_not_exists(PK) AND attribute_not_exists(SK)"
        )
    )

    return item


# --------------------------------------------------
# 2. CREATE AUTOMATIC INSPECTION TASK
# --------------------------------------------------

def create_inspection_task(
    community_id,
    date,
    table=None
):
    """
    Create one inspection task per community per day.

    Deterministic ID prevents duplicate tasks.
    """

    table = table or get_table()

    if not isinstance(date, str):
        raise ValueError("Inspection date must be an ISO YYYY-MM-DD string")

    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Inspection date must be an ISO YYYY-MM-DD string")

    raw_id = (
        f"{community_id}:{date}:inspection"
    )

    task_id = hashlib.sha256(
        raw_id.encode("utf-8")
    ).hexdigest()[:24]

    try:

        return create_task(
            community_id=community_id,
            title="Inspect shelter tonight",
            task_type="INSPECTION",
            description="Check shelter and bedding condition",
            expires_in_hours=12,
            task_id=task_id,
            table=table
        )

    except ClientError as error:

        code = error.response.get(
            "Error", {}
        ).get("Code")

        if code == "ConditionalCheckFailedException":
            existing = _get_task(task_id, table)

            if existing:
                return existing

        raise


# --------------------------------------------------
# 3. GET TASK
# --------------------------------------------------

def get_task(task_id, table=None):

    table = table or get_table()

    task = _get_task(task_id, table)

    if not task:
        raise TaskNotFound("Task not found")

    return task


# --------------------------------------------------
# 4. LIST OPEN TASKS
# --------------------------------------------------

def list_open_tasks(city, limit=50, table=None):
    """Return open, non-expired tasks for a city."""

    table = table or get_table()

    now = current_timestamp()

    result = table.query(
        IndexName="GSI2",

        KeyConditionExpression=(
            Key("GSI2PK").eq(f"OPENTASK#{city}")
            & Key("GSI2SK").gt(now)
        ),

        Limit=min(max(limit, 1), 100),

        ScanIndexForward=True
    )

    return [
        from_dynamodb(item)
        for item in result.get("Items", [])
    ]


def list_my_tasks(volunteer_id, limit=50, table=None):
    """Return only tasks indexed to the authenticated volunteer."""
    if not isinstance(volunteer_id, str) or not volunteer_id.strip():
        raise ValueError("Volunteer ID is required")

    table = table or get_table()
    result_limit = min(max(limit, 1), 100)
    query_args = {
        "IndexName": "GSI3",
        "KeyConditionExpression": Key("GSI3PK").eq(
            f"VOLUNTEER#{volunteer_id}"
        ),
        "ProjectionExpression": "#pk, #sk",
        "ExpressionAttributeNames": {"#pk": "PK", "#sk": "SK"},
        "Limit": result_limit,
        "ScanIndexForward": False,
    }
    owned_tasks = []
    while len(owned_tasks) < result_limit:
        result = table.query(**query_args)
        for key in result.get("Items", []):
            current = table.get_item(
                Key={"PK": key["PK"], "SK": key["SK"]},
                ConsistentRead=True,
            ).get("Item")
            task = from_dynamodb(current)
            if (
                task
                and task.get("claimedBy") == volunteer_id
                and task.get("status") in {
                    "CLAIMED",
                    "IN_PROGRESS",
                    "AWAITING_CONFIRMATION",
                    "COMPLETED",
                }
            ):
                owned_tasks.append(task)
                if len(owned_tasks) == result_limit:
                    break

        last_key = result.get("LastEvaluatedKey")
        if not last_key:
            break
        query_args["ExclusiveStartKey"] = last_key

    return owned_tasks


# --------------------------------------------------
# 5. CLAIM TASK - ATOMIC OPERATION
# --------------------------------------------------

def claim_task(
    task_id,
    volunteer_id,
    table=None
):
    """
    Atomically claim an open task.

    Only one volunteer can successfully claim it.
    """

    table = table or get_table()

    now = current_timestamp()

    try:

        table.update_item(

            Key={
                "PK": f"TASK#{task_id}",
                "SK": "META"
            },

            UpdateExpression=(
                "SET #status = :claimed, "
                "claimedBy = :volunteer, "
                "claimedAt = :now, "
                "updatedAt = :now, "
                "GSI3PK = :volunteer_pk, "
                "GSI3SK = :gsi3_sk, "
                "version = if_not_exists(version, :zero) + :one "
                "REMOVE GSI2PK, GSI2SK"
            ),

            ConditionExpression=(
                "#status = :open AND expiresAt > :now"
            ),

            ExpressionAttributeNames={
                "#status": "status"
            },

            ExpressionAttributeValues={
                ":claimed": "CLAIMED",
                ":open": "OPEN",
                ":volunteer": volunteer_id,
                ":volunteer_pk": f"VOLUNTEER#{volunteer_id}",
                ":gsi3_sk": f"{now}#CLAIMED#{task_id}",
                ":now": now,
                ":zero": 0,
                ":one": 1
            },

            ReturnValues="NONE"
        )

    except ClientError as error:

        _handle_conditional_error(
            error,
            task_id,
            table
        )

    # ReturnValues="NONE" returns no item, so read the updated task back
    # with a strongly consistent read and return the complete task.
    return get_task(task_id, table)


# --------------------------------------------------
# 6. START TASK
# --------------------------------------------------

def start_task(
    task_id,
    volunteer_id,
    table=None
):

    table = table or get_table()

    now = current_timestamp()

    try:

        table.update_item(

            Key={
                "PK": f"TASK#{task_id}",
                "SK": "META"
            },

            UpdateExpression=(
                "SET #status = :in_progress, "
                "startedAt = :now, "
                "updatedAt = :now, "
                "GSI3SK = :gsi3_sk, "
                "version = version + :one"
            ),

            ConditionExpression=(
                "#status = :claimed "
                "AND claimedBy = :volunteer "
                "AND expiresAt > :now"
            ),

            ExpressionAttributeNames={
                "#status": "status"
            },

            ExpressionAttributeValues={
                ":claimed": "CLAIMED",
                ":in_progress": "IN_PROGRESS",
                ":volunteer": volunteer_id,
                ":now": now,
                ":gsi3_sk": f"{now}#IN_PROGRESS#{task_id}",
                ":one": 1
            },

            ReturnValues="NONE"
        )

    except ClientError as error:

        _handle_conditional_error(
            error,
            task_id,
            table
        )

    # ReturnValues="NONE" returns no item, so read the updated task back
    # with a strongly consistent read and return the complete task.
    return get_task(task_id, table)


# --------------------------------------------------
# 7. COMPLETE TASK
# --------------------------------------------------

def complete_task(
    task_id,
    volunteer_id,
    evidence_keys=None,
    table=None
):

    table = table or get_table()

    now = current_timestamp()

    evidence_keys = evidence_keys or []

    try:

        table.update_item(

            Key={
                "PK": f"TASK#{task_id}",
                "SK": "META"
            },

            UpdateExpression=(
                "SET #status = :awaiting, "
                "completedAt = :now, "
                "updatedAt = :now, "
                "evidenceKeys = :evidence, "
                "GSI3SK = :gsi3_sk, "
                "version = version + :one"
            ),

            ConditionExpression=(
                "#status = :in_progress "
                "AND claimedBy = :volunteer "
                "AND expiresAt > :now"
            ),

            ExpressionAttributeNames={
                "#status": "status"
            },

            ExpressionAttributeValues={
                ":awaiting": "AWAITING_CONFIRMATION",
                ":in_progress": "IN_PROGRESS",
                ":volunteer": volunteer_id,
                ":now": now,
                ":evidence": evidence_keys,
                ":gsi3_sk": f"{now}#AWAITING_CONFIRMATION#{task_id}",
                ":one": 1
            },

            ReturnValues="NONE"
        )

    except ClientError as error:

        _handle_conditional_error(
            error,
            task_id,
            table
        )

    # ReturnValues="NONE" returns no item, so read the updated task back
    # with a strongly consistent read and return the complete task.
    return get_task(task_id, table)


# --------------------------------------------------
# 8. CONFIRM TASK
# --------------------------------------------------

def confirm_task(
    task_id,
    maintainer_id,
    table=None
):

    table = table or get_table()

    task = get_task(task_id, table)

    community = get_community(
        task["communityId"],
        table
    )

    if not community or community["maintainerId"] != maintainer_id:
        raise TaskPermissionError(
            "Only the community maintainer can confirm completion"
        )

    now = current_timestamp()

    try:

        table.update_item(

            Key={
                "PK": f"TASK#{task_id}",
                "SK": "META"
            },

            UpdateExpression=(
                "SET #status = :confirmed, "
                "confirmedBy = :maintainer, "
                "confirmedAt = :now, "
                "updatedAt = :now, "
                "GSI3SK = :gsi3_sk, "
                "version = version + :one"
            ),

            ConditionExpression=(
                "#status = :awaiting "
                "AND expiresAt > :now"
            ),

            ExpressionAttributeNames={
                "#status": "status"
            },

            ExpressionAttributeValues={
                ":confirmed": "COMPLETED",
                ":awaiting": "AWAITING_CONFIRMATION",
                ":maintainer": maintainer_id,
                ":now": now,
                ":gsi3_sk": f"{now}#COMPLETED#{task_id}",
                ":one": 1
            },

            ReturnValues="NONE"
        )

    except ClientError as error:

        _handle_conditional_error(
            error,
            task_id,
            table
        )

    # ReturnValues="NONE" returns no item, so read the updated task back
    # with a strongly consistent read and return the complete task.
    return get_task(task_id, table)


# --------------------------------------------------
# 9. RELEASE TASK
# --------------------------------------------------

def release_task(
    task_id,
    volunteer_id,
    table=None
):

    table = table or get_table()

    task = get_task(task_id, table)

    now = current_timestamp()

    if task["expiresAt"] <= now:
        raise TaskExpired("Expired task cannot be released")

    try:

        table.update_item(

            Key={
                "PK": f"TASK#{task_id}",
                "SK": "META"
            },

            UpdateExpression=(
                "SET #status = :open, "
                "updatedAt = :now, "
                "GSI2PK = :gsi_pk, "
                "GSI2SK = :gsi_sk, "
                "version = version + :one "
                "REMOVE GSI3PK, GSI3SK, claimedBy, claimedAt, startedAt"
            ),

            ConditionExpression=(
                "#status IN (:claimed, :in_progress) "
                "AND claimedBy = :volunteer "
                "AND expiresAt > :now"
            ),

            ExpressionAttributeNames={
                "#status": "status"
            },

            ExpressionAttributeValues={
                ":open": "OPEN",
                ":claimed": "CLAIMED",
                ":in_progress": "IN_PROGRESS",
                ":volunteer": volunteer_id,
                ":now": now,
                ":gsi_pk": f"OPENTASK#{task['city']}",
                ":gsi_sk": f"{task['expiresAt']}#{task_id}",
                ":one": 1
            },

            ReturnValues="NONE"
        )

    except ClientError as error:

        _handle_conditional_error(
            error,
            task_id,
            table
        )

    # ReturnValues="NONE" returns no item, so read the updated task back
    # with a strongly consistent read and return the complete task.
    return get_task(task_id, table)