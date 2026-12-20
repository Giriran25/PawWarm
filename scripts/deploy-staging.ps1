[CmdletBinding()]
param(
    [string]$Profile = "default",
    [string]$RateLimitSecretArn,
    [string]$AmplifyFrontendOrigin,
    [switch]$Deploy
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$Region = "ap-south-1"
$StackName = "pawwarm-staging"
$RefreshCities = "Bangalore"
$RepositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

function Require-Command {
    param([Parameter(Mandatory = $true)][string]$Name)
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Required command '$Name' was not found on PATH."
    }
}

foreach ($CommandName in @("aws", "sam", "node", "npm")) {
    Require-Command $CommandName
}

$Python = Join-Path $RepositoryRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    Require-Command "python"
    $Python = (Get-Command "python").Source
}
$PythonVersion = & $Python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
if ($LASTEXITCODE -ne 0) {
    throw "Python could not be started."
}
$VersionParts = $PythonVersion -split "\."
if ([int]$VersionParts[0] -ne 3 -or [int]$VersionParts[1] -lt 11) {
    throw "Python 3.11 or newer is required; found $PythonVersion."
}

$TemplatePath = Join-Path $RepositoryRoot "infra\template.yaml"
$TemplateText = Get-Content -Raw -Path $TemplatePath
$SecretParameter = [regex]::Match(
    $TemplateText,
    "(?ms)^  RateLimitSecretArn:\s*\r?\n(?<block>.*?)(?=^  [A-Za-z][A-Za-z0-9]+:\s*$|\z)"
)
if (-not $SecretParameter.Success -or
    $SecretParameter.Groups["block"].Value -notmatch "(?m)^\s{4}Type:\s+String\s*$" -or
    $SecretParameter.Groups["block"].Value -notmatch "(?m)^\s{4}NoEcho:\s+true\s*$" -or
    $SecretParameter.Groups["block"].Value -match "(?m)^\s{4}Default:") {
    throw "SAM template must keep RateLimitSecretArn required and NoEcho, without a default."
}
if ($TemplateText -notmatch "(?m)^  AmplifyFrontendOrigin:\s*$") {
    throw "SAM template must declare AmplifyFrontendOrigin as a deployment parameter."
}
if ($TemplateText -notmatch "(?ms)^\s{2}RefreshCities:\s*\r?\n\s+Type:\s+CommaDelimitedList\r?\n\s+Default:\s+Bangalore\b") {
    throw "SAM template must default RefreshCities to Bangalore."
}
if ((Get-Content (Join-Path $RepositoryRoot "frontend\.env.example") -Raw) -notmatch "(?m)^VITE_DEMO_MODE=false\s*$") {
    throw "frontend/.env.example must keep VITE_DEMO_MODE=false."
}

$CallerArn = & aws sts get-caller-identity `
    --profile $Profile `
    --region $Region `
    --query Arn `
    --output text 2>$null
if ($LASTEXITCODE -ne 0 -or -not $CallerArn -or $CallerArn -eq "None") {
    throw "AWS profile '$Profile' is not authenticated. Log in with AWS SSO and retry."
}
if ($CallerArn -match ":root$") {
    throw "Root-account deployment is prohibited. Use a least-privilege IAM Identity Center role."
}

Write-Host "Preflight identity check passed for an authenticated non-root profile."
Write-Host "Using Python $PythonVersion."

Push-Location $RepositoryRoot
try {
    & $Python -m compileall -q backend
    if ($LASTEXITCODE -ne 0) { throw "Python compilation failed." }

    & $Python -m pytest backend\tests\ -v
    if ($LASTEXITCODE -ne 0) { throw "Backend tests failed." }

    & sam validate --lint --template-file infra\template.yaml
    if ($LASTEXITCODE -ne 0) { throw "SAM validation failed." }

    & sam build --template-file infra\template.yaml
    if ($LASTEXITCODE -ne 0) { throw "SAM build failed." }

    Push-Location (Join-Path $RepositoryRoot "frontend")
    try {
        & npm run test
        if ($LASTEXITCODE -ne 0) { throw "Frontend tests failed." }

        & npm run build
        if ($LASTEXITCODE -ne 0) { throw "Frontend production build failed." }
    }
    finally {
        Pop-Location
    }
}
finally {
    Pop-Location
}

