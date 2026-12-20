# Member 3 integration

## Integrated interfaces

| Capability | Implementation | Contract |
|---|---|---|
| Score calculation | `backend/src/lib/scoring.py` | 0–100 explainable heuristic; timestamped score history; confidence flags |
| Weather | `backend/src/lib/weather.py` | Open-Meteo overnight forecast; shared 0.1-degree cells; cached fallback |
| Observation rules | `backend/src/lib/observations.py` and `backend/src/lib/validation.py` | Anonymous reports remain pending; only verified reports update shelter summaries |
| Public location | `backend/src/lib/geo.py` | Public coordinates are rounded; exact coordinates remain in protected community records |
| Anonymous rate limit | `backend/src/lib/ratelimit.py` | HMAC-keyed, conditional DynamoDB counters; raw IP addresses are not persisted |
| Public routes | `backend/src/handlers/public_api.py` | `GET /public/communities?city=...`, `GET /public/qr/{token}`, `POST /public/qr/{token}/reports` |
| Scheduled refresh | `backend/src/handlers/scheduled_refresh.py` | Weather, score persistence, and deterministic high-priority inspection tasks |

Maintainer review uses the existing Cognito-protected API and database layer.
The observation transition and verified shelter-summary update are committed
in one DynamoDB transaction. Rejections retain an audit reason and do not
change the verified shelter summary.

## Runtime configuration

- SAM parameter `RefreshCities` defaults to `Bangalore`. Keep Bangalore in the
  configured list unless an operator explicitly selects another supported
  city. The scheduled job queries only configured cities.
- Set `RateLimitSecretArn` to a Secrets Manager secret ARN whose `SecretString`
  contains a high-entropy HMAC salt. Only the public API role can call
  `secretsmanager:GetSecretValue`, scoped to that ARN; the secret is read per
  report request, so rotation takes effect on the next request. Missing secrets
  fail closed before any rate-limit counter or observation write. Do not supply
  a secret value as a template parameter or environment variable.
- SAM creates exactly one EventBridge Scheduler schedule at `rate(3 hours)`.
  It targets `ScheduledRefreshFunction`, uses UTC, and passes the configured
  `RefreshCities` list through the Lambda environment. `scheduled_refresh` also
  normalizes execution timestamps to UTC and derives deterministic daily
  inspection IDs from the UTC date. Repeated invocation for a community/date
  uses a deterministic task key and conditional creation.
- The scheduled Lambda has no S3 permissions. The public Lambda cannot query
  private community attributes or write arbitrary partition-key prefixes; it
  serves public community feeds for a requested city. The scheduled Lambda
  queries only configured refresh cities. Neither scheduled nor public Lambda
  has wildcard Secrets Manager access.
- The public API reads only projected QR, shelter, public community, and score
  fields; private exact coordinates and maintainer identifiers are not returned
  by its database helpers or allowed by its runtime role.

## Permission inventory

| Lambda | Required actions | Resource scope |
|---|---|---|
| App API | CloudWatch log stream/event writes; DynamoDB Get/Put/Update/Query; S3 object Get/Put | Its log group; PAWWARM table/indexes with community, shelter, QR, and task key/attribute conditions; `evidence/*` only |
| Public API | CloudWatch log stream/event writes; DynamoDB Get/Put/Update/Query; Secrets Manager GetSecretValue | Its log group; PAWWARM table/GSI1 with public projection and QR/shelter/report/rate-limit key constraints; exact `RateLimitSecretArn` |
| Scheduled refresh | CloudWatch log stream/event writes; DynamoDB Get/Put/Update/Query | Its log group; PAWWARM table/GSI1 with community, weather, and task key constraints; no S3 or secret access |

The one-time GSI3 backfill is an operator migration, not a Lambda runtime
operation. Its dedicated identity needs table Scan and UpdateItem only; runtime
roles do not receive Scan. Review the rendered role policies and validate them
with IAM Access Analyzer before deployment.

## Boundaries and limitations

- Scores and forecast details are unavailable until a scheduled refresh has
  persisted a timestamped score. The frontend displays an explicit pending or
  stale state rather than a fabricated score.
- The public community feed still returns only privacy-filtered community data.
- Existing claimed tasks must be backfilled into GSI3 after the new index is
  active; future task transitions maintain the volunteer history index.
- QR tokens can be revoked through the authenticated maintainer API; public QR
  lookup and report submission reject inactive tokens.
- Open-Meteo is a forecast provider; its current values are modelled, not
  physical measurements. Provider availability and terms must be reviewed
  before production use.
- Local tests and SAM build do not establish that AWS permissions, Cognito JWT
  routing, EventBridge delivery/retries, Secrets Manager access/rotation, or S3
  presigning work in a deployed account.
