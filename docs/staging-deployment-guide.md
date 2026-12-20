# PAWWARM staging deployment guide

This guide deploys the current SAM application to the `pawwarm-staging` stack
in `ap-south-1`. The deployment script runs local checks first, does nothing
to AWS unless `-Deploy` is supplied, asks for a typed confirmation, and keeps
SAM's CloudFormation change-set confirmation enabled. Do not use the root
account or production data for staging.

## 1. Prepare a least-privilege AWS profile

Ask the AWS account administrator to assign you a dedicated, non-root IAM
Identity Center permission set/profile for staging. It needs the CloudFormation,
SAM artifact-bucket, Lambda, API Gateway, Cognito, DynamoDB, S3, CloudWatch Logs,
Secrets Manager (secret metadata only), and scoped IAM role creation/pass-role
permissions required by `infra/template.yaml`. Restrict role passing to the
PAWWARM Lambda and Scheduler roles and the appropriate AWS services. Do not
request administrator access, create IAM users/access keys, or use root.

Install AWS CLI v2 and configure the profile interactively:

```powershell
aws configure sso --profile pawwarm-staging
aws sso login --profile pawwarm-staging
$env:AWS_PROFILE = "pawwarm-staging"
$env:AWS_REGION = "ap-south-1"
```

Check the caller:

```powershell
aws sts get-caller-identity --profile pawwarm-staging --region ap-south-1
```

Expected: an account ID and an assumed-role ARN for the approved staging
permission set. Stop if the command fails or the ARN ends with `:root`.
`scripts/deploy-staging.ps1` repeats this check and rejects root.

Install SAM CLI, Python 3.11 or newer, and Node.js/npm. From the repository root,
verify the local tool versions:

```powershell
aws --version
sam --version
.\.venv\Scripts\python.exe --version
node --version
npm --version
```

## 2. Create the required rate-limit secret

In the AWS Console, switch to **ap-south-1** and open **Secrets Manager**.
Choose **Store a new secret**, select **Other type of secret**, and enter a
high-entropy random salt as the secret value. Use a staging-only name such as
`pawwarm/staging/report-rate-limit-salt`. Do not reuse a password or AWS access
key. Never paste the value into chat, PowerShell commands, source files, SAM
configuration, frontend variables, or logs.

After creation, copy only the secret **ARN** for the deployment command. The
stack requires `RateLimitSecretArn` and marks it `NoEcho`; the Public API reads
the secret value at runtime and fails closed if it cannot retrieve it.

## 3. Create the Amplify app and record its origin

Create/connect the staging frontend in AWS Amplify Hosting before deploying the
backend so you know the exact HTTPS origin. It should look like
`https://<branch>.<app-id>.amplifyapp.com`, with no path or trailing slash.
Use that exact origin as `AmplifyFrontendOrigin`; the SAM parameter is required
and does not default to a wildcard. The template also permits local development
at `http://localhost:5173`.

The current frontend uses Cognito's direct user-pool API flows and does not
redirect to a hosted UI, so callback/logout URLs are not used by the current
application. Do not enable a hosted UI or federation without implementing and
testing that flow. If hosted UI is enabled later, register exact HTTPS callback
and sign-out URLs for each environment in the Cognito app client, enable the
authorization-code flow with PKCE and only required scopes, and configure the
frontend redirect handling to match. Do not add a client secret to a browser
app.

## 4. Run preflight without deploying

From the repository root, run the preflight with the authenticated profile and
staging values. Omitting `-Deploy` guarantees that it will not call `sam deploy`:

```powershell
.\scripts\deploy-staging.ps1 `
  -Profile pawwarm-staging `
  -RateLimitSecretArn "arn:aws:secretsmanager:ap-south-1:123456789012:secret:pawwarm/staging/report-rate-limit-salt-AbCdEf" `
  -AmplifyFrontendOrigin "https://main.exampleapp.amplifyapp.com"
