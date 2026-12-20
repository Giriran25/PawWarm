"""Backfill GSI3 for retained tasks assigned before volunteer history existed."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone

import boto3
from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError

TASK_STATUSES = {
    "CLAIMED",
    "IN_PROGRESS",
    "AWAITING_CONFIRMATION",
    "COMPLETED",
    "CONFIRMED",
}


def backfill(
    table,
    now: datetime | None = None,
    *,
    dry_run: bool = False,
) -> dict[str, int]:
    """Preview or index retained legacy assignments without overwriting races."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now_iso = now.astimezone(timezone.utc).isoformat()
    counts = {
        "indexed": 0,
        "would_index": 0,
        "skipped": 0,
        "changed_during_run": 0,
    }
    scan_args = {
        "FilterExpression": (
            Attr("PK").begins_with("TASK#")
            & Attr("SK").eq("META")
            & Attr("claimedBy").exists()
            & Attr("GSI3PK").not_exists()
            & Attr("GSI3SK").not_exists()
        ),
        "ProjectionExpression": (
            "PK, SK, claimedBy, #status, updatedAt, createdAt, expiresAt, taskId"
        ),
        "ExpressionAttributeNames": {"#status": "status"},
    }

    while True:
        page = table.scan(**scan_args)
        for task in page.get("Items", []):
            status = task.get("status")
            claimed_by = task.get("claimedBy")
            expires_at = task.get("expiresAt")
            sort_time = task.get("updatedAt") or task.get("createdAt")
            if (
                status not in TASK_STATUSES
                or not claimed_by
                or not isinstance(expires_at, str)
                or expires_at <= now_iso
            ):
                counts["skipped"] += 1
                continue
            if not isinstance(sort_time, str) or not sort_time:
                raise ValueError(
                    f"Assigned task {task.get('taskId', task['PK'])} has no timestamp"
                )
            indexed_status = "COMPLETED" if status == "CONFIRMED" else status
            if dry_run:
                counts["would_index"] += 1
                continue
            try:
                table.update_item(
                    Key={"PK": task["PK"], "SK": task["SK"]},
                    UpdateExpression=(
                        "SET GSI3PK = :pk, GSI3SK = :sk, "
                        "#status = :indexed_status"
                    ),
                    ConditionExpression=(
                        "#status = :status AND claimedBy = :volunteer "
                        "AND expiresAt > :now "
                        "AND attribute_not_exists(GSI3PK) "
                        "AND attribute_not_exists(GSI3SK)"
                    ),
                    ExpressionAttributeNames={"#status": "status"},
                    ExpressionAttributeValues={
                        ":pk": f"VOLUNTEER#{claimed_by}",
                        ":sk": f"{sort_time}#{indexed_status}#{task.get('taskId', '')}",
                        ":status": status,
                        ":indexed_status": indexed_status,
                        ":volunteer": claimed_by,
                        ":now": now_iso,
                    },
                    ReturnValues="NONE",
                )
                counts["indexed"] += 1
            except ClientError as error:
                if error.response.get("Error", {}).get("Code") != (
                    "ConditionalCheckFailedException"
                ):
                    raise
                counts["changed_during_run"] += 1

        last_key = page.get("LastEvaluatedKey")
        if not last_key:
            break
        scan_args["ExclusiveStartKey"] = last_key

    return counts


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Backfill retained legacy volunteer tasks. Defaults to a read-only "
            "preview; pass --apply to write GSI3 attributes."
        )
    )
    parser.add_argument("--table-name", required=True)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="write changes (default is a read-only dry run)",
    )
    args = parser.parse_args()
    table = boto3.resource("dynamodb").Table(args.table_name)
    result = backfill(table, dry_run=not args.apply)
    print({"mode": "apply" if args.apply else "dry-run", **result})


if __name__ == "__main__":
    main()
