# PAWWARM – Database Design

Version: 1.0

Database: Amazon DynamoDB<br>
Table name: `pawwarm`<br>
Billing mode: PAY_PER_REQUEST<br>
Architecture: Single-table design

## 1. Database Overview

PAWWARM uses one DynamoDB table to store:

- User profiles
- Animal communities
- Shelters
- QR tokens
- Shelter observations
- Weather information
- Winter Attention Scores
- Assistance requests
- Volunteer tasks
- Rate-limit counters

This design reduces infrastructure complexity and allows related entities to be accessed through predictable partition and sort keys.

## 2. Primary Key Structure

The table uses:

| Attribute | Type | Purpose |
|---|---|---|
| PK | String | Partition key |
| SK | String | Sort key |

Every record must contain both keys.

## 3. Entity Schema

### A. User

PK: `USER#<cognito-sub>`<br>
SK: `PROFILE`

Attributes:
- displayName
- email
- createdAt

### B. Animal Community

PK: `COMM#<communityId>`<br>
SK: `META`

Attributes:
- communityId
- name
- city
- maintainerId
- species
- estimatedCount
- exactLatitude
- exactLongitude
- publicLatitude
- publicLongitude
- weatherCell
- currentScore
- priority
- scoreAt
- createdAt

Exact coordinates must only be returned to authorised users.

### C. Shelter

PK: `COMM#<communityId>`<br>
SK: `SHELTER#<shelterId>`

Attributes:
- shelterId
- type
- notes
- lastVerifiedAt
- latestVerifiedObservationId
- shelterCondition
- beddingCondition
- createdAt

The shelter record maintains a summary of its latest verified inspection.

### D. QR Token

PK: `QR#<opaque-token>`<br>
SK: `META`

Attributes:
- token
- shelterId
- communityId
- active
- createdAt

QR tokens must be random, opaque and revocable.
Maintainer revocation conditionally updates only a QR item whose `communityId`
matches the owned community. Repeated revocations are idempotent and do not
reveal whether a missing token belongs to another community.

### E. Shelter Observation

PK: `SHELTER#<shelterId>`<br>
SK: `OBS#<timestamp>#<observationId>`

Attributes:
- observationId
- communityId
- shelterId
- trust
- status
- shelterCondition
- beddingCondition
- animalsPresent
- approxCount
- vulnerable
- notes
- photoKey
- createdAt
- reviewedBy
- reviewedAt
- reviewReason

Trust states:
- PENDING
- VERIFIED
- REJECTED

Pending observations must not reset the verified-inspection timestamp.

### F. Weather Record

PK: `WX#<weatherCell>`<br>
SK:
- `LATEST`
- `FCST#<fetchedAt>`

Attributes:
- temperatureMin
- rainProbability
- fetchedAt
- source
- ttl

Weather records must distinguish forecast information from measured observations.

### G. Winter Attention Score

PK: `COMM#<communityId>`<br>
SK: `SCORE#<timestamp>`

Attributes:
- total
- priority
- components
- reasons
- lowConfidence
- algorithmVersion
- calculatedAt
- ttl

Score history should be retained for analysis.

### H. Assistance Request

PK: `COMM#<communityId>`<br>
SK: `REQ#<requestId>`

Attributes:
- requestId
- type
- description
- status
- createdAt
- expiresAt
- ttl

### I. Volunteer Task

PK: `TASK#<taskId>`<br>
SK: `META`

Attributes:
- taskId
- communityId
- shelterId
- city
- title
- status
- claimedBy
- claimedAt
- expiresAt
- evidenceKeys
- confirmedBy
- createdAt
- updatedAt
- version
- ttl (automatic cleanup at task expiry)
- GSI3PK / GSI3SK while assigned to a volunteer

Task states:

OPEN, CLAIMED, IN_PROGRESS, AWAITING_CONFIRMATION, COMPLETED.

