"""
PAWWARM - rate limiting for anonymous QR reports.
Owner: Member 3

Fixed-window counters stored in the main DynamoDB table:
    PK = RATE#<sha256(salt + ip + scope)[:32]>
    SK = WINDOW#<window_start_epoch>
    count (Number), expires_at (Number, TTL attribute)

The increment is a single conditional UpdateItem, so concurrent requests can
never push the count past the limit. Raw IP addresses are never stored.
DynamoDB TTL deletes old windows eventually; correctness does not depend on it
because the window start is part of the key.

Default limits (per source IP):
    * 3 reports per shelter per 10 minutes
    * 20 reports across all shelters per hour
"""
from __future__ import annotations

import hashlib
import hmac
import os
import time
from dataclasses import dataclass
from typing import Callable, Protocol


@dataclass(frozen=True)
class Limit:
    scope: str
    max_requests: int
    window_seconds: int


PER_SHELTER = Limit("shelter", 3, 600)
PER_IP_GLOBAL = Limit("global", 20, 3600)


class RateLimitExceeded(Exception):
    def __init__(self, retry_after: int):
        self.retry_after = retry_after
        super().__init__(f"rate limit exceeded, retry after {retry_after}s")


class CounterStore(Protocol):
    def increment(self, pk: str, sk: str, limit: int, expires_at: int) -> bool:
        """Atomically increment; return False if the limit was already reached."""


class DynamoCounterStore:
    def __init__(self, table_name: str | None = None):
        import boto3  # imported lazily so unit tests don't need AWS
        self._table = boto3.resource("dynamodb").Table(table_name or os.environ["TABLE_NAME"])

    def increment(self, pk: str, sk: str, limit: int, expires_at: int) -> bool:
        from botocore.exceptions import ClientError
        try:
            self._table.update_item(
                Key={"PK": pk, "SK": sk},
                UpdateExpression="SET #c = if_not_exists(#c, :zero) + :one, #ttl = :exp",
                ConditionExpression="attribute_not_exists(#c) OR #c < :limit",
                ExpressionAttributeNames={"#c": "count", "#ttl": "ttl"},
                ExpressionAttributeValues={
                    ":zero": 0,
                    ":one": 1,
                    ":limit": limit,
                    ":exp": expires_at,
                },
            )
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise


def hash_source(source_ip: str, scope_key: str, salt: str | None = None) -> str:
    salt = _rate_limit_salt() if salt is None else salt
    message = f"{source_ip}|{scope_key}".encode()
    return hmac.new(salt.encode(), message, hashlib.sha256).hexdigest()[:32]


def _rate_limit_salt() -> str:
    local_salt = os.environ.get("RATE_LIMIT_SALT")
    if local_salt:
        return local_salt

    secret_arn = os.environ.get("RATE_LIMIT_SECRET_ARN")
    if not secret_arn:
        raise RuntimeError("RATE_LIMIT_SECRET_ARN is not configured")

    import boto3

    secret = boto3.client("secretsmanager").get_secret_value(
        SecretId=secret_arn
    ).get("SecretString")
    if not isinstance(secret, str) or not secret:
        raise RuntimeError("Rate-limit secret must contain a SecretString")
    return secret


def check(source_ip: str, shelter_id: str, store: CounterStore,
          clock: Callable[[], float] = time.time,
          limits: tuple[Limit, ...] = (PER_SHELTER, PER_IP_GLOBAL)) -> None:
    """Raise RateLimitExceeded if this source has exceeded any limit."""
    now = int(clock())
    salt = _rate_limit_salt()
    for lim in limits:
        scope_key = f"{lim.scope}:{shelter_id}" if lim.scope == "shelter" else lim.scope
        window_start = now - (now % lim.window_seconds)
        pk = f"RATE#{hash_source(source_ip or 'unknown', scope_key, salt)}"
        sk = f"WINDOW#{window_start}"
        expires_at = window_start + lim.window_seconds + 300
        if not store.increment(pk, sk, lim.max_requests, expires_at):
            raise RateLimitExceeded(retry_after=window_start + lim.window_seconds - now)


class InMemoryCounterStore:
    """For tests and local runs."""

    def __init__(self):
        self.counts: dict[tuple[str, str], int] = {}

    def increment(self, pk: str, sk: str, limit: int, expires_at: int) -> bool:
        key = (pk, sk)
        if self.counts.get(key, 0) >= limit:
            return False
        self.counts[key] = self.counts.get(key, 0) + 1
        return True
