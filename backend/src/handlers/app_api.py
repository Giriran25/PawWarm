"""
PAWWARM - Main Application API

Owner: Member 1

Responsibilities:
- Community registration
- Shelter registration
- Observation verification routing
- Winter priority retrieval
- Assistance requests
- Volunteer task management
- Authentication and authorisation checks
"""

import json
import logging
import math
import re
import secrets
import base64
import binascii
import os
import uuid
import boto3
from botocore.exceptions import ClientError
from ..lib import db, observations, tasks, validation


logger = logging.getLogger()
logger.setLevel(logging.INFO)


# ==========================================================
# 1. RESPONSE HELPERS
# ==========================================================

def response(status_code, data=None, message=None, error=None):

    if error:
        body = {
            "success": False,
            "error": error
        }

    else:
        body = {
            "success": True,
            "data": {} if data is None else data
        }

        if message:
            body["message"] = message

    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json"
        },
        "body": json.dumps(body)
    }


# ==========================================================
# 2. REQUEST HELPERS
# ==========================================================

def get_method(event):
    return (
        event.get("requestContext", {})
        .get("http", {})
        .get("method", "GET")
        .upper()
    )


def get_path(event):
    raw_path = event.get("rawPath", "/")
    request_context = event.get("requestContext", {})

    stage = (
        request_context.get("stage")
        if isinstance(request_context, dict)
        else None
    )

    # Remove the API Gateway stage prefix when present.
    # Example: /prod/tasks becomes /tasks.
    if isinstance(stage, str) and stage and stage != "$default":
        stage_prefix = f"/{stage}"

        if raw_path == stage_prefix:
            return "/"

        if raw_path.startswith(stage_prefix + "/"):
            raw_path = raw_path[len(stage_prefix):]

    return raw_path.rstrip("/") or "/"

def get_user_id(event):
    """
    Extract authenticated Cognito user ID.

    Protected routes must be configured with a Cognito JWT
    authorizer in API Gateway.
    """

    request_context = event.get("requestContext", {})
    if not isinstance(request_context, dict):
        return None

    authorizer = request_context.get("authorizer", {})
    jwt = authorizer.get("jwt", {}) if isinstance(authorizer, dict) else {}
    claims = jwt.get("claims", {}) if isinstance(jwt, dict) else {}
    if not isinstance(claims, dict):
        return None

    user_id = claims.get("sub")

    return user_id if isinstance(user_id, str) and user_id.strip() else None


def get_body(event):
    """Safely parse JSON request body."""

    raw_body = event.get("body")

    if not raw_body:
        return {}

    if event.get("isBase64Encoded"):
        try:
            raw_body = base64.b64decode(
                raw_body,
                validate=True
            ).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError, TypeError):
            raise ValueError("Request body must contain valid JSON")

    if isinstance(raw_body, dict):
        return raw_body

    try:
        body = json.loads(raw_body)

    except (json.JSONDecodeError, TypeError):
        raise ValueError("Request body must contain valid JSON")

    if not isinstance(body, dict):
        raise ValueError("JSON request body must be an object")

    return body


def get_query_params(event):
    return event.get("queryStringParameters") or {}


def require_fields(data, fields):

    missing = [
        field for field in fields
        if data.get(field) is None
    ]

    if missing:
        raise ValueError(
            f"Missing required fields: {', '.join(missing)}"
        )


# ==========================================================
# 3. AUTHORISATION HELPERS
# ==========================================================

def get_owned_community(community_id, user_id):

    community = db.get_community(community_id)

    if not community:
        raise LookupError("Community not found")

    if community.get("maintainerId") != user_id:
        raise PermissionError(
            "You are not authorised to manage this community"
        )

    return community


# ==========================================================
# 4. HEALTH CHECK
# ==========================================================

def handle_health():

    return response(
        200,
        {
            "project": "PAWWARM",
            "service": "backend-api",
            "status": "healthy",
            "version": "0.1.0"
        }
    )

# ==========================================================
# S3 PHOTO UPLOAD
# ==========================================================

