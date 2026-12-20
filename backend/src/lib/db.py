"""
PAWWARM - DynamoDB Database Layer

Owner: Member 1

Responsibilities:
1. DynamoDB connection
2. Community operations
3. Shelter operations
4. QR token operations
5. Observation storage
6. Weather storage
7. Winter Attention Score storage
8. Assistance request storage

DynamoDB Table: pawwarm
Region: ap-south-1
"""

from operator import index
import os
import time
import uuid

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import boto3

from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeSerializer

from botocore.exceptions import ClientError


class ObservationConflict(Exception):
    """Raised when an observation was reviewed by another request."""


# ==========================================================
# 1. CONFIGURATION
# ==========================================================

_TABLE = None
_SERIALIZER = TypeSerializer()


def get_table():
    """Return the configured DynamoDB table."""

    global _TABLE

    if _TABLE is not None:
        return _TABLE

    table_name = os.getenv("TABLE_NAME")

    if not table_name:
        raise RuntimeError(
            "TABLE_NAME environment variable is missing"
        )

    region = (
        os.getenv("AWS_REGION")
        or os.getenv("AWS_DEFAULT_REGION")
        or "ap-south-1"
    )

    dynamodb = boto3.resource(
        "dynamodb",
        region_name=region
    )

    _TABLE = dynamodb.Table(table_name)

    return _TABLE


# ==========================================================
# 2. COMMON HELPERS
# ==========================================================

def current_timestamp():
    """Return current UTC timestamp."""

    return datetime.now(timezone.utc).isoformat()


def generate_id():
    """Generate unique identifier."""

    return str(uuid.uuid4())


def ttl_after_days(days=14):
    """Generate Unix timestamp for DynamoDB TTL."""

    return int(time.time() + days * 86400)


