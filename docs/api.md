# PAWWARM – API Contract

Version: 1.0

Backend: AWS API Gateway + AWS Lambda<br>
Format: API Gateway HTTP API / JSON<br>
Authentication: Amazon Cognito JWT

## 1. General conventions

- JSON request and response bodies.
- Every endpoint except `/health` and the explicitly listed public endpoints requires a Cognito JWT.
- Send the Cognito **ID token** in `Authorization: Bearer <token>`. The HTTP JWT
  authorizer is configured with the User Pool client ID as audience; Cognito ID
  tokens carry `aud` while access tokens carry `client_id`.
- Timestamps use ISO 8601 UTC.
- Backend generates all IDs and timestamps.
- Public APIs must not expose exact animal-community locations.

## 2. HTTP status codes

| Status | Meaning |
|---|---|
| 200 | Successful request |
| 201 | Resource created |
| 202 | Observation accepted as pending |
| 400 | Invalid request |
| 401 | Authentication required |
| 403 | Permission denied |
| 404 | Resource not found |
| 409 | Resource conflict |
| 410 | Resource expired |
| 429 | Rate limit exceeded |
| 500 | Internal server error |

## 3. Public endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Backend health check |
| GET | `/public/communities` | View public community information |
| GET | `/public/qr/{token}` | Retrieve shelter information |
| POST | `/public/qr/{token}/reports` | Submit shelter observation |

`GET /public/communities` requires a `city` query parameter. It returns
timestamped scores only when a score-history record exists. Coordinates in
public responses are approximate grid points; exact community coordinates and
maintainer fields are never returned.

The QR lookup response contains a public shelter summary, optional current
priority summary, and the accepted report fields. It does not expose shelter
notes, private coordinates, reporter data, or reviewer identities.

Report body:

```json
{
  "shelterCondition": "FAIR",
  "beddingCondition": "WET",
  "animalsPresent": "YES",
  "animalCount": 3,
  "vulnerable": [],
  "notes": ""
}
```

`shelterCondition`: `GOOD`, `FAIR`, `DAMAGED`, or `MISSING`;
`beddingCondition`: `DRY`, `WET`, `DAMAGED`, or `MISSING`;
`animalsPresent`: `YES`, `NO`, or `UNSURE`; `animalCount` is optional and
bounded from 0 to 50. `vulnerable` may contain `YOUNG`, `INJURED`, or `SICK`.
Reports are validated, rate-limited, stored as `PENDING`, and never mark a
shelter verified automatically. Rejection decisions require an audit reason.

## 4. Community and shelter endpoints

Authentication: Cognito JWT.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/communities` | Register animal community |
| GET | `/communities/{id}` | Retrieve community |
| POST | `/communities/{id}/shelters` | Register shelter and generate QR |
| GET | `/communities/{id}/shelters` | List shelters for the owning maintainer |
| GET | `/communities/{id}/qrs` | List active QR codes for the owning maintainer |
| POST | `/communities/{id}/qr/revoke` | Revoke a QR token belonging to the community |
| GET | `/communities/{id}/observations` | View observation queue |
| POST | `/observations/{id}/decision` | Verify or reject observation |

Only the owning maintainer can retrieve private community details, list its
shelters, modify it, or verify observations. Shelter-list responses contain
only the shelter ID, type, maintainer notes, creation/verification timestamps,
and verified shelter/bedding conditions; database keys and exact coordinates
are excluded.
QR revocation requires the owning maintainer's Cognito ID token and a JSON
body containing `{"qrToken":"<opaque-token>"}`. The token is sent in the body,
not the URL. The backend verifies community ownership and token association
before a conditional DynamoDB update. A successful response is
`{"revoked":true}` and never returns the token or internal keys. Repeating a
revocation succeeds; unknown or cross-community tokens return the same 404.
Unauthenticated requests are rejected by the API Gateway JWT authorizer.
QR listing uses the same Cognito authorizer and community-owner check. It
returns only active QR tokens for that community, with shelter ID and creation
time; it omits DynamoDB keys and index attributes. QR tokens are included only
in this authorized owner response and never in public responses or logs.
The decision body contains `communityId`, `decision` (`VERIFIED` or `REJECTED`),
and an optional `reason` (required when rejecting). The observation status
update and verified shelter-summary update are one DynamoDB transaction.

## 5. Winter Attention Score endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/priority` | Retrieve ranked animal communities |
| GET | `/communities/{id}/score` | Retrieve score breakdown |

The response must include:
- Score (0–100).
- Priority (HIGH, MEDIUM, LOW).
- `lowConfidence` indicator.
- Latest score components and reasons, when a score-history record exists.

The experimental heuristic uses a 100-point maximum: cold exposure (30),
wet-weather risk (5), shelter condition (20), bedding condition (20),
verification staleness (15), and vulnerability (10). HIGH begins at 60,
MEDIUM at 35. Missing or stale weather is treated conservatively and lowers
confidence. A score is not veterinary advice.

