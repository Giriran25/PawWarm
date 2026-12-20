# Deployment readiness

## Local prerequisites

1. Use a dedicated, least-privilege IAM deployment identity; never use AWS root
   credentials.
2. Configure a deployment region and CloudFormation/SAM bucket for package
   artifacts.
3. Supply the required `AmplifyFrontendOrigin` parameter with the exact HTTPS
   frontend origin (no wildcard or path).
4. `RefreshCities` defaults to `Bangalore`. Keep Bangalore in the
   comma-delimited refresh list unless another city is explicitly selected.
5. Supply `RateLimitSecretArn` for a Secrets Manager secret whose `SecretString`
   contains a high-entropy HMAC salt. The PublicApi Lambda role receives
   `secretsmanager:GetSecretValue` only for this ARN; the salt itself is not
   stored in the template or Lambda environment. The scheduled Lambda has no
   Secrets Manager permission. If using a customer-managed KMS key, grant
   `kms:Decrypt` only on that key to the public API role and allow the role in
   the key policy; otherwise use the Secrets Manager AWS-managed key.
6. The current frontend uses Cognito's public user-pool client and direct
   username/password flows; it does not use hosted-UI redirects. If hosted UI
   or federation is enabled later, register the exact staging and production
   HTTPS callback and sign-out URLs in the app client. Set
   `AmplifyFrontendOrigin` to the exact deployed HTTPS origin for API Gateway
   CORS; do not rely on the wildcard default for production.

## Required deployment permissions

A deployment identity needs only the CloudFormation/SAM operations needed to
create this template and pass/record the resources it creates, plus:

- Cognito user pool and app client management
- API Gateway HTTP API and authorizer management
- Lambda function and execution-role management
- DynamoDB table/GSI/TTL management
- S3 bucket and bucket-policy management
- CloudWatch Logs log-group management
- IAM role and pass-role operations limited to the template's roles
- Secrets Manager access to the configured rate-limit secret for the public
  API execution role only

Do not grant `AdministratorAccess`, wildcard CloudFormation permissions, or
unrestricted IAM pass-role permissions.

## Cognito frontend integration

The HTTP API JWT authorizer uses the Cognito issuer and User Pool client audience.
Member 2 should send the Cognito **ID token** as:

```text
Authorization: Bearer <id-token>
```

The ID token contains `aud` matching the app client. Access tokens use
`client_id` and are not the audience value expected by this authorizer.
Frontend configuration uses `VITE_API_URL`, `VITE_COGNITO_REGION`,
`VITE_COGNITO_USER_POOL_ID`, `VITE_COGNITO_CLIENT_ID`,
`VITE_DEFAULT_CITY=Bangalore`, and `VITE_DEMO_MODE=false`. These are public
configuration values, not secrets. Never put AWS credentials or a Cognito
client secret in frontend environment variables. Production must keep demo mode
disabled.

## Runtime IAM inventory

| Lambda | Required actions | Resource scope and constraints |
|---|---|---|
| AppApiFunction | `logs:CreateLogStream`, `logs:PutLogEvents`; DynamoDB `GetItem`, `PutItem`, `UpdateItem`, `Query`; S3 `PutObject`, `GetObject` | Function log group; PAWWARM table and required GSIs with `LeadingKeys` and attribute allowlists for communities, shelters, QR, and tasks; `evidence/*` only |
| PublicApiFunction | `logs:CreateLogStream`, `logs:PutLogEvents`; DynamoDB `GetItem`, `PutItem`, `UpdateItem`, `Query`; `secretsmanager:GetSecretValue` | Function log group; table/GSI1 with QR/shelter/public fields and constrained report/rate-limit writes; only the configured `RateLimitSecretArn` |
| ScheduledRefreshFunction | `logs:CreateLogStream`, `logs:PutLogEvents`; DynamoDB `GetItem`, `PutItem`, `UpdateItem`, `Query` | Function log group; table/GSI1 with community, weather, and task key prefixes; no S3, Secrets Manager, or Scan |

`TransactWriteItems` is authorized through the individual DynamoDB write
actions used by its items. The app role's transaction updates are restricted to
the observation/shelter records; the scheduled score transaction is restricted
to score-history PutItem and community META UpdateItem attributes. Scheduler
trust is limited to the intended account and schedule-group ARN; the schedule
role can invoke only the scheduled refresh Lambda. Lambda execution-role trust
is limited to `lambda.amazonaws.com`. No runtime role has `iam:PassRole`.