def create_presigned_upload(event, user_id):
    """
    Generate a secure presigned S3 POST for task evidence.

    Only the volunteer who owns an IN_PROGRESS task
    can upload its completion photograph.
    """

    body = get_body(event)

    require_fields(
        body,
        ["taskId", "contentType", "fileSize"]
    )

    task_id = body["taskId"]
    content_type = body["contentType"]
    file_size = body["fileSize"]

    if not isinstance(task_id, str) or not task_id:
        raise ValueError("Invalid task ID")

    if content_type != "image/jpeg":
        raise ValueError("Only JPEG images are allowed")

    if (
        isinstance(file_size, bool)
        or not isinstance(file_size, int)
        or not 1 <= file_size <= 2 * 1024 * 1024
    ):
        raise ValueError("Image must be between 1 byte and 2 MB")

    # Verify task ownership and status.
    task = tasks.get_task(task_id)

    if task.get("claimedBy") != user_id:
        raise PermissionError(
            "You are not authorised to upload evidence for this task"
        )

    if (
        not task.get("expiresAt")
        or task["expiresAt"] <= db.current_timestamp()
    ):
        raise tasks.TaskExpired("Task has expired")

    if task.get("status") != "IN_PROGRESS":
        raise ValueError(
            "Task must be in progress before uploading evidence"
        )

    bucket_name = os.getenv("PHOTO_BUCKET_NAME")

    if not bucket_name:
        raise RuntimeError("PHOTO_BUCKET_NAME is not configured")

    s3 = boto3.client("s3")

    object_key = (
        f"evidence/{task_id}/{uuid.uuid4().hex}.jpg"
    )

    upload = s3.generate_presigned_post(
        Bucket=bucket_name,
        Key=object_key,

        Fields={
            "Content-Type": "image/jpeg"
        },

        Conditions=[
            ["eq", "$Content-Type", "image/jpeg"],
            ["content-length-range", 1, 2 * 1024 * 1024]
        ],

        ExpiresIn=300
    )

    return response(
        200,
        {
            "uploadUrl": upload["url"],
            "fields": upload["fields"],
            "objectKey": object_key,
            "expiresIn": 300
        },
        "Secure upload URL generated"
    )


def validate_evidence_keys(task_id, evidence_keys, bucket_name):
    """Validate evidence-key shape and verify each object exists in S3."""

    evidence_prefix = f"evidence/{task_id}/"
    if any(
        not isinstance(key, str)
        or not re.fullmatch(
            rf"{re.escape(evidence_prefix)}[a-f0-9]{{32}}\.jpg",
            key
        )
        for key in evidence_keys
    ):
        raise ValueError(
            "Evidence keys must belong to this task's upload path"
        )

    if not bucket_name:
        raise RuntimeError("PHOTO_BUCKET_NAME is not configured")

    s3 = boto3.client("s3")
    for key in evidence_keys:
        try:
            s3.head_object(
                Bucket=bucket_name,
                Key=key
            )
        except ClientError:
            raise LookupError("Evidence object not found")



# ==========================================================
# 5. COMMUNITY OPERATIONS
# ==========================================================

def create_community(event, user_id):

    body = get_body(event)

    require_fields(
        body,
        ["name", "city"]
    )

    if not isinstance(body["name"], str) or not isinstance(body["city"], str):
        raise ValueError("Community name and city must be strings")

    name = body["name"].strip()
    city = body["city"].strip()

    if not name or len(name) > 100:
        raise ValueError("Community name must be 1–100 characters")

    if not city or len(city) > 80:
        raise ValueError("Invalid city name")

    species = body.get("species", ["dog"])

    if (
        not isinstance(species, list)
        or not species
        or len(species) > 5
        or any(
            not isinstance(item, str)
            or item not in {"dog", "cat", "other"}
            for item in species
        )
    ):
        raise ValueError("Invalid species selection")

    count = body.get("estimatedCount", 0)

    if isinstance(count, bool) or not isinstance(count, int) or not 0 <= count <= 50:
        raise ValueError("Estimated count must be between 0 and 50")

    latitude = body.get("latitude")
    longitude = body.get("longitude")

    if latitude is not None or longitude is not None:

        try:
            latitude = float(latitude)
            longitude = float(longitude)

        except (TypeError, ValueError):
            raise ValueError("Invalid coordinates")

        if not math.isfinite(latitude) or not math.isfinite(longitude):
            raise ValueError("Coordinates must be finite numbers")

        if not 6 <= latitude <= 38 or not 68 <= longitude <= 98:
            raise ValueError("Coordinates must be within India")

    community_data = {
        "name": name,
        "city": city,
        "maintainerId": user_id,
        "species": species,
        "estimatedCount": count,
        "latitude": latitude,
        "longitude": longitude,
        "publicLatitude": round(latitude, 2) if latitude is not None else None,
        "publicLongitude": round(longitude, 2) if longitude is not None else None
    }

    community = db.put_community(community_data)

    return response(
        201,
        {
            "community": community
        },
        "Animal community registered successfully"
    )