`GET /priority` returns only public community fields and approximate coordinates;
it must not include exact coordinates or maintainer details.

## 6. Volunteer task endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/tasks` | View available tasks |
| GET | `/tasks/mine` | Recover tasks assigned to the authenticated volunteer |
| POST | `/tasks/{id}/claim` | Claim a task |
| POST | `/tasks/{id}/start` | Start a task |
| POST | `/tasks/{id}/complete` | Submit completion |
| POST | `/tasks/{id}/confirm` | Confirm completion |
| POST | `/tasks/{id}/release` | Release a task |

`GET /tasks/mine` uses the Cognito `sub` as the volunteer identity and returns
only that volunteer's retained tasks in `CLAIMED`, `IN_PROGRESS`,
`AWAITING_CONFIRMATION`, or `COMPLETED`. Internal DynamoDB keys, index
attributes, volunteer IDs, and maintainer IDs are not included. GSI reads are
eventually consistent; the API strongly re-reads each candidate task and
confirms its current assignee before returning it. Completed tasks remain
available only until task retention removes their records.

Task states:

OPEN → CLAIMED → IN_PROGRESS → AWAITING_CONFIRMATION → COMPLETED

`EXPIRED` is derived from `expiresAt` rather than persisted as a status.
Releasing an eligible task returns it to `OPEN`; there is no `RELEASED` status.

Task claims must use DynamoDB conditional writes to prevent double-claiming.

Expiry must be checked by application logic, not just DynamoDB TTL.
Starting a claimed task after its expiry is rejected. Releasing an eligible
task restores its `OPEN` status and open-task index attributes.

## 7. Photo upload

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/uploads/presign` | Generate secure S3 upload URL |

Allowed format: JPEG<br>
Maximum size: 2 MB<br>
S3 bucket: Private.

The upload request contains `taskId`, `contentType`, and `fileSize`; the
completion request contains an `evidenceKeys` array with at most five keys.
Presigned uploads are restricted to `evidence/{taskId}/{uuid}.jpg`. Completion
may reference only keys under the task's own upload prefix.

## 8. Shared backend interfaces

Member 1 owns:

- `db.py`
- `tasks.py`
- `app_api.py`

Member 3 owns:

- `scoring.py`
- `observations.py`
- `geo.py`
- `ratelimit.py`
- `validation.py`
- `public_api.py`
- `scheduled_refresh.py`

Member 1 must provide these database functions:

- `put_observation()`
- `review_observation()` (conditional DynamoDB transaction)
- `list_shelters()`
- `get_shelter_by_qr()`
- `get_latest_verified()`
- `put_weather()`
- `get_weather()`
- `put_score()`
- `get_latest_score()`
- `get_score_history()`
- `list_communities()`
- `create_inspection_task(community_id, date)`

## 9. Integration rules

1. All frontend and backend payloads must follow this contract.
2. Changes must be communicated to all three members.
3. Frontend development may initially use mocked API responses.
4. All protected routes must validate Cognito authentication.
5. Public responses must use approximate coordinates.
6. Anonymous observations must not reset verified inspection timestamps.
7. All expired requests must be filtered by backend logic.
8. The Winter Attention Score is an experimental heuristic, not veterinary advice.

## 10. Deployment and integration notes

- The HTTP API routes `/health` to the authenticated API Lambda without an
  authorizer; `/public/communities`, `/public/qr/{token}`, and
  `/public/qr/{token}/reports` route to the separate public Lambda without JWT
  authentication. All other routes remain JWT-protected. Public routes have a
  10-request/second, 20-request burst throttle; API Gateway returns `429` when
  throttling applies.
- The public Lambda adapter calls `src.handlers.public_api.handler(event,
  context)` for the documented public routes.
- One EventBridge Scheduler schedule runs the refresh handler every three
  hours. The rate schedule is UTC-based; the handler uses UTC timestamps and
  the UTC calendar date for deterministic daily inspection tasks. Supply
  `RefreshCities` defaults to Bangalore and can be overridden with the selected
  city list; the handler queries only those cities.
- The public Lambda retrieves the report HMAC salt at runtime from the exact
  Secrets Manager ARN supplied as `RateLimitSecretArn`. It fails closed if the
  secret is unavailable. Rotation is used on the next report request; the
  scheduled Lambda does not need this secret. Neither parameter has a usable
  production default.

  The SAM template has three runtime roles. AppApiFunction receives scoped
  community/shelter/QR/task DynamoDB permissions and task-evidence S3 access;
  PublicApiFunction receives projected public reads, pending-report/rate-limit
  writes, and `GetSecretValue` only for `RateLimitSecretArn`; ScheduledRefreshFunction
  receives refresh-only DynamoDB permissions and no S3 or Secrets Manager access.
  Transactions are authorized through their constituent `PutItem` and
  `UpdateItem` actions, each restricted by key prefix and attribute allowlist.
  The deployment and readiness documents contain the full scope inventory.
