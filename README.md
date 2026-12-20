# PAWWARM

PAWWARM is a cold-night community-animal triage platform. It provides
maintainer-managed communities and shelters, public QR observations, winter
attention scores, volunteer task lifecycles, and private S3 photo evidence.

## Backend

- Python 3.11 and boto3
- API Gateway HTTP API
- Cognito JWT authentication
- DynamoDB single-table storage
- Private S3 evidence bucket
- AWS SAM infrastructure

## Local validation

```powershell
python -m compileall -q backend
pytest backend/tests/ -v
git diff --check
sam validate --lint --template-file infra/template.yaml
sam build --template-file infra/template.yaml
```

Do not run SAM deployment or CloudFormation deployment commands with the current
root AWS identity. Use a dedicated deployment identity with scoped permissions
for a future deployment.

The API contract is documented in `docs/api.md`. DynamoDB key design and access
patterns are documented in `docs/database.md`. Member 3's backend integration,
configuration requirements, and remaining limitations are recorded in
`docs/member3-integration.md`.