def to_dynamodb(value):
    """Convert Python float values to Decimal."""

    if isinstance(value, float):
        return Decimal(str(value))

    if isinstance(value, dict):
        return {
            key: to_dynamodb(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [
            to_dynamodb(item)
            for item in value
        ]

    return value


def from_dynamodb(value):
    """Convert DynamoDB Decimal values to JSON-compatible values."""

    if isinstance(value, Decimal):

        if value % 1 == 0:
            return int(value)

        return float(value)

    if isinstance(value, dict):
        return {
            key: from_dynamodb(item)
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [
            from_dynamodb(item)
            for item in value
        ]

    return value


def serialize_map(data):
    """
    Serialize a dictionary for low-level DynamoDB API calls.
    """

    converted = to_dynamodb(data)

    return {
        key: _SERIALIZER.serialize(value)
        for key, value in converted.items()
    }


def get_priority_index(
    city,
    priority,
    score,
    community_id
):
    """Generate GSI1 attributes."""

    priority_rank = {
        "HIGH": 0,
        "MEDIUM": 1,
        "LOW": 2
    }

    if priority not in priority_rank:
        raise ValueError("Invalid priority")

    score = int(score)

    if not 0 <= score <= 100:
        raise ValueError("Score must be between 0 and 100")

    inverse_score = 100 - score

    return {
        "GSI1PK": f"CITY#{city}",
        "GSI1SK": (
            f"{priority_rank[priority]}#"
            f"{inverse_score:03d}#"
            f"{community_id}"
        )
    }


# ==========================================================
# 3. COMMUNITY OPERATIONS
# ==========================================================

def put_community(data, table=None):
    """Create an animal community."""

    table = table or get_table()

    required_fields = [
        "name",
        "city",
        "maintainerId"
    ]

    for field in required_fields:
        if not data.get(field):
            raise ValueError(
                f"Missing required field: {field}"
            )

    community_id = (
        data.get("communityId") or generate_id()
    )

    city = data["city"]

    score = int(data.get("currentScore", 0))
    priority = data.get("priority", "LOW")

    timestamp = current_timestamp()

    item = {
        "PK": f"COMM#{community_id}",
        "SK": "META",

        "communityId": community_id,
        "name": data["name"],
        "city": city,

        "maintainerId": data["maintainerId"],

        "species": data.get("species", []),

        "estimatedCount": int(
            data.get("estimatedCount", 0)
        ),

        "exactLatitude": data.get("latitude"),
        "exactLongitude": data.get("longitude"),

        "publicLatitude": data.get("publicLatitude"),
        "publicLongitude": data.get("publicLongitude"),

        "currentScore": score,
        "priority": priority,

        "scoreAt": None,
        "createdAt": timestamp
    }

    item.update(
        get_priority_index(
            city,
            priority,
            score,
            community_id
        )
    )

    table.put_item(
        Item=to_dynamodb(item),
        ConditionExpression=(
            "attribute_not_exists(PK) "
            "AND attribute_not_exists(SK)"
        )
    )

    return from_dynamodb(item)


def get_community(community_id, table=None):
    """Retrieve community details."""

    table = table or get_table()

    result = table.get_item(
        Key={
            "PK": f"COMM#{community_id}",
            "SK": "META"
        }
    )

    return from_dynamodb(result.get("Item"))


def get_public_community(community_id, table=None):
    """Retrieve only community fields approved for public responses."""
    table = table or get_table()
    result = table.get_item(
        Key={
            "PK": f"COMM#{community_id}",
            "SK": "META"
        },
        ProjectionExpression=(
            "PK, SK, communityId, #name, #city, "
            "publicLatitude, publicLongitude"
        ),
        ExpressionAttributeNames={
            "#name": "name",
            "#city": "city",
        },
    )
    return from_dynamodb(result.get("Item"))


def list_communities(city, limit=50, table=None):
    """Retrieve communities ordered by priority using GSI1."""

    table = table or get_table()

    result = table.query(
        IndexName="GSI1",

        KeyConditionExpression=(
            Key("GSI1PK").eq(f"CITY#{city}")
        ),

        ScanIndexForward=True,

        Limit=min(max(limit, 1), 100)
    )

    return [
        from_dynamodb(item)
        for item in result.get("Items", [])
    ]


def list_public_communities(city, limit=50, table=None):
    """Query GSI1 with a projection that excludes private community fields."""
    table = table or get_table()
    result = table.query(
        IndexName="GSI1",
        KeyConditionExpression=Key("GSI1PK").eq(f"CITY#{city}"),
        ProjectionExpression=(
            "PK, SK, GSI1PK, GSI1SK, communityId, #name, #city, "
            "species, estimatedCount, publicLatitude, publicLongitude"
        ),
        ExpressionAttributeNames={
            "#name": "name",
            "#city": "city",
        },
        Select="SPECIFIC_ATTRIBUTES",
        ScanIndexForward=True,
        Limit=min(max(limit, 1), 100),
    )
    return [
        from_dynamodb(item)
        for item in result.get("Items", [])
    ]


# ==========================================================
# 4. SHELTER OPERATIONS
# ==========================================================

def put_shelter(
    community_id,
    data,
    table=None
):
    """Register a shelter under an existing community."""

    table = table or get_table()

    community = get_community(
        community_id,
        table
    )

    if not community:
        raise ValueError("Community not found")

    shelter_id = (
        data.get("shelterId") or generate_id()
    )

    item = {
        "PK": f"COMM#{community_id}",
        "SK": f"SHELTER#{shelter_id}",

        "communityId": community_id,
        "shelterId": shelter_id,

        "type": data.get(
            "type",
            "outdoor_shelter"
        ),

        "notes": data.get("notes", ""),

        "lastVerifiedAt": None,
        "latestVerifiedObservationId": None,

        "shelterCondition": None,
        "beddingCondition": None,

        "createdAt": current_timestamp()
    }

    table.put_item(
        Item=to_dynamodb(item),
        ConditionExpression=(
            "attribute_not_exists(PK) "
            "AND attribute_not_exists(SK)"
        )
    )

    return item


def get_shelter(
    community_id,
    shelter_id,
    table=None
):
    """Retrieve shelter information."""

    table = table or get_table()

    result = table.get_item(
        Key={
            "PK": f"COMM#{community_id}",
            "SK": f"SHELTER#{shelter_id}"
        }
    )

    return from_dynamodb(result.get("Item"))


def list_shelters(community_id, table=None):
    """List shelters belonging to a community without scanning the table."""
    table = table or get_table()
    result = table.query(
        KeyConditionExpression=(
            Key("PK").eq(f"COMM#{community_id}")
            & Key("SK").begins_with("SHELTER#")
        )
    )
    return [from_dynamodb(item) for item in result.get("Items", [])]


def get_shelter_by_qr(token, table=None):
    """Resolve an active QR token using public-only shelter/community fields."""
    table = table or get_table()
    qr_record = get_qr_token(token, table)
    if not qr_record:
        return None

    community_id = qr_record["communityId"]
    shelter_result = table.get_item(
        Key={
            "PK": f"COMM#{community_id}",
            "SK": f"SHELTER#{qr_record['shelterId']}",
        },
        ProjectionExpression="PK, SK, shelterId, #type",
        ExpressionAttributeNames={"#type": "type"},
    )
    shelter = from_dynamodb(shelter_result.get("Item"))
    community = get_public_community(community_id, table)
    if not shelter or not community:
        return None

    return {
        **shelter,
        "shelter_id": shelter["shelterId"],
        "community_id": community_id,
        "shelter_type": shelter.get("type"),
        "community_name": community.get("name"),
        "city": community.get("city"),
        "lat": community.get("publicLatitude"),
        "lon": community.get("publicLongitude"),
        "status": "ACTIVE",
    }


def get_latest_verified(
    community_id,
    shelter_id,
    table=None
):
    """Retrieve the latest verified shelter condition."""

    shelter = get_shelter(
        community_id,
        shelter_id,
        table
    )

    if not shelter:
        return None

    return {
        "status": "VERIFIED" if shelter.get("lastVerifiedAt") else None,
        "lastVerifiedAt": shelter.get("lastVerifiedAt"),
        "shelterCondition": shelter.get("shelterCondition"),
        "beddingCondition": shelter.get("beddingCondition"),
        "vulnerable": shelter.get("verifiedVulnerable", []),
        "latestVerifiedObservationId": shelter.get(
            "latestVerifiedObservationId"
        )
    }


# ==========================================================
# 5. QR TOKEN OPERATIONS
# ==========================================================

def put_qr_token(
    token,
    community_id,
    shelter_id,
    table=None
):
    """Store a unique QR token."""

    table = table or get_table()

    if not token:
        raise ValueError("QR token is required")

    item = {
        "PK": f"QR#{token}",
        "SK": "META",

        "communityId": community_id,
        "shelterId": shelter_id,

        "active": True,
        "createdAt": current_timestamp()
    }
    item["GSI2PK"] = f"COMMQR#{community_id}"
    item["GSI2SK"] = f"QR#{item['createdAt']}#{token}"

    table.put_item(
        Item=item,
        ConditionExpression=(
            "attribute_not_exists(PK) "
            "AND attribute_not_exists(SK)"
        )
    )

    return item


def list_community_qr_tokens(community_id, table=None):
    """List active QR tokens indexed to a single community."""
    table = table or get_table()
    query_args = {
        "IndexName": "GSI2",
        "KeyConditionExpression": Key("GSI2PK").eq(f"COMMQR#{community_id}"),
        "ProjectionExpression": (
            "PK, SK, GSI2PK, GSI2SK, communityId, shelterId, active, createdAt"
        ),
        "Select": "SPECIFIC_ATTRIBUTES",
        "ScanIndexForward": False,
    }
    records = []
    while True:
        result = table.query(**query_args)
        for item in result.get("Items", []):
            if (
                item.get("communityId") != community_id
                or item.get("active") is not True
            ):
                continue
            partition_key = item.get("PK", "")
            if not partition_key.startswith("QR#"):
                continue
            records.append({
                "qrToken": partition_key.removeprefix("QR#"),
                "shelterId": item["shelterId"],
                "active": True,
                "createdAt": item.get("createdAt"),
            })
        last_key = result.get("LastEvaluatedKey")
        if not last_key:
            break
        query_args["ExclusiveStartKey"] = last_key
    return records


def get_qr_token(token, table=None):
    """Retrieve an active QR token."""

    table = table or get_table()

    result = table.get_item(
        Key={
            "PK": f"QR#{token}",
            "SK": "META"
        },
        ProjectionExpression="PK, SK, communityId, shelterId, active",
    )

    item = result.get("Item")

    if not item or not item.get("active"):
        return None

    return from_dynamodb(item)


def deactivate_qr_token(token, community_id, table=None):
    """Revoke a token only when it belongs to the supplied community.

    Repeated revocations are successful. Missing and cross-community tokens
    return False without creating or changing an item.
    """

    table = table or get_table()

    try:
        table.update_item(
            Key={
                "PK": f"QR#{token}",
                "SK": "META"
            },
            UpdateExpression="SET active = :false",
            ConditionExpression=(
                "attribute_exists(PK) AND communityId = :community_id"
            ),
            ExpressionAttributeValues={
                ":false": False,
                ":community_id": community_id,
            },
            ReturnValues="NONE",
        )
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == (
            "ConditionalCheckFailedException"
        ):
            return False
        raise
    return True


# ==========================================================
# 6. OBSERVATION OPERATIONS
# ==========================================================

def put_observation(
    observation,
    table=None
):
    """
    Store a new shelter observation.

    Anonymous reports always start as PENDING.
    """

    table = table or get_table()

    community_id = observation.get("communityId", observation.get("community_id"))
    shelter_id = observation.get("shelterId", observation.get("shelter_id"))
    if not community_id or not shelter_id:
        raise ValueError("communityId and shelterId are required")

    shelter_condition = str(
        observation.get("shelterCondition", observation.get("shelter_condition", ""))
    ).upper()
    bedding_condition = str(
        observation.get("beddingCondition", observation.get("bedding_condition", ""))
    ).upper()
    shelter_condition = {"NONE": "MISSING"}.get(shelter_condition, shelter_condition)
    if shelter_condition not in {"GOOD", "FAIR", "DAMAGED", "MISSING"}:
        raise ValueError("Invalid shelter condition")
    if bedding_condition not in {"DRY", "WET", "DAMAGED", "MISSING"}:
        raise ValueError("Invalid bedding condition")

    observation_id = (
        observation.get("observationId")
        or observation.get("observation_id")
        or generate_id()
    )
    timestamp = (
        observation.get("submitted_at")
        or observation.get("createdAt")
        or current_timestamp()
    )
    status = observation.get("status", "PENDING")
    source = observation.get("source", "ANONYMOUS")
    if status != "PENDING" and not (
        status == "VERIFIED"
        and source == "MAINTAINER"
        and observation.get("reviewed_by", observation.get("reviewedBy"))
    ):
        status = "PENDING"

    item = {
        "PK": f"SHELTER#{shelter_id}",
        "SK": f"OBS#{timestamp}#{observation_id}",
        "communityId": community_id,
        "shelterId": shelter_id,
        "observationId": observation_id,
        "trust": status,
        "status": status,
        "source": source,
        "shelterCondition": shelter_condition,
        "beddingCondition": bedding_condition,
        "animalsPresent": observation.get(
            "animalsPresent", observation.get("animals_present")
        ),
        "approxCount": observation.get(
            "approxCount", observation.get("animal_count")
        ),
        "vulnerable": observation.get("vulnerable", []),
        "notes": observation.get("notes", ""),
        "photoKey": observation.get("photoKey", observation.get("photo_key")),
        "ipHash": observation.get("ipHash", observation.get("reporter_hash")),
        "createdAt": timestamp,
        "reviewedBy": observation.get("reviewedBy", observation.get("reviewed_by")),
        "reviewedAt": observation.get("reviewedAt", observation.get("reviewed_at")),
        "reviewReason": observation.get("reviewReason", observation.get("review_reason")),
    }

    if status == "PENDING":
        item["GSI2PK"] = f"PENDOBS#{community_id}"
        item["GSI2SK"] = f"OBS#{timestamp}#{observation_id}"

    item = {
        key: value
        for key, value in item.items()
        if value is not None
    }

    table.put_item(
        Item=to_dynamodb(item),
        ConditionExpression=(
            "attribute_not_exists(PK) "
            "AND attribute_not_exists(SK)"
        ),
        ReturnValues="NONE",
    )

    return from_dynamodb(item)


def review_observation(observation, table=None):
    """Atomically review a pending observation and update verified shelter state."""
    table = table or get_table()
    status = observation.get("status")
    if status not in {"VERIFIED", "REJECTED"}:
        raise ValueError("Review status must be VERIFIED or REJECTED")

    key = {"PK": observation["PK"], "SK": observation["SK"]}
    reviewed_by = observation.get("reviewed_by", observation.get("reviewedBy"))
    reviewed_at = observation.get("reviewed_at", observation.get("reviewedAt"))
    review_reason = observation.get("review_reason", observation.get("reviewReason", ""))
    values = {
        ":status": status,
        ":pending": "PENDING",
        ":reviewed_by": reviewed_by,
        ":reviewed_at": reviewed_at,
        ":reason": review_reason,
    }
    names = {
        "#trust": "trust",
        "#status": "status",
        "#reviewed_by": "reviewedBy",
        "#reviewed_at": "reviewedAt",
        "#reason": "reviewReason",
    }
    update = {
        "Update": {
            "TableName": table.name,
            "Key": key,
            "UpdateExpression": (
                "SET #trust = :status, #status = :status, "
                "#reviewed_by = :reviewed_by, #reviewed_at = :reviewed_at, "
                "#reason = :reason REMOVE GSI2PK, GSI2SK"
            ),
            "ConditionExpression": "#trust = :pending",
            "ExpressionAttributeNames": names,
            "ExpressionAttributeValues": values,
        }
    }
    operations = [update]
    if status == "VERIFIED":
        shelter_key = {
            "PK": f"COMM#{observation['communityId']}",
            "SK": f"SHELTER#{observation['shelterId']}",
        }
        shelter_update = {
            "Update": {
                "TableName": table.name,
                "Key": shelter_key,
                "UpdateExpression": (
                    "SET lastVerifiedAt = :reviewed_at, "
                    "latestVerifiedObservationId = :observation_id, "
                    "shelterCondition = :shelter_condition, "
                    "beddingCondition = :bedding_condition, "
                    "verifiedVulnerable = :vulnerable, "
                    "verifiedAnimalsPresent = :animals_present, "
                    "verifiedApproxCount = :approx_count"
                ),
                "ConditionExpression": "attribute_exists(PK)",
                "ExpressionAttributeValues": {
                    ":reviewed_at": reviewed_at,
                    ":observation_id": observation["observationId"],
                    ":shelter_condition": str(
                        observation.get("shelterCondition", observation.get("shelter_condition"))
                    ).lower().replace("missing", "none"),
                    ":bedding_condition": str(
                        observation.get("beddingCondition", observation.get("bedding_condition"))
                    ).lower(),
                    ":vulnerable": observation.get("vulnerable", []),
                    ":animals_present": observation.get(
                        "animalsPresent", observation.get("animals_present")
                    ),
                    ":approx_count": observation.get(
                        "approxCount", observation.get("animal_count")
                    ),
                },
            }
        }
        operations.append(shelter_update)

    try:
        table.meta.client.transact_write_items(TransactItems=operations)
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code")
        if code in {"ConditionalCheckFailedException", "TransactionCanceledException"}:
            current = table.get_item(
                Key=key,
                ProjectionExpression="PK, SK, #trust",
                ExpressionAttributeNames={
                    "#trust": "trust"
                }
            ).get("Item")
            if not current or current.get("trust") != "PENDING":
                raise ObservationConflict("Observation has already been reviewed") from error
        raise

    result = dict(observation)
    result.update({
        "trust": status,
        "status": status,
        "reviewedBy": reviewed_by,
        "reviewedAt": reviewed_at,
        "reviewReason": review_reason,
    })
    result.pop("GSI2PK", None)
    result.pop("GSI2SK", None)
    return from_dynamodb(result)


def get_pending_observations(
    community_id,
    limit=50,
    table=None
):
    """Retrieve pending observations using GSI2."""

    table = table or get_table()

    result = table.query(
        IndexName="GSI2",

        KeyConditionExpression=(
            Key("GSI2PK").eq(
                f"PENDOBS#{community_id}"
            )
        ),

        ScanIndexForward=False,

        Limit=min(max(limit, 1), 100)
    )

    return [
        from_dynamodb(item)
        for item in result.get("Items", [])
    ]


# ==========================================================
# 7. WEATHER OPERATIONS
# ==========================================================

def put_weather(
    weather_cell,
    weather_data,
    table=None
):
    """Store latest weather and historical forecast."""

    table = table or get_table()

    if not weather_cell:
        raise ValueError("Weather cell is required")

    timestamp = (
        weather_data.get("fetchedAt")
        or weather_data.get("fetched_at")
        or current_timestamp()
    )

    base_item = {
        "PK": f"WX#{weather_cell}",

        "weatherCell": weather_cell,

        "temperatureMin": weather_data.get(
            "temperatureMin",
            weather_data.get("overnight_min_c")
        ),

        "rainProbability": weather_data.get(
            "rainProbability",
            weather_data.get("overnight_max_precip_probability")
        ),

        "fetchedAt": timestamp,

        "source": weather_data.get(
            "source",
            "Open-Meteo"
        ),

        "kind": "forecast",

        "ttl": ttl_after_days(7)
    }
    if weather_data.get("overnight_kind") or weather_data.get("kind"):
        base_item["kind"] = weather_data.get(
            "overnight_kind",
            weather_data.get("kind")
        )
    if weather_data.get("overnight_window_local"):
        base_item["overnightWindowLocal"] = weather_data["overnight_window_local"]
    if weather_data.get("timezone"):
        base_item["timezone"] = weather_data["timezone"]

    history_item = dict(base_item)
    history_item["SK"] = f"FCST#{timestamp}"

    latest_item = dict(base_item)
    latest_item["SK"] = "LATEST"

    # Historical snapshot.
    table.put_item(
        Item=to_dynamodb(history_item)
    )

    # Latest forecast.
    table.put_item(
        Item=to_dynamodb(latest_item)
    )

    return from_dynamodb(latest_item)


def get_weather(weather_cell, table=None):
    """Retrieve latest weather forecast."""

    table = table or get_table()

    result = table.get_item(
        Key={
            "PK": f"WX#{weather_cell}",
            "SK": "LATEST"
        }
    )

    return from_dynamodb(result.get("Item"))


# ==========================================================
# 8. WINTER ATTENTION SCORE OPERATIONS
# ==========================================================

def put_score(
    community_id,
    score_data,
    table=None
):
    """
    Atomically:
    1. Save score history.
    2. Update community score and priority.

    Uses DynamoDB TransactWriteItems.
    """

    table = table or get_table()

    community = get_community(
        community_id,
        table
    )

    if not community:
        raise ValueError("Community not found")

    score = int(score_data["score"])
    priority = score_data["priority"]

    if not 0 <= score <= 100:
        raise ValueError("Score must be between 0 and 100")

    if priority not in {"HIGH", "MEDIUM", "LOW"}:
        raise ValueError("Invalid priority")

    timestamp = current_timestamp()
    city = community["city"]

    # Unique score-history key.
    score_id = generate_id()

    score_sk = (
        f"SCORE#{timestamp}#{score_id}"
    )

    score_item = {
        "PK": f"COMM#{community_id}",
        "SK": score_sk,

        "communityId": community_id,
        "scoreId": score_id,

        "total": score,
        "priority": priority,

        "components": score_data.get(
            "components", {}
        ),

        "reasons": score_data.get(
            "reasons", []
        ),

        "lowConfidence": score_data.get(
            "lowConfidence", False
        ),

        "algorithmVersion": score_data.get(
            "algorithmVersion",
            score_data.get("formula_version", "1.0")
        ),

        "calculatedAt": score_data.get(
            "computed_at",
            score_data.get("scoreAt", timestamp)
        ),

        "ttl": ttl_after_days(14)
    }
    if "low_confidence" in score_data and "lowConfidence" not in score_data:
        score_item["lowConfidence"] = score_data["low_confidence"]
    if score_data.get("weather") is not None:
        score_item["weather"] = score_data["weather"]
    if score_data.get("shelters") is not None:
        score_item["shelters"] = score_data["shelters"]
    if score_data.get("flags") is not None:
        score_item["flags"] = score_data["flags"]

    index_values = get_priority_index(
        city,
        priority,
        score,
        community_id
    )

    client = table.meta.client

    # Low-level DynamoDB transaction.
    transaction_items = [

        {
            "Put": {
                "TableName": table.name,

                "Item": to_dynamodb(score_item)
            }
        },

        {
            "Update": {
                "TableName": table.name,

                "Key": {
                    "PK": f"COMM#{community_id}",
                    "SK": "META"
                },

                "UpdateExpression": (
                    "SET currentScore = :score, "
                    "#priority = :priority, "
                    "scoreAt = :timestamp, "
                    "GSI1PK = :gsi_pk, "
                    "GSI1SK = :gsi_sk"
                ),

                "ExpressionAttributeNames": {
                    "#priority": "priority"
                },

                "ExpressionAttributeValues": to_dynamodb({
                    ":score": score,
                    ":priority": priority,
                    ":timestamp": timestamp,
                    ":gsi_pk": index_values["GSI1PK"],
                    ":gsi_sk": index_values["GSI1SK"]
                })
            }
        }
    ]
    client.transact_write_items(
        TransactItems=transaction_items
    )

    return from_dynamodb(score_item)


def get_score_history(
    community_id,
    limit=20,
    table=None
):
    """Retrieve recent score history."""

    table = table or get_table()

    result = table.query(
        KeyConditionExpression=(
            Key("PK").eq(f"COMM#{community_id}")
            & Key("SK").begins_with("SCORE#")
        ),

        ScanIndexForward=False,

        Limit=min(max(limit, 1), 100)
    )

    return [
        from_dynamodb(item)
        for item in result.get("Items", [])
    ]


def get_latest_score(community_id, table=None):
    """Return a community's latest score-history item, if one exists."""
    history = get_score_history(community_id, limit=1, table=table)
    if not history:
        return None
    item = history[0]
    return {
        **item,
        "score": item.get("total"),
        "communityId": community_id,
    }


def get_latest_public_score(community_id, table=None):
    """Read the latest score using only fields required by public responses."""
    table = table or get_table()
    result = table.query(
        KeyConditionExpression=(
            Key("PK").eq(f"COMM#{community_id}")
            & Key("SK").begins_with("SCORE#")
        ),
        ProjectionExpression=(
            "PK, SK, total, #priority, components, reasons, lowConfidence, "
            "algorithmVersion, calculatedAt, weather"
        ),
        ExpressionAttributeNames={"#priority": "priority"},
        Select="SPECIFIC_ATTRIBUTES",
        ScanIndexForward=False,
        Limit=1,
    )
    items = result.get("Items", [])
    if not items:
        return None
    item = from_dynamodb(items[0])
    return {
        **item,
        "score": item.get("total"),
        "communityId": community_id,
    }


# ==========================================================
# 9. ASSISTANCE REQUEST OPERATIONS
# ==========================================================

def create_request(
    community_id,
    request_type,
    description="",
    expires_in_hours=24,
    table=None
):
    """Create a winter-assistance request."""

    table = table or get_table()

    if not 1 <= expires_in_hours <= 168:
        raise ValueError(
            "Expiry must be between 1 and 168 hours"
        )

    community = get_community(
        community_id,
        table
    )

    if not community:
        raise ValueError("Community not found")

    request_id = generate_id()

    now = datetime.now(timezone.utc)

    expires_at = (
        now + timedelta(hours=expires_in_hours)
    )

    item = {
        "PK": f"COMM#{community_id}",
        "SK": f"REQ#{request_id}",

        "requestId": request_id,
        "communityId": community_id,

        "type": request_type,
        "description": description,

        "status": "OPEN",

        "createdAt": now.isoformat(),
        "expiresAt": expires_at.isoformat(),

        "ttl": int(expires_at.timestamp())
    }

    table.put_item(
        Item=to_dynamodb(item),
        ConditionExpression=(
            "attribute_not_exists(PK) "
            "AND attribute_not_exists(SK)"
        )
    )

    return from_dynamodb(item)


# ==========================================================
# 10. GENERIC DATABASE ACCESS
# ==========================================================

def get_record(
    partition_key,
    sort_key,
    table=None
):
    """Retrieve a record using PK and SK."""

    table = table or get_table()

    result = table.get_item(
        Key={
            "PK": partition_key,
            "SK": sort_key
        }
    )

    return from_dynamodb(result.get("Item"))