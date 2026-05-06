# Configuration Module

This module provides centralized configuration management for the India Geo SaaS Platform using Pydantic Settings with support for environment variables, `.env` files, and AWS Secrets Manager.

## Features

- **Type-safe configuration**: All settings are validated using Pydantic models
- **Environment variable support**: Load configuration from environment variables
- **`.env` file support**: Load configuration from `.env` files using `python-dotenv`
- **AWS Secrets Manager integration**: Securely load production secrets from AWS Secrets Manager
- **Validation**: Automatic validation of configuration values with helpful error messages
- **Caching**: Settings are cached for performance using `@lru_cache`

## Usage

### Basic Usage

```python
from config import get_settings

# Get application settings (cached)
settings = get_settings()

# Access configuration values
print(settings.app_name)  # "India Geo SaaS Platform"
print(settings.api_port)  # 8000
print(settings.neon_database_url)  # PostgreSQL connection URL
```

### Using Specific Settings Groups

```python
from config import get_settings

settings = get_settings()

# Get database settings
db_settings = settings.database_settings
print(db_settings.database_pool_min_size)  # 5
print(db_settings.database_pool_max_size)  # 20

# Get Bedrock settings
bedrock_settings = settings.bedrock_settings
print(bedrock_settings.bedrock_orchestrator_model)  # "anthropic.claude-opus-4-7"
```

### Environment Detection

```python
from config import get_settings

settings = get_settings()

if settings.is_production:
    print("Running in production mode")
elif settings.is_development:
    print("Running in development mode")
```

## Configuration Sources

Configuration values are loaded in the following order (later sources override earlier ones):

1. **Default values** defined in the Pydantic models
2. **`.env` file** in the project root
3. **Environment variables** (case-insensitive)
4. **AWS Secrets Manager** (if enabled in production)

## Environment Variables

All configuration values can be set via environment variables. See `.env.example` for a complete list of available variables.

### Required Variables

The following variables are required and must be set:

- `NEON_DATABASE_URL`: PostgreSQL connection URL for NeonDB
- `AWS_ACCESS_KEY_ID`: AWS access key ID
- `AWS_SECRET_ACCESS_KEY`: AWS secret access key
- `LANGFUSE_PUBLIC_KEY`: LangFuse public key
- `LANGFUSE_SECRET_KEY`: LangFuse secret key

### Optional Variables

All other variables have sensible defaults and are optional.

## AWS Secrets Manager Integration

For production deployments, sensitive credentials should be stored in AWS Secrets Manager instead of environment variables.

### Enabling Secrets Manager

Set the following environment variables:

```bash
AWS_SECRETS_MANAGER_ENABLED=true
AWS_SECRET_NAME=india-geo-saas/prod
```

### Secret Format

The secret in AWS Secrets Manager should be a JSON object with the following structure:

```json
{
  "neon_database_url": "postgresql://user:password@host:5432/database",
  "aws_access_key_id": "your_access_key_id",
  "aws_secret_access_key": "your_secret_access_key",
  "langfuse_public_key": "your_langfuse_public_key",
  "langfuse_secret_key": "your_langfuse_secret_key",
  "redis_url": "redis://production-redis:6379/0"
}
```

### Creating a Secret

Use the AWS CLI to create a secret:

```bash
aws secretsmanager create-secret \
  --name india-geo-saas/prod \
  --description "Production secrets for India Geo SaaS Platform" \
  --secret-string file://secrets.json \
  --region us-east-1
```

### Updating a Secret

```bash
aws secretsmanager update-secret \
  --secret-id india-geo-saas/prod \
  --secret-string file://secrets.json \
  --region us-east-1
```

## Configuration Validation

All configuration values are validated when settings are loaded. Invalid values will raise a `ValidationError` with a helpful error message.

### Example Validation Errors

```python
# Invalid log level
LOG_LEVEL=INVALID  # Raises: log_level must be one of ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']

# Invalid pool size
DATABASE_POOL_MIN_SIZE=20
DATABASE_POOL_MAX_SIZE=10  # Raises: database_pool_max_size (10) must be >= database_pool_min_size (20)

# Invalid environment
APP_ENVIRONMENT=testing  # Raises: app_environment must be one of ['development', 'staging', 'production']

# Invalid inclusion score weights
INCLUSION_SCORE_WEIGHTS_BRANCH=0.5
INCLUSION_SCORE_WEIGHTS_ATM=0.3
INCLUSION_SCORE_WEIGHTS_PMJDY=0.3  # Raises: Inclusion score weights must sum to 1.0, got 1.1
```

## Configuration Groups

Settings are organized into logical groups:

### DatabaseSettings
- `neon_database_url`: PostgreSQL connection URL
- `database_pool_min_size`: Minimum connection pool size (default: 5)
- `database_pool_max_size`: Maximum connection pool size (default: 20)
- `database_timeout`: Query timeout in seconds (default: 10)

### AWSBedrockSettings
- `aws_region`: AWS region (default: "us-east-1")
- `aws_access_key_id`: AWS access key ID
- `aws_secret_access_key`: AWS secret access key
- `bedrock_orchestrator_model`: Model for orchestrator agent
- `bedrock_kyc_model`: Model for KYC agent
- `bedrock_financial_model`: Model for financial inclusion agent
- `bedrock_agent_timeout`: Agent timeout in seconds (default: 30)