def get_community_details(community_id, user_id):

    community = get_owned_community(
        community_id,
        user_id
    )

    return response(
        200,
        {
            "community": community
        }
    )


# ==========================================================
# 6. SHELTER AND QR OPERATIONS
# ==========================================================

def create_shelter(event, community_id, user_id):

    get_owned_community(
        community_id,
        user_id
    )

    body = get_body(event)
    shelter_type = body.get("type", "outdoor_shelter")
    notes = body.get("notes", "")

    if not isinstance(shelter_type, str) or not shelter_type.strip():
        raise ValueError("Shelter type must be a non-empty string")

    if not isinstance(notes, str):
        raise ValueError("Shelter notes must be a string")

    shelter = db.put_shelter(
        community_id,
        {
            "type": shelter_type.strip(),
            "notes": notes
        }
    )

    # Generate a secure, unpredictable QR token.
    token = secrets.token_urlsafe(24)

    db.put_qr_token(
        token,
        community_id,
        shelter["shelterId"]
    )

    return response(
        201,
        {
            "shelter": shelter,
            "qrToken": token,
            "scanPath": f"/scan/{token}"
        },
        "Shelter registered and QR token generated"
    )


def list_shelters(community_id, user_id):
    get_owned_community(community_id, user_id)
    permitted_fields = {
        "shelterId",
        "type",
        "notes",
        "createdAt",
        "lastVerifiedAt",
        "shelterCondition",
        "beddingCondition",
    }
    shelters = [
        {
            key: value
            for key, value in shelter.items()
            if key in permitted_fields
        }
        for shelter in db.list_shelters(community_id)
    ]
    return response(200, {"shelters": shelters})


def list_community_qrs(community_id, user_id):
    get_owned_community(community_id, user_id)
    permitted_fields = {"qrToken", "shelterId", "active", "createdAt"}
    qrs = [
        {
            key: value
            for key, value in qr.items()
            if key in permitted_fields
        }
        for qr in db.list_community_qr_tokens(community_id)
    ]
    return response(
        200,
        {"qrs": qrs},
    )


def revoke_community_qr(event, community_id, user_id):
    """Revoke one QR token after validating community ownership."""
    get_owned_community(community_id, user_id)
    body = get_body(event)
    require_fields(body, ["qrToken"])
    token = validation.validate_qr_token(body["qrToken"])
    if not db.deactivate_qr_token(token, community_id):
        return response(
            404,
            error={
                "code": "QR_NOT_FOUND",
                "message": "QR code was not found for this community",
            },
        )
    return response(200, {"revoked": True}, "QR code revoked")


# ==========================================================
# 7. OBSERVATION OPERATIONS
# ==========================================================

def list_observations(community_id, user_id):

    get_owned_community(
        community_id,
        user_id
    )

    observations = db.get_pending_observations(
        community_id
    )

    return response(
        200,
        {
            "observations": observations
        }
    )