`EXPIRED` is application-derived from `expiresAt` and is not stored as a status.
Release restores `OPEN` and removes assignment and GSI3 attributes. A task's
record can be removed after its expiry by DynamoDB TTL, so completed history is
available only while the record is retained.

### J. Rate Limit Counter

PK: `RATE#<HMAC(source-ip, scope)>`
SK: `WINDOW#<window-start-epoch>`

Attributes:
- count
- ttl

The public Lambda retrieves the HMAC salt from Secrets Manager at runtime using
the configured secret ARN. Its execution role can retrieve only that secret;
the scheduled Lambda has no secret access. Raw IP addresses are never stored.
Per-shelter and global fixed windows are updated atomically with a conditional
`UpdateItem`. A missing/unavailable secret fails the request before a counter
write, so reports are not accepted without rate limiting.

## 4. Global Secondary Indexes

We require three GSIs.

### GSI1 – Community Priority Index

| Attribute | Purpose |
|---|---|
| GSI1PK | `CITY#<city>` |
| GSI1SK | `<priorityRank>#<inverseScore>#<communityId>` |

Priority ranking:
- HIGH = 0
- MEDIUM = 1
- LOW = 2

The inverse score is a zero-padded value calculated as 100 minus the score. This places higher-scoring communities first within each priority level.

Purpose:
- Retrieve communities by city.
- Display priority rankings.
- Avoid scanning the complete table.

### GSI2 – Open Tasks and Pending Observations

This index is shared by three entity types.

For an open task:

- GSI2PK = `OPENTASK#<city>`
- GSI2SK = `<expiresAt>#<taskId>`

For a pending observation:

- GSI2PK = `PENDOBS#<communityId>`
- GSI2SK = `OBS#<timestamp>#<observationId>`

For an active community QR token:

- GSI2PK = `COMMQR#<communityId>`
- GSI2SK = `QR#<createdAt>#<opaque-token>`

When a task is claimed or an observation is verified/rejected, the corresponding GSI2 attributes are removed. QR index attributes remain on revoked records; the maintainer listing returns only active tokens.

All three GSIs use ALL projection for the initial implementation.

### GSI3 – Volunteer Task History

For each assigned task:

- GSI3PK = `VOLUNTEER#<cognito-sub>`
- GSI3SK = `<updatedAt>#<status>#<taskId>`

The authenticated API queries only the partition derived from the Cognito
subject. Claim, start, completion submission, and maintainer confirmation
maintain the index; release removes its attributes. This avoids table scans and
keeps tasks from other volunteers outside the result set. GSI reads are
eventually consistent.

The API re-reads each GSI result from the base table with a strongly consistent
GetItem and verifies `claimedBy` before returning it. This prevents a stale
index entry from exposing a task after it has been released and claimed by
another volunteer.

Existing claimed tasks predate these attributes. After GSI3 is active, run
`backend/scripts/backfill_volunteer_task_index.py` once with a dedicated
operator identity scoped to table Scan and UpdateItem. The script skips expired
records and uses conditional updates so it does not overwrite tasks changed
during the migration. Its default mode is a read-only preview; rerun with
`--apply` only after reviewing the preview. It also maps the legacy `CONFIRMED`
terminal status to `COMPLETED`. Do not grant Scan to a Lambda execution role.
Run it only after the GSI3 index reports `ACTIVE`; see
`docs/deployment-readiness.md` for the operator procedure. It is safe to rerun:
only retained assigned tasks missing GSI3 attributes are candidates.

Existing QR records also predate the community QR index. After deploying the
updated application, use `backend/scripts/backfill_community_qr_index.py` in
default dry-run mode, then with `--apply`, to index active legacy QR items.
This script is safe to rerun and only updates active `QR#` records missing both
GSI2 attributes. It uses a one-time operator identity with table Scan and
UpdateItem; runtime Lambda roles have no Scan permission. GSI2 is an existing
index and does not require table replacement.

## 5. Important Database Access Patterns

