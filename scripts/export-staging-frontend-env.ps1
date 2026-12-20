[CmdletBinding()]
param(
    [string]$Profile = "default",
    [string]$StackName = "pawwarm-staging",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$Region = "ap-south-1"
$RepositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$RelativeEnvPath = "frontend/.env.staging.local"
$EnvPath = Join-Path $RepositoryRoot ($RelativeEnvPath -replace "/", "\")

if (-not (Get-Command "aws" -ErrorAction SilentlyContinue)) {
    throw "AWS CLI was not found on PATH."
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
    throw "Root-account access is not allowed."
}

$IgnoreCheck = & git -C $RepositoryRoot check-ignore --quiet $RelativeEnvPath
if ($LASTEXITCODE -ne 0) {
    throw "$RelativeEnvPath is not ignored by Git; refusing to write local configuration."
}
if ((Test-Path $EnvPath) -and -not $Force) {
    throw "$RelativeEnvPath already exists. Pass -Force only if you intend to replace it."
}

$OutputJson = & aws cloudformation describe-stacks `
    --stack-name $StackName `
    --profile $Profile `
    --region $Region `
    --query "Stacks[0].Outputs" `
    --output json
if ($LASTEXITCODE -ne 0) {
    throw "Could not read outputs for CloudFormation stack '$StackName'."
}
$Outputs = $OutputJson | ConvertFrom-Json

function Get-RequiredOutput {
    param([Parameter(Mandatory = $true)][string]$Key)
    $Output = $Outputs | Where-Object OutputKey -eq $Key | Select-Object -First 1
    if (-not $Output -or -not $Output.OutputValue) {
        throw "CloudFormation output '$Key' is missing."
    }
    return [string]$Output.OutputValue
}

$ApiUrl = Get-RequiredOutput "PawWarmApiUrl"
$UserPoolId = Get-RequiredOutput "PawWarmUserPoolId"
$ClientId = Get-RequiredOutput "PawWarmUserPoolClientId"
$OutputRegion = Get-RequiredOutput "PawWarmRegion"
if ($OutputRegion -ne $Region) {
    throw "The stack output region does not match the staging region."
}

$Lines = @(
    "# Generated from CloudFormation outputs; contains public frontend configuration only.",
    "VITE_API_URL=$ApiUrl",
    "VITE_DEFAULT_CITY=Bangalore",
    "VITE_COGNITO_REGION=$OutputRegion",
    "VITE_COGNITO_USER_POOL_ID=$UserPoolId",
    "VITE_COGNITO_CLIENT_ID=$ClientId",
    "VITE_DEMO_MODE=false"
)
[System.IO.File]::WriteAllLines(
    $EnvPath,
    $Lines,
    [System.Text.UTF8Encoding]::new($false)
)
Write-Host "Wrote non-secret frontend settings to $RelativeEnvPath (Git-ignored)."
Write-Host "No credentials or Secrets Manager values were read or written."
