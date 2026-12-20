"""Backfill active QR records into the existing community QR GSI2 partition."""
from __future__ import annotations

import argparse

import boto3
from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError


def backfill(table, *, dry_run: bool = True) -> dict[str, int]:
    """Preview or index active legacy QR records without overwriting races."""
    counts = {
        "indexed": 0,
        "would_index": 0,
        "skipped": 0,
        "changed_during_run": 0,
    }
    scan_args = {
        "FilterExpression": (
            Attr("PK").begins_with("QR#")
            & Attr("SK").eq("META")
            & Attr("active").eq(True)
            & Attr("GSI2PK").not_exists()
            & Attr("GSI2SK").not_exists()
        ),
        "ProjectionExpression": "PK, SK, communityId, shelterId, active, createdAt",
    }

    while True:
        page = table.scan(**scan_args)
        for item in page.get("Items", []):
            token = item.get("PK", "")
            community_id = item.get("communityId")
            shelter_id = item.get("shelterId")
            created_at = item.get("createdAt")
            if (
                not token.startswith("QR#")
                or not token[3:]
                or not community_id
                or not shelter_id
                or item.get("active") is not True
                or not isinstance(created_at, str)
                or not created_at
            ):
                counts["skipped"] += 1
                continue

            if dry_run:
                counts["would_index"] += 1
                continue

            try:
                table.update_item(
                    Key={"PK": token, "SK": "META"},
                    UpdateExpression="SET GSI2PK = :pk, GSI2SK = :sk",
                    ConditionExpression=(
                        "attribute_exists(PK) AND communityId = :community_id "
                        "AND shelterId = :shelter_id AND active = :active "
                        "AND attribute_not_exists(GSI2PK) "
                        "AND attribute_not_exists(GSI2SK)"
                    ),
                    ExpressionAttributeValues={
                        ":pk": f"COMMQR#{community_id}",
                        ":sk": f"QR#{created_at}#{token[3:]}",
                        ":community_id": community_id,
                        ":shelter_id": shelter_id,
                        ":active": True,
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
            "Backfill active community QR records. Defaults to a read-only "
            "preview; pass --apply to write GSI2 index attributes."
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