```

Replace the example account ID, secret ARN, and Amplify origin with your own
staging values. The script does not display the secret ARN value. Expected:
Python compilation, backend tests, SAM lint validation/build, frontend tests, and
the frontend production build all succeed; the final message says no deployment
was requested.

The non-secret root `samconfig.toml` defaults the stack to `pawwarm-staging`,
region to `ap-south-1`, `RefreshCities` to `Bangalore`, IAM capabilities, and
change-set confirmation. It contains no secret ARN or secret value. The
deployment script always passes the required secret ARN and exact frontend
origin at invocation time.

## 5. Deploy the backend to staging

Only when preflight succeeds and you are ready to create/update the staging
stack, add `-Deploy`:

```powershell
.\scripts\deploy-staging.ps1 `
  -Profile pawwarm-staging `
  -RateLimitSecretArn "arn:aws:secretsmanager:ap-south-1:123456789012:secret:pawwarm/staging/report-rate-limit-salt-AbCdEf" `
  -AmplifyFrontendOrigin "https://main.exampleapp.amplifyapp.com" `
  -Deploy
```

Review the printed profile, region, stack, city, origin, and confirmation
settings. Type `DEPLOY pawwarm-staging` when prompted. SAM then creates a
CloudFormation change set and asks for its own confirmation; review and approve
that change set in the terminal. Do not use `--no-confirm-changeset`.
If anything differs from the intended staging configuration, answer no or
cancel.

On success, the script prints the API URL, region, Cognito User Pool ID,
Cognito app-client ID, DynamoDB table name, photo bucket, and evidence prefix.
It does not print the Secrets Manager value.

## 6. Validate IAM and wait for GSI3

Run IAM Access Analyzer policy validation on the three deployed inline runtime
policies before loading real staging data or promoting the stack. The policies
are resolved in the deployed roles, so export each one without displaying it:

```powershell
$rolePolicies = @(
  @{ LogicalId = "AppApiExecutionRole"; PolicyName = "PawWarmAppApiRuntime"; File = "pawwarm-app-policy.json" },
  @{ LogicalId = "PublicApiExecutionRole"; PolicyName = "PawWarmPublicApiRuntime"; File = "pawwarm-public-policy.json" },
  @{ LogicalId = "ScheduledRefreshExecutionRole"; PolicyName = "PawWarmScheduledRefreshRuntime"; File = "pawwarm-refresh-policy.json" }
)
foreach ($entry in $rolePolicies) {
  $roleName = aws cloudformation describe-stack-resource `
    --stack-name pawwarm-staging `
    --logical-resource-id $entry.LogicalId `
    --profile pawwarm-staging --region ap-south-1 `
    --query StackResourceDetail.PhysicalResourceId --output text
  if ($LASTEXITCODE -ne 0) { throw "Could not resolve $($entry.LogicalId)." }
  $policyJson = aws iam get-role-policy `
    --role-name $roleName --policy-name $entry.PolicyName `
    --profile pawwarm-staging --region ap-south-1 `
    --query PolicyDocument --output json
  if ($LASTEXITCODE -ne 0) { throw "Could not read $($entry.PolicyName)." }
  $policyPath = Join-Path $env:TEMP $entry.File
  [System.IO.File]::WriteAllText($policyPath, $policyJson, [System.Text.UTF8Encoding]::new($false))
  aws accessanalyzer validate-policy `
    --policy-document "file://$policyPath" `
    --policy-type IDENTITY_POLICY `
    --region ap-south-1 --profile pawwarm-staging
  if ($LASTEXITCODE -ne 0) { throw "Access Analyzer validation failed for $($entry.PolicyName)." }
}
```

Expected: Access Analyzer returns a validation result for each policy. Review all
errors, warnings, and suggestions; do not treat an unreviewed warning as an
approval. Delete the temporary policy JSON files after review:

```powershell
Remove-Item "$env:TEMP\pawwarm-app-policy.json", "$env:TEMP\pawwarm-public-policy.json", "$env:TEMP\pawwarm-refresh-policy.json"
```

Before migrating volunteer history, wait until the table's GSI3 reports
`ACTIVE`. Retrieve the table name printed by the deployment script and check:

```powershell
$tableName = "REPLACE_WITH_PawWarmTableName_OUTPUT"
aws dynamodb describe-table `
  --table-name $tableName --profile pawwarm-staging --region ap-south-1 `
  --query "Table.GlobalSecondaryIndexes[?IndexName=='GSI3'].IndexStatus | [0]" `
  --output text
```

