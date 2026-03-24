# Secrets Management

This document describes how secrets and environment variables are managed in the AI Study Platform.

## Overview

All sensitive credentials are stored in AWS Secrets Manager with automatic rotation enabled. Environment-specific configuration is managed through AWS Systems Manager Parameter Store.

## Secret Types

### 1. Database Credentials

**Secret Name**: `ai-study-platform/{environment}/database`

Automatically created by CDK when deploying the database stack. Contains:
- `username`: Database username
- `password`: Database password (auto-rotated every 30 days)
- `host`: Database endpoint
- `port`: Database port (5432)
- `dbname`: Database name

### 2. OpenAI API Key

**Secret Name**: `ai-study-platform/{environment}/openai-api-key`

Used for:
- Generating embeddings
- LLM inference for RAG queries
- Flashcard generation

### 3. Google OAuth Credentials

**Secret Name**: `ai-study-platform/{environment}/google-oauth`

Contains:
- `client_id`: Google OAuth client ID
- `client_secret`: Google OAuth client secret

### 4. JWT Secret

**Secret Name**: `ai-study-platform/{environment}/jwt-secret`

Used for signing and verifying JWT tokens for user authentication.

### 5. Encryption Key

**Secret Name**: `ai-study-platform/{environment}/encryption-key`

Used for encrypting sensitive user data at the application level.

### 6. Sentry DSN (Optional)

**Secret Name**: `ai-study-platform/{environment}/sentry-dsn`

Used for error tracking and monitoring.

## Setup Instructions

### Initial Setup

1. Run the setup script:
```bash
./scripts/setup-secrets.sh staging
```

2. Follow the prompts to enter each secret value.

3. Verify secrets were created:
```bash
aws secretsmanager list-secrets --region us-east-1 | grep ai-study-platform
```

### Accessing Secrets in Code

```python
import boto3
import json

def get_secret(secret_name: str) -> dict:
    """Retrieve secret from AWS Secrets Manager."""
    client = boto3.client('secretsmanager')
    response = client.get_secret_value(SecretId=secret_name)
    return json.loads(response['SecretString'])

# Example usage
db_secret = get_secret('ai-study-platform/staging/database')
connection_string = f"postgresql://{db_secret['username']}:{db_secret['password']}@{db_secret['host']}/{db_secret['dbname']}"
```

### Accessing Secrets in Lambda

Lambda functions automatically have IAM permissions to read secrets. Use the helper function in `api/secrets.py`:

```python
from api.secrets import get_secret

openai_key = get_secret('ai-study-platform/staging/openai-api-key')
```

## Automatic Secret Rotation

### Database Credentials

Database credentials are automatically rotated every 30 days using AWS Secrets Manager rotation.

**Setup**:
1. Deploy the rotation Lambda function (included in infrastructure)
2. Enable rotation:
```bash
aws secretsmanager rotate-secret \
  --secret-id ai-study-platform/staging/database \
  --rotation-lambda-arn arn:aws:lambda:us-east-1:ACCOUNT:function:secret-rotation \
  --rotation-rules AutomaticallyAfterDays=30
```

### API Keys

API keys (OpenAI, Google OAuth) should be rotated manually:
1. Generate new key in provider console
2. Update secret in AWS Secrets Manager
3. Test application functionality
4. Revoke old key in provider console

## Environment Variables

Non-sensitive configuration is stored in AWS Systems Manager Parameter Store:

### Parameters

- `/ai-study-platform/{environment}/api-url`: API Gateway URL
- `/ai-study-platform/{environment}/frontend-url`: Frontend URL
- `/ai-study-platform/{environment}/log-level`: Logging level (INFO, DEBUG, ERROR)
- `/ai-study-platform/{environment}/max-upload-size`: Maximum file upload size
- `/ai-study-platform/{environment}/cache-ttl`: Cache TTL in seconds

### Setting Parameters

```bash
aws ssm put-parameter \
  --name /ai-study-platform/staging/log-level \
  --value INFO \
  --type String \
  --overwrite
```

### Reading Parameters in Code

```python
import boto3

def get_parameter(parameter_name: str) -> str:
    """Retrieve parameter from Systems Manager."""
    client = boto3.client('ssm')
    response = client.get_parameter(Name=parameter_name)
    return response['Parameter']['Value']

log_level = get_parameter('/ai-study-platform/staging/log-level')
```

## GitHub Actions Secrets

The following secrets must be configured in GitHub repository settings:

### Repository Secrets

- `AWS_ROLE_ARN`: IAM role ARN for GitHub Actions OIDC
- `ALERT_EMAIL`: Email for CloudWatch alarms
- `SLACK_WEBHOOK`: Slack webhook for deployment notifications

### Environment Secrets (per environment)

**Staging**:
- `DATABASE_URL`: Database connection string
- `API_URL`: API Gateway URL
- `CLOUDFRONT_DISTRIBUTION_ID`: CloudFront distribution ID

**Production**:
- `DATABASE_URL`: Database connection string
- `API_URL`: API Gateway URL
- `CLOUDFRONT_DISTRIBUTION_ID`: CloudFront distribution ID

## Security Best Practices

1. **Never commit secrets to version control**
   - Use `.env.example` for templates
   - Add `.env` to `.gitignore`

2. **Use least privilege IAM policies**
   - Grant only necessary permissions to access secrets
   - Use resource-based policies to restrict access

3. **Enable CloudTrail logging**
   - Monitor all secret access
   - Set up alerts for unusual access patterns

4. **Rotate secrets regularly**
   - Database credentials: every 30 days (automatic)
   - API keys: every 90 days (manual)
   - JWT secrets: every 180 days (manual)

5. **Use encryption at rest**
   - All secrets encrypted with AWS KMS
   - Use customer-managed keys for production

6. **Audit secret access**
   - Review CloudTrail logs monthly
   - Set up alerts for failed access attempts

## Troubleshooting

### Secret Not Found

```bash
# List all secrets
aws secretsmanager list-secrets --region us-east-1

# Check secret details
aws secretsmanager describe-secret --secret-id ai-study-platform/staging/database
```

### Permission Denied

Verify IAM role has the required permissions:
```json
{
  "Effect": "Allow",
  "Action": [
    "secretsmanager:GetSecretValue",
    "secretsmanager:DescribeSecret"
  ],
  "Resource": "arn:aws:secretsmanager:*:*:secret:ai-study-platform/*"
}
```

### Rotation Failed

Check rotation Lambda logs:
```bash
aws logs tail /aws/lambda/secret-rotation --follow
```

## References

- [AWS Secrets Manager Documentation](https://docs.aws.amazon.com/secretsmanager/)
- [AWS Systems Manager Parameter Store](https://docs.aws.amazon.com/systems-manager/latest/userguide/systems-manager-parameter-store.html)
- [Secret Rotation Best Practices](https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotating-secrets.html)