if (-not $Deploy) {
    Write-Host "Preflight complete. No AWS deployment was requested."
    Write-Host "To deploy, rerun with -Deploy, -RateLimitSecretArn, and -AmplifyFrontendOrigin."
    exit 0
}

if (-not $RateLimitSecretArn -or $RateLimitSecretArn -notmatch "^arn:aws:secretsmanager:ap-south-1:\d{12}:secret:[A-Za-z0-9/_+=.@-]+$") {
    throw "Provide a valid ap-south-1 Secrets Manager ARN using -RateLimitSecretArn."
}
if (-not $AmplifyFrontendOrigin -or $AmplifyFrontendOrigin -notmatch "^https://[A-Za-z0-9.-]+$") {
    throw "Provide the exact HTTPS Amplify origin using -AmplifyFrontendOrigin (no path or wildcard)."
}

$VerifiedSecretArn = & aws secretsmanager describe-secret `
    --secret-id $RateLimitSecretArn `
    --profile $Profile `
    --region $Region `
    --query ARN `
    --output text 2>$null
if ($LASTEXITCODE -ne 0 -or -not $VerifiedSecretArn -or $VerifiedSecretArn -eq "None") {
    throw "The configured Secrets Manager ARN could not be verified using profile '$Profile'."
}

Write-Host ""
Write-Host "Staging deployment configuration"
Write-Host "  Profile:                  $Profile"
Write-Host "  Region:                   $Region"
Write-Host "  Stack:                    $StackName"
Write-Host "  RefreshCities:            $RefreshCities"
Write-Host "  AmplifyFrontendOrigin:    $AmplifyFrontendOrigin"
Write-Host "  RateLimitSecretArn:       verified (value not displayed)"
Write-Host "  Frontend demo mode:       false"
Write-Host "  Change-set confirmation:  enabled"
Write-Host ""

$Confirmation = Read-Host "Type DEPLOY $StackName to continue"
if ($Confirmation -cne "DEPLOY $StackName") {
    Write-Host "Deployment cancelled. No sam deploy command was run."
    exit 0
}

$DeployArguments = @(
    "deploy",
    "--profile", $Profile,
    "--region", $Region,
    "--stack-name", $StackName,
    "--capabilities", "CAPABILITY_IAM",
    "--resolve-s3",
    "--confirm-changeset",
    "--parameter-overrides",
    "RateLimitSecretArn=$RateLimitSecretArn",
    "AmplifyFrontendOrigin=$AmplifyFrontendOrigin",
    "RefreshCities=$RefreshCities"
)
& sam @DeployArguments
if ($LASTEXITCODE -ne 0) {
    throw "SAM deployment failed or was cancelled."
}

$OutputJson = & aws cloudformation describe-stacks `
    --stack-name $StackName `
    --profile $Profile `
    --region $Region `
    --query "Stacks[0].Outputs" `
    --output json
if ($LASTEXITCODE -ne 0) {
    throw "Deployment succeeded, but CloudFormation outputs could not be retrieved."
}
$StackOutputs = $OutputJson | ConvertFrom-Json
Write-Host ""
Write-Host "Staging stack outputs"
foreach ($OutputKey in @(
    "PawWarmApiUrl",
    "PawWarmRegion",
    "PawWarmUserPoolId",
    "PawWarmUserPoolClientId",
    "PawWarmTableName",
    "PawWarmPhotoBucket",
    "PawWarmEvidencePrefix"
)) {
    $Output = $StackOutputs | Where-Object OutputKey -eq $OutputKey | Select-Object -First 1
    if ($Output) {
        Write-Host ("  {0}: {1}" -f $OutputKey, $Output.OutputValue)
    }
}
Write-Host ""
Write-Host "To write non-secret frontend settings from stack outputs, run:"
Write-Host "  .\scripts\export-staging-frontend-env.ps1 -Profile $Profile"