Repeat until the result is `ACTIVE`. Then run the volunteer task migration in
preview mode and review its counts before applying:

```powershell
& .\.venv\Scripts\python.exe backend\scripts\backfill_volunteer_task_index.py --table-name $tableName
& .\.venv\Scripts\python.exe backend\scripts\backfill_volunteer_task_index.py --table-name $tableName --apply
```

Backfill active QR records created before the new community index was added.
GSI2 already exists; the QR migration also defaults to a read-only preview:

```powershell
& .\.venv\Scripts\python.exe backend\scripts\backfill_community_qr_index.py --table-name $tableName
& .\.venv\Scripts\python.exe backend\scripts\backfill_community_qr_index.py --table-name $tableName --apply
```

Run neither migration against production from this guide. The scripts use
conditional updates and are safe to rerun, but migration permissions should be
granted only to the separate staging operator identity. Lambda roles do not
receive `dynamodb:Scan`.

## 7. Configure the local and Amplify frontend

Populate a Git-ignored local frontend environment from CloudFormation outputs:

```powershell
.\scripts\export-staging-frontend-env.ps1 -Profile pawwarm-staging
```

Expected: `frontend/.env.staging.local` is written with only `VITE_API_URL`,
`VITE_DEFAULT_CITY=Bangalore`, Cognito region/pool/client IDs, and
`VITE_DEMO_MODE=false`. It contains no AWS credentials, client secret, or
Secrets Manager value. The script refuses to write unless Git ignores the file.
Do not rename it to a tracked file or commit it.

For Amplify Hosting, copy those same public values into the app's environment
variables and trigger a new build/deploy. `VITE_` variables are embedded in
browser assets and must never contain secrets. Configure the Amplify origin to
match the exact origin passed to SAM. Confirm the Cognito User Pool app client
has no client secret and the API uses the ID token as
`Authorization: Bearer <id-token>`.

Local production build:

```powershell
Push-Location frontend
npm run test
npm run build
Pop-Location
```

## 8. Run staging end-to-end checks

Use staging-only accounts and data:

1. Sign up, confirm email, sign in, refresh the ID token, and sign out.
2. Verify an unauthenticated request to a protected route is rejected.
3. Register a community as its maintainer and create a shelter.
4. Open **Manage QR codes**, refresh the browser, and verify the active QR is
   recovered for the owner. Verify another maintainer cannot list it.
5. Revoke the QR and confirm public lookup/report submission reject it. Verify
   another maintainer cannot revoke it, and the token is not in logs.
6. Create a replacement QR, submit an anonymous public report, then verify or
   reject it as the owning maintainer.
7. Verify public community/QR views show rounded coordinates only.
8. Test volunteer task claim conflicts, start, JPEG evidence presign/upload,
   completion, maintainer confirmation, and volunteer task recovery after
   refresh.
9. Check scheduled refresh logs, score persistence, Bangalore city handling,
   and idempotent daily inspection tasks. Do not treat forecast values as
   measured weather.
10. Review CloudWatch logs, API throttling, secret retrieval failure behavior,
    S3 privacy, and IAM Access Analyzer findings.

SAM validation, Moto tests, and local builds are not proof of live AWS
functionality. Do not promote staging until the checks above have been
performed and reviewed.