def decide_observation(event, observation_id, user_id):

    body = get_body(event)

    require_fields(
        body,
        ["communityId", "decision"]
    )

    community_id = body["communityId"]

    get_owned_community(
        community_id,
        user_id
    )

    pending_items = db.get_pending_observations(
        community_id,
        limit=100
    )

    observation = next(
        (
            item for item in pending_items
            if item.get("observationId") == observation_id
        ),
        None
    )

    if not observation:
        raise LookupError(
            "Pending observation not found"
        )

    updated = observations.review(
        observation,
        body,
        user_id
    )
    result = db.review_observation(updated)

    return response(
        200,
        {
            "observation": result
        },
        "Observation decision processed"
    )


# ==========================================================
# 8. PRIORITY OPERATIONS
# ==========================================================

def get_priority_communities(event):

    params = get_query_params(event)

    city = params.get("city")

    if not isinstance(city, str) or not city.strip():
        raise ValueError("City query parameter is required")

    city = city.strip()
    communities = db.list_communities(city)

    # Never expose exact coordinates publicly.
    public_fields = {
        "communityId",
        "name",
        "city",
        "species",
        "estimatedCount",
        "publicLatitude",
        "publicLongitude",
        "currentScore",
        "priority",
        "scoreAt"
    }

    safe_communities = []

    for community in communities:
        community_id = community.get("communityId")
        score_at = community.get("scoreAt")
        history = db.get_score_history(community_id, limit=1) if community_id and score_at else []
        latest_score = history[0] if history else {}
        item = {
            key: value
            for key, value in community.items()
            if key in public_fields
        }
        has_score = bool(score_at and latest_score)
        item["currentScore"] = community.get("currentScore") if has_score else None
        item["priority"] = community.get("priority") if has_score else None
        item["scoreAt"] = score_at if has_score else None
        item["lowConfidence"] = latest_score.get("lowConfidence", True) if has_score else True
        item["components"] = latest_score.get("components", []) if has_score else []
        item["reasons"] = latest_score.get("reasons", []) if has_score else []
        item["algorithmVersion"] = latest_score.get("algorithmVersion") if has_score else None
        item["weather"] = latest_score.get("weather") if has_score else None

        safe_communities.append(item)

    return response(
        200,
        {
            "communities": safe_communities
        }
    )


def get_community_score(community_id, user_id):

    community = get_owned_community(
        community_id,
        user_id
    )

    history = db.get_score_history(
        community_id,
        limit=1
    )
    latest_score = history[0] if history else {}
    has_score = bool(community.get("scoreAt") and latest_score)

    return response(
        200,
        {
            "communityId": community_id,
            "score": community.get("currentScore") if has_score else None,
            "priority": community.get("priority") if has_score else None,
            "scoreAt": community.get("scoreAt") if has_score else None,
            "lowConfidence": latest_score.get("lowConfidence", True) if has_score else True,
            "components": latest_score.get("components", []) if has_score else [],
            "reasons": latest_score.get("reasons", []) if has_score else [],
            "algorithmVersion": latest_score.get("algorithmVersion") if has_score else None,
            "weather": latest_score.get("weather") if has_score else None,
            "message": "Score summary retrieved"
        }
    )


# ==========================================================
# 9. ASSISTANCE REQUEST OPERATIONS
# ==========================================================

def create_assistance_request(
    event,
    community_id,
    user_id
):

    get_owned_community(
        community_id,
        user_id
    )

    body = get_body(event)

    require_fields(
        body,
        ["type"]
    )

    allowed_types = {
        "BEDDING",
        "SHELTER",
        "REPAIR",
        "VOLUNTEER",
        "OTHER"
    }

    if not isinstance(body["type"], str) or body["type"] not in allowed_types:
        raise ValueError("Invalid assistance request type")

    description = body.get("description", "")

    if not isinstance(description, str) or len(description) > 280:
        raise ValueError("Description must be at most 280 characters")

    expires_in_hours = body.get("expiresInHours", 24)

    if (
        isinstance(expires_in_hours, bool)
        or not isinstance(expires_in_hours, int)
        or not 1 <= expires_in_hours <= 168
    ):
        raise ValueError("Expiry must be between 1 and 168 hours")

    request = db.create_request(
        community_id=community_id,
        request_type=body["type"],
        description=description,
        expires_in_hours=expires_in_hours
    )

    return response(
        201,
        {
            "request": request
        },
        "Assistance request created"
    )


