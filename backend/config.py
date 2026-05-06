"""
Backend configuration — loads from project root .env file.
"""

import sys
from pathlib import Path
from typing import Optional
from functools import lru_cache

from pydantic_settings import BaseSettings

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DOTENV_PATH = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    # Database (NeonDB)
    neon_database_url: str
    database_pool_min_size: int = 5
    database_pool_max_size: int = 20
    database_timeout: int = 10

    # AWS Bedrock
    aws_region: str = "us-east-1"
    aws_access_key_id: Optional[str] = None
    aws_secret_access_key: Optional[str] = None
    bedrock_orchestrator_model: str = "anthropic.claude-opus-4-7"
    bedrock_kyc_model: str = "anthropic.claude-sonnet-4-6"
    bedrock_financial_model: str = "anthropic.claude-sonnet-4-6"
    bedrock_agent_timeout: int = 30

    # Upstash Redis
    upstash_redis_rest_url: Optional[str] = None
    upstash_redis_rest_token: Optional[str] = None

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    rate_limit_default: int = 100
    rate_limit_window: int = 60

    # App
    app_name: str = "India Geo SaaS Platform"
    app_version: str = "0.1.0"
    log_level: str = "INFO"

    class Config:
        env_file = str(DOTENV_PATH)
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