The one-time task-index migration is intentionally excluded from runtime roles.
Use a separate, temporary operator identity scoped to the table for Scan and
conditional UpdateItem. Access Analyzer policy validation has not been run
because this environment has no authenticated non-root AWS profile; manual
review is required before attaching or deploying the generated policy.

## AWS integration not yet verified

The following require a real AWS deployment and verification:

- Cognito issuer/audience behavior
- HTTP API JWT route authorization
- Public route routing and throttle behavior
- Maintainer-only `POST /communities/{id}/qr/revoke` revocation is implemented
  and connected to the existing QR management surface. Runtime behavior and
  IAM conditions still require staging verification.
- DynamoDB permissions and GSIs
- Backfill of pre-existing retained claimed tasks into GSI3, using a separate
  one-time operator identity with table Scan and UpdateItem; never grant Scan
  to a Lambda execution role
- Presigned S3 POST behavior
- CloudWatch log delivery
- Runtime Secrets Manager access and rate-limit secret rotation behavior
- EventBridge three-hour schedule delivery and refresh operation
- Open-Meteo network behavior and provider availability

The template contains one three-hour refresh schedule. Do not add a second
schedule unless the existing one is intentionally replaced.

The three-hour rate schedule is UTC-based. Refresh timestamps and deterministic
daily inspection-task IDs also use UTC. Scheduled refresh logs partial failures
and raises an invocation error when any city/community work fails so the
asynchronous Lambda retry behavior can act; repeated inspection creation is
idempotent for a community and UTC date.

After deploying the GSI3 table update and waiting for the index status to be
`ACTIVE`, first run the migration in its default dry-run mode and review the
candidate counts. Then use a dedicated non-root migration identity to apply:

```powershell
& .\.venv\Scripts\python.exe backend\scripts\backfill_volunteer_task_index.py --table-name <table-name>
```

For the actual write pass, add `--apply`:

```powershell
& .\.venv\Scripts\python.exe backend\scripts\backfill_volunteer_task_index.py --table-name <table-name> --apply
```

The migration identity needs only `dynamodb:Scan` and `dynamodb:UpdateItem` on
the PAWWARM table. This repository change does not run the migration or access
an AWS account. Run the dry-run again after applying to confirm no retained
legacy candidates remain.

Existing QR records also need a one-time GSI2 backfill. Run
`backend/scripts/backfill_community_qr_index.py` in dry-run mode first, then
with `--apply`, using the separate migration identity. It only indexes active
legacy QR records; runtime Lambda roles have no Scan permission. The exact
commands are in [staging-deployment-guide.md](./staging-deployment-guide.md).

The deployment script is [scripts/deploy-staging.ps1](../scripts/deploy-staging.ps1).
It uses the fixed staging stack and region, defaults to preflight only, and
requires both an explicit `-Deploy` switch and a typed confirmation before
calling SAM. It preserves SAM change-set confirmation. After a successful
deploy, it displays API, Cognito, table, S3 bucket, and evidence-prefix outputs.
Use [scripts/export-staging-frontend-env.ps1](../scripts/export-staging-frontend-env.ps1)
to write only non-secret CloudFormation outputs into the Git-ignored local
`frontend/.env.staging.local`.

## Staging procedure (not executed)

1. Review the rendered SAM template and IAM policies; run Access Analyzer
   validation with an authorized non-root deployment identity.
2. Deploy to a dedicated staging stack with `RefreshCities=Bangalore`,
   `RateLimitSecretArn`, the exact `AmplifyFrontendOrigin`, region, and artifact
   bucket supplied through the secure deployment workflow.
3. Wait until GSI3 is `ACTIVE`; preview and apply the one-time task migration.
4. Configure the frontend public Cognito client and `VITE_API_URL`, with
   `VITE_DEFAULT_CITY=Bangalore` and `VITE_DEMO_MODE=false`.
5. Verify Cognito protected routes, public QR/report routes, ownership checks,
   task lifecycle, S3 evidence upload, revocation, scheduled refresh, logs, and
   rate-limit secret failure/rotation in staging.
6. Do not promote until privacy, route authorization, IAM, alarms, backup,
   retention, and rollback behavior have been reviewed.