# ==========================================================
# 10. VOLUNTEER TASK OPERATIONS
# ==========================================================

def list_tasks(event):

    params = get_query_params(event)

    city = params.get("city")

    if not isinstance(city, str) or not city.strip():
        raise ValueError("City query parameter is required")

    open_tasks = tasks.list_open_tasks(
        city.strip(),
        limit=50
    )

    return response(
        200,
        {
            "tasks": open_tasks
        }
    )


def list_my_tasks(user_id):
    permitted_fields = {
        "taskId",
        "communityId",
        "city",
        "title",
        "type",
        "description",
        "status",
        "createdAt",
        "updatedAt",
        "expiresAt",
        "claimedAt",
        "startedAt",
        "completedAt",
        "confirmedAt",
    }
    task_items = [
        {
            key: value
            for key, value in task.items()
            if key in permitted_fields
        }
        for task in tasks.list_my_tasks(user_id, limit=100)
    ]
    return response(
        200,
        {"tasks": task_items}
    )


def perform_task_action(event, task_id, action, user_id):

    body = get_body(event)

    if action == "claim":

        result = tasks.claim_task(
            task_id,
            user_id
        )

    elif action == "start":

        result = tasks.start_task(
            task_id,
            user_id
        )

    elif action == "complete":

        evidence_keys = body.get(
            "evidenceKeys", []
        )

        if not isinstance(evidence_keys, list):
            raise ValueError("evidenceKeys must be a list")

        if len(evidence_keys) > 5:
            raise ValueError("Maximum five evidence files allowed")

        evidence_prefix = f"evidence/{task_id}/"
        if any(
            not isinstance(key, str)
            or not re.fullmatch(
                rf"{re.escape(evidence_prefix)}[a-f0-9]{{32}}\.jpg",
                key
            )
            for key in evidence_keys
        ):
            raise ValueError(
                "Evidence keys must belong to this task's upload path"
            )

        if evidence_keys:
            validate_evidence_keys(
                task_id,
                evidence_keys,
                os.environ.get("PHOTO_BUCKET_NAME")
            )

        result = tasks.complete_task(
            task_id,
            user_id,
            evidence_keys=evidence_keys
        )

    elif action == "confirm":

        result = tasks.confirm_task(
            task_id,
            user_id
        )

    elif action == "release":

        result = tasks.release_task(
            task_id,
            user_id
        )

    else:
        return response(
            404,
            error={
                "code": "UNKNOWN_ACTION",
                "message": "Task action not found"
            }
        )

    return response(
        200,
        {
            "task": result
        },
        f"Task {action} successful"
    )


# ==========================================================
# 11. MAIN LAMBDA HANDLER
# ==========================================================