| Requirement | DynamoDB operation |
|---|---|
| Get user profile | GetItem |
| Create community | PutItem |
| Retrieve community | GetItem |
| List community shelters | Query |
| Retrieve QR token | GetItem |
| Submit observation | PutItem |
| Retrieve shelter history | Query |
| Retrieve latest verified inspection | GetItem on shelter summary |
| Get pending observations | Query GSI2 |
| Retrieve weather | GetItem / Query |
| Save Winter Attention Score | PutItem |
| List communities by priority | Query GSI1 |
| Create assistance request | PutItem |
| List open volunteer tasks | Query GSI2 |
| List a volunteer's retained tasks | Query GSI3 |
| Claim volunteer task | Conditional UpdateItem |
| Update task status | Conditional UpdateItem |
| Update rate limit counter | Atomic UpdateItem |

Normal application requests should use GetItem or Query rather than full-table scans.

## 6. Task Claiming and Concurrency

Task claiming must be atomic.

When a volunteer claims a task, the backend must verify:

- Task status is OPEN.
- Task has not expired.
- No other volunteer has claimed it.

Use DynamoDB conditional updates.

If two volunteers try to claim the same task simultaneously:

- One request succeeds.
- The other receives HTTP 409 Conflict.

This prevents double-claiming.

## 7. Expiry Management

All timestamps use ISO 8601 UTC.

The `expiresAt` attribute controls application-level expiry.

The `ttl` attribute is used for DynamoDB automatic cleanup.

IMPORTANT:

DynamoDB TTL deletion is asynchronous. The backend must always check `expiresAt` before returning or modifying an expired request or task.

TTL must never be the only expiry mechanism.

## 8. Observation Verification

When an anonymous user submits a QR report:

1. Create an observation with PENDING status.
2. Add it to the maintainer's pending-observation index.
3. Do not change the shelter's lastVerifiedAt.

When the authorised maintainer verifies the report:

1. Change trust to VERIFIED.
2. Record reviewedBy, reviewedAt, and reviewReason.
3. Update the shelter's verified-condition summary.
4. Update lastVerifiedAt.
5. Remove the observation from the pending index.
6. The next scheduled score refresh consumes the updated verified summary.

The observation transition and verified shelter-summary update use one
`TransactWriteItems` request, conditioned on the observation still being
PENDING. Rejecting is a conditional transactional status update and does not
change the shelter summary.

## 9. Privacy and Security

- Store exact coordinates only in protected community records.
- Use rounded public coordinates.
- Never expose private shelter information through QR endpoints.
- Use opaque QR tokens.
- Restrict photo access through presigned URLs.
- Block public S3 bucket access.
- Restrict DynamoDB operations through IAM permissions.
- Validate all user inputs in Lambda.
- Use Cognito identity for authenticated actions.
- Public API read methods use explicit projections and public-coordinate fields;
  its role is restricted to those fields and cannot read exact coordinates or
  maintainer identifiers.

## 10. Shared Database Functions

Member 1 owns `backend/src/lib/db.py`.

The following functions must be available to Member 3:

- `put_observation()`
- `get_latest_verified()`
- `put_weather()`
- `put_score()`
- `list_communities(city)`
- `create_inspection_task(community_id, date)`

Additional functions:

- `put_community()`
- `get_community()`
- `put_shelter()`
- `get_shelter()`
- `get_qr_token()`
- `get_pending_observations()`
- `put_task()`
- `get_task()`
- `update_task()`
- `create_request()`
- `list_open_tasks()`

All database functions must use the shared table configuration and consistent error handling.

## 11. Environment Configuration

The backend must read the table name from:

`TABLE_NAME`

Never hardcode AWS credentials or access keys in the application.

Use environment variables for configuration and IAM execution roles for AWS access.

## 12. Ownership

Member 1:
- Database schema
- db.py implementation
- DynamoDB indexes
- Task persistence
- Database access functions

Member 3:
- Scoring logic
- Weather processing
- Observation business rules
- Geo utilities
- Tests for database-dependent workflows

Member 2:
- Frontend API integration
- Displaying community and shelter information
- Task and priority dashboards