### APISettings
- `api_host`: API server host (default: "0.0.0.0")
- `api_port`: API server port (default: 8000)
- `api_workers`: Number of worker processes (default: 4)
- `api_reload`: Enable auto-reload for development (default: False)

### AuthenticationSettings
- `api_key_hash_algorithm`: Algorithm for API key hashing (default: "bcrypt")
- `rate_limit_default`: Default rate limit (default: 100 req/min)
- `rate_limit_premium`: Premium rate limit (default: 1000 req/min)
- `rate_limit_burst`: Burst allowance (default: 20 req/sec)
- `rate_limit_window`: Rate limit window in seconds (default: 60)

### CachingSettings
- `redis_url`: Redis connection URL
- `cache_pincode_ttl`: Pincode cache TTL in seconds (default: 86400)
- `cache_district_score_ttl`: District score cache TTL (default: 21600)
- `cache_rbi_zone_ttl`: RBI zone cache TTL (default: 0 = no expiry)

### ObservabilitySettings
- `langfuse_public_key`: LangFuse public key
- `langfuse_secret_key`: LangFuse secret key
- `langfuse_host`: LangFuse host URL
- `log_level`: Logging level (default: "INFO")
- `log_format`: Log format (default: "json")

### SecuritySettings
- `tls_enabled`: Enable TLS/SSL (default: True)
- `ssl_cert_path`: Path to SSL certificate
- `ssl_key_path`: Path to SSL private key

### FuzzyMatchingSettings
- `fuzzy_match_threshold`: Minimum confidence threshold (default: 0.7)
- `fuzzy_match_max_alternatives`: Max alternative matches (default: 5)

### FinancialInclusionSettings
- `unbanked_zone_threshold`: Threshold for unbanked zones (default: 0.5)
- `inclusion_score_weights_branch`: Branch density weight (default: 0.4)
- `inclusion_score_weights_atm`: ATM density weight (default: 0.3)
- `inclusion_score_weights_pmjdy`: PMJDY coverage weight (default: 0.3)

## Testing

For testing, you can override settings by setting environment variables or creating a `.env.test` file:

```python
import os
from config import get_settings

# Override settings for testing
os.environ["APP_ENVIRONMENT"] = "development"
os.environ["DEBUG"] = "true"
os.environ["DATABASE_POOL_MAX_SIZE"] = "5"

settings = get_settings()
assert settings.is_development
assert settings.debug
```

## Security Best Practices

1. **Never commit `.env` files**: Add `.env` to `.gitignore`
2. **Use AWS Secrets Manager in production**: Enable `AWS_SECRETS_MANAGER_ENABLED=true`
3. **Rotate credentials regularly**: Update secrets in AWS Secrets Manager
4. **Use IAM roles when possible**: Avoid hardcoding AWS credentials
5. **Restrict secret access**: Use IAM policies to limit who can read secrets
6. **Enable TLS/SSL**: Set `TLS_ENABLED=true` in production
7. **Use strong API keys**: Generate cryptographically secure API keys

## Troubleshooting

### Settings not loading from .env file

Ensure the `.env` file is in the project root directory and contains valid key-value pairs:

```bash
# Correct format
NEON_DATABASE_URL=postgresql://user:password@host:5432/database

# Incorrect format (missing equals sign)
NEON_DATABASE_URL postgresql://user:password@host:5432/database
```

### AWS Secrets Manager connection fails

Check that:
1. AWS credentials are valid
2. The secret exists in the specified region
3. IAM permissions allow `secretsmanager:GetSecretValue`
4. Network connectivity to AWS Secrets Manager is available

### Validation errors on startup

Read the error message carefully - it will indicate which setting is invalid and why. Common issues:
- Missing required environment variables
- Invalid value types (e.g., string instead of integer)
- Values outside allowed ranges
- Conflicting settings (e.g., max < min)

## Examples

### Development Setup

```bash
# .env file for development
APP_ENVIRONMENT=development
DEBUG=true
API_RELOAD=true
TLS_ENABLED=false
NEON_DATABASE_URL=postgresql://dev:dev@localhost:5432/india_geo_dev
AWS_ACCESS_KEY_ID=dev_key
AWS_SECRET_ACCESS_KEY=dev_secret
LANGFUSE_PUBLIC_KEY=dev_public
LANGFUSE_SECRET_KEY=dev_secret
```

### Production Setup

```bash
# .env file for production (minimal - secrets in AWS Secrets Manager)
APP_ENVIRONMENT=production
DEBUG=false
AWS_REGION=us-east-1
AWS_SECRETS_MANAGER_ENABLED=true
AWS_SECRET_NAME=india-geo-saas/prod
TLS_ENABLED=true
SSL_CERT_PATH=/etc/ssl/certs/app.crt
SSL_KEY_PATH=/etc/ssl/private/app.key
```

### Docker Setup

```dockerfile
# Dockerfile
FROM python:3.11-slim

WORKDIR /app

# Copy requirements and install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Environment variables can be set in docker-compose.yml or passed at runtime
ENV APP_ENVIRONMENT=production
ENV AWS_SECRETS_MANAGER_ENABLED=true

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

```yaml
# docker-compose.yml
version: '3.8'

services:
  api:
    build: .
    ports:
      - "8000:8000"
    environment:
      - APP_ENVIRONMENT=production
      - AWS_REGION=us-east-1
      - AWS_SECRETS_MANAGER_ENABLED=true
      - AWS_SECRET_NAME=india-geo-saas/prod
    env_file:
      - .env
```