def handler(event, context):

    method = get_method(event)
    path = get_path(event).rstrip("/") or "/"
    if method == "OPTIONS":
        return {
            "statusCode": 204,
            "headers": {},
            "body": ""
        }
    try:

        # Public health endpoint.
        if method == "GET" and path == "/health":
            return handle_health()

        # Every other route requires Cognito authentication.
        user_id = get_user_id(event)

        if not user_id:
            return response(
                401,
                error={
                    "code": "UNAUTHORIZED",
                    "message": "Valid authentication is required"
                }
            )

        # --------------------------------------------------
        # COMMUNITY ROUTES
        # --------------------------------------------------

        if method == "POST" and path == "/communities":
            return create_community(event, user_id)

        match = re.fullmatch(
            r"/communities/([^/]+)/qrs",
            path
        )

        if method == "GET" and match:
            return list_community_qrs(
                match.group(1),
                user_id
            )

        match = re.fullmatch(
            r"/communities/([^/]+)/observations",
            path
        )

        if method == "GET" and match:

            return list_observations(
                match.group(1),
                user_id
            )

        match = re.fullmatch(
            r"/communities/([^/]+)/shelters",
            path
        )

        if method == "GET" and match:
            return list_shelters(
                match.group(1),
                user_id
            )

        if method == "POST" and match:

            return create_shelter(
                event,
                match.group(1),
                user_id
            )

        match = re.fullmatch(
            r"/communities/([^/]+)/qr/revoke",
            path
        )

        if method == "POST" and match:
            return revoke_community_qr(
                event,
                match.group(1),
                user_id
            )

        match = re.fullmatch(
            r"/communities/([^/]+)/requests",
            path
        )

        if method == "POST" and match:

            return create_assistance_request(
                event,
                match.group(1),
                user_id
            )

        match = re.fullmatch(
            r"/communities/([^/]+)/score",
            path
        )

        if method == "GET" and match:

            return get_community_score(
                match.group(1),
                user_id
            )

        match = re.fullmatch(
            r"/communities/([^/]+)",
            path
        )

        if method == "GET" and match:

            return get_community_details(
                match.group(1),
                user_id
            )

        # --------------------------------------------------
        # OBSERVATION DECISION
        # --------------------------------------------------

        match = re.fullmatch(
            r"/observations/([^/]+)/decision",
            path
        )

        if method == "POST" and match:

            return decide_observation(
                event,
                match.group(1),
                user_id
            )

        # --------------------------------------------------
        # PRIORITY ROUTES
        # --------------------------------------------------

        if method == "GET" and path == "/priority":

            return get_priority_communities(event)

        if method == "POST" and path == "/uploads/presign":
            return create_presigned_upload(event, user_id)

        # --------------------------------------------------
        # TASK ROUTES
        # --------------------------------------------------

        if method == "GET" and path == "/tasks/mine":
            return list_my_tasks(user_id)

        if method == "GET" and path == "/tasks":

            return list_tasks(event)

        match = re.fullmatch(
            r"/tasks/([^/]+)/(claim|start|complete|confirm|release)",
            path
        )

        if method == "POST" and match:

            return perform_task_action(
                event,
                match.group(1),
                match.group(2),
                user_id
            )
        request_context = event.get("requestContext") or {}
        http_context = request_context.get("http") or {}

        logger.warning(
            "UNMATCHED API REQUEST: method=%s rawPath=%s normalizedPath=%s stage=%s httpPath=%s routeKey=%s",
            method,
            event.get("rawPath"),
            path,
            request_context.get("stage"),
            http_context.get("path"),
            event.get("routeKey")
        )
        return response(
            404,
            error={
                "code": "NOT_FOUND",
                "message": "API endpoint not found"
            }
        )

    except db.ObservationConflict as error:
        return response(
            409,
            error={
                "code": "OBSERVATION_CONFLICT",
                "message": str(error)
            }
        )

    except observations.ObservationStateError as error:
        return response(
            409,
            error={
                "code": "OBSERVATION_CONFLICT",
                "message": str(error)
            }
        )

    except ValueError as error:

        return response(
            400,
            error={
                "code": "VALIDATION_ERROR",
                "message": str(error)
            }
        )

    except LookupError as error:

        return response(
            404,
            error={
                "code": "NOT_FOUND",
                "message": str(error)
            }
        )

    except PermissionError as error:

        return response(
            403,
            error={
                "code": "FORBIDDEN",
                "message": str(error)
            }
        )

    except tasks.TaskNotFound as error:

        return response(
            404,
            error={
                "code": "TASK_NOT_FOUND",
                "message": str(error)
            }
        )

    except tasks.TaskExpired as error:

        return response(
            410,
            error={
                "code": "TASK_EXPIRED",
                "message": str(error)
            }
        )

    except tasks.TaskConflict as error:

        return response(
            409,
            error={
                "code": "TASK_CONFLICT",
                "message": str(error)
            }
        )

    except tasks.TaskPermissionError as error:

        return response(
            403,
            error={
                "code": "TASK_FORBIDDEN",
                "message": str(error)
            }
        )

    except Exception as error:
        logger.error(
            "PAWWARM API error (%s)",
            type(error).__name__
        )

        return response(
            500,
            error={
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected server error occurred"
            }
        )