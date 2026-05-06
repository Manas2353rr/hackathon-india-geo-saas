"""
Configuration settings module using Pydantic Settings.

This module provides environment variable management and AWS Secrets Manager
integration for production deployments.
"""

from typing import Optional
from pydantic import Field, field_validator, model_validator, PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict
import boto3
import json
from functools import lru_cache


class DatabaseSettings(BaseSettings):
    """Database configuration settings."""
    
    neon_database_url: PostgresDsn = Field(
        ...,
        description="PostgreSQL connection URL for NeonDB"
    )
    database_pool_min_size: int = Field(
        default=5,
        ge=1,
        description="Minimum database connection pool size"
    )
    database_pool_max_size: int = Field(
        default=20,
        ge=1,
        description="Maximum database connection pool size"
    )
    database_timeout: int = Field(
        default=10,
        ge=1,
        description="Database query timeout in seconds"
    )
    
    @field_validator("database_pool_max_size")
    @classmethod
    def validate_pool_size(cls, v: int, info) -> int:
        """Ensure max pool size is greater than min pool size."""
        if "database_pool_min_size" in info.data:
            min_size = info.data["database_pool_min_size"]
            if v < min_size:
                raise ValueError(
                    f"database_pool_max_size ({v}) must be >= "
                    f"database_pool_min_size ({min_size})"
                )
        return v


class AWSBedrockSettings(BaseSettings):
    """AWS Bedrock configuration settings."""
    
    aws_region: str = Field(
        default="us-east-1",
        description="AWS region for Bedrock services"
    )
    aws_access_key_id: Optional[str] = Field(
        default=None,
        description="AWS access key ID"
    )
    aws_secret_access_key: Optional[str] = Field(
        default=None,
        description="AWS secret access key"
    )
    bedrock_orchestrator_model: str = Field(
        default="anthropic.claude-opus-4-7",
        description="Bedrock model for orchestrator agent"
    )
    bedrock_kyc_model: str = Field(
        default="anthropic.claude-sonnet-4-6",
        description="Bedrock model for KYC agent"
    )
    bedrock_financial_model: str = Field(
        default="anthropic.claude-sonnet-4-6",
        description="Bedrock model for financial inclusion agent"
    )
    bedrock_agent_timeout: int = Field(
        default=30,
        ge=1,
        le=300,
        description="Agent invocation timeout in seconds"
    )


class AWSSecretsManagerSettings(BaseSettings):
    """AWS Secrets Manager configuration."""
    
    aws_secrets_manager_enabled: bool = Field(
        default=False,
        description="Enable AWS Secrets Manager for production secrets"
    )
    aws_secret_name: str = Field(
        default="india-geo-saas/prod",
        description="AWS Secrets Manager secret name"
    )


class APISettings(BaseSettings):
    """API server configuration settings."""
    
    api_host: str = Field(
        default="0.0.0.0",
        description="API server host"
    )
    api_port: int = Field(
        default=8000,
        ge=1,
        le=65535,
        description="API server port"
    )
    api_workers: int = Field(
        default=4,
        ge=1,
        description="Number of API worker processes"
    )
    api_reload: bool = Field(
        default=False,
        description="Enable auto-reload for development"
    )


class AuthenticationSettings(BaseSettings):
    """Authentication and rate limiting settings."""
    
    api_key_hash_algorithm: str = Field(
        default="bcrypt",
        description="Algorithm for API key hashing"
    )
    rate_limit_default: int = Field(
        default=100,
        ge=1,
        description="Default rate limit (requests per minute)"
    )
    rate_limit_premium: int = Field(
        default=1000,
        ge=1,
        description="Premium tier rate limit (requests per minute)"
    )
    rate_limit_burst: int = Field(
        default=20,
        ge=1,
        description="Burst allowance (requests in 1 second)"
    )
    rate_limit_window: int = Field(
        default=60,
        ge=1,
        description="Rate limit window in seconds"
    )


class SessionSettings(BaseSettings):
    """Session management settings."""
    
    session_ttl_minutes: int = Field(
        default=30,
        ge=1,
        description="Session time-to-live in minutes"
    )
    session_max_active: int = Field(
        default=10000,
        ge=1,
        description="Maximum number of active sessions"
    )


class CachingSettings(BaseSettings):
    """Caching configuration settings."""
    
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL (local fallback)"
    )
    upstash_redis_rest_url: Optional[str] = Field(
        default=None,
        description="Upstash Redis REST URL for serverless caching"
    )
    upstash_redis_rest_token: Optional[str] = Field(
        default=None,
        description="Upstash Redis REST token for authentication"
    )
    cache_pincode_ttl: int = Field(
        default=86400,
        ge=0,
        description="Pincode cache TTL in seconds (24 hours)"
    )
    cache_district_score_ttl: int = Field(
        default=21600,
        ge=0,
        description="District score cache TTL in seconds (6 hours)"
    )
    cache_rbi_zone_ttl: int = Field(
        default=0,
        ge=0,
        description="RBI zone cache TTL in seconds (0 = no expiry)"
    )


class ObservabilitySettings(BaseSettings):
    """Observability and logging settings."""
    
    langfuse_public_key: Optional[str] = Field(
        default=None,
        description="LangFuse public key"
    )
    langfuse_secret_key: Optional[str] = Field(
        default=None,
        description="LangFuse secret key"
    )
    langfuse_host: str = Field(
        default="https://cloud.langfuse.com",
        description="LangFuse host URL"
    )
    log_level: str = Field(
        default="INFO",
        description="Logging level"
    )
    log_format: str = Field(
        default="json",
        description="Log output format (json or text)"
    )
    
    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """Validate log level is one of the standard levels."""
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        v_upper = v.upper()
        if v_upper not in valid_levels:
            raise ValueError(
                f"log_level must be one of {valid_levels}, got {v}"
            )
        return v_upper


class MCPServerSettings(BaseSettings):
    """MCP Server configuration settings."""
    
    postgres_mcp_enabled: bool = Field(
        default=True,
        description="Enable PostgreSQL MCP server"
    )
    strands_mcp_enabled: bool = Field(
        default=True,
        description="Enable Strands Agents MCP server"
    )
    aws_docs_mcp_enabled: bool = Field(
        default=True,
        description="Enable AWS Documentation MCP server"
    )
    agentcore_mcp_enabled: bool = Field(
        default=True,
        description="Enable AgentCore MCP server"
    )


class SecuritySettings(BaseSettings):
    """Security configuration settings."""
    
    tls_enabled: bool = Field(
        default=True,
        description="Enable TLS/SSL"
    )
    ssl_cert_path: Optional[str] = Field(
        default=None,
        description="Path to SSL certificate file"
    )
    ssl_key_path: Optional[str] = Field(
        default=None,
        description="Path to SSL private key file"
    )


class ApplicationSettings(BaseSettings):
    """Application-level settings."""
    
    app_name: str = Field(
        default="India Geo SaaS Platform",
        description="Application name"
    )
    app_version: str = Field(
        default="0.1.0",
        description="Application version"
    )
    app_environment: str = Field(
        default="development",
        description="Application environment (development, staging, production)"
    )
    debug: bool = Field(
        default=False,
        description="Enable debug mode"
    )


class FuzzyMatchingSettings(BaseSettings):
    """Fuzzy matching configuration settings."""
    
    fuzzy_match_threshold: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        description="Minimum confidence threshold for fuzzy matches"
    )
    fuzzy_match_max_alternatives: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Maximum number of alternative matches to return"
    )


class FinancialInclusionSettings(BaseSettings):
    """Financial inclusion scoring configuration."""
    
    unbanked_zone_threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Threshold for identifying unbanked zones"
    )
    inclusion_score_weights_branch: float = Field(
        default=0.4,
        ge=0.0,
        le=1.0,
        description="Weight for branch density in inclusion score"
    )
    inclusion_score_weights_atm: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="Weight for ATM density in inclusion score"
    )
    inclusion_score_weights_pmjdy: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="Weight for PMJDY coverage in inclusion score"
    )
    
    @field_validator("inclusion_score_weights_pmjdy")
    @classmethod
    def validate_weights_sum(cls, v: float, info) -> float:
        """Ensure inclusion score weights sum to 1.0."""
        branch = info.data.get("inclusion_score_weights_branch", 0.0)
        atm = info.data.get("inclusion_score_weights_atm", 0.0)
        total = branch + atm + v
        if abs(total - 1.0) > 0.001:  # Allow small floating point errors
            raise ValueError(
                f"Inclusion score weights must sum to 1.0, got {total}"
            )
        return v


class Settings(BaseSettings):
    """Main application settings combining all configuration sections."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # Database settings
    neon_database_url: PostgresDsn
    database_pool_min_size: int = 5
    database_pool_max_size: int = 20
    database_timeout: int = 10
    
    # AWS Bedrock settings
    aws_region: str = "us-east-1"
    aws_access_key_id: Optional[str] = None
    aws_secret_access_key: Optional[str] = None
    bedrock_orchestrator_model: str = "anthropic.claude-opus-4-7"
    bedrock_kyc_model: str = "anthropic.claude-sonnet-4-6"
    bedrock_financial_model: str = "anthropic.claude-sonnet-4-6"
    bedrock_agent_timeout: int = 30
    
    # AWS Secrets Manager settings
    aws_secrets_manager_enabled: bool = False
    aws_secret_name: str = "india-geo-saas/prod"
    
    # API settings
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_workers: int = 4
    api_reload: bool = False
    
    # Authentication settings
    api_key_hash_algorithm: str = "bcrypt"
    rate_limit_default: int = 100
    rate_limit_premium: int = 1000
    rate_limit_burst: int = 20
    rate_limit_window: int = 60
    
    # Session settings
    session_ttl_minutes: int = 30
    session_max_active: int = 10000
    
    # Caching settings
    redis_url: str = "redis://localhost:6379/0"
    upstash_redis_rest_url: Optional[str] = None
    upstash_redis_rest_token: Optional[str] = None
    cache_pincode_ttl: int = 86400
    cache_district_score_ttl: int = 21600
    cache_rbi_zone_ttl: int = 0
    
    # Observability settings
    langfuse_public_key: Optional[str] = None
    langfuse_secret_key: Optional[str] = None
    langfuse_host: str = "https://cloud.langfuse.com"
    log_level: str = "INFO"
    log_format: str = "json"
    
    # MCP Server settings
    postgres_mcp_enabled: bool = True
    strands_mcp_enabled: bool = True
    aws_docs_mcp_enabled: bool = True
    agentcore_mcp_enabled: bool = True
    
    # Security settings
    tls_enabled: bool = True
    ssl_cert_path: Optional[str] = None
    ssl_key_path: Optional[str] = None
    
    # Application settings
    app_name: str = "India Geo SaaS Platform"
    app_version: str = "0.1.0"
    app_environment: str = "development"
    debug: bool = False
    
    # Fuzzy matching settings
    fuzzy_match_threshold: float = 0.7
    fuzzy_match_max_alternatives: int = 5
    
    # Financial inclusion settings
    unbanked_zone_threshold: float = 0.5
    inclusion_score_weights_branch: float = 0.4
    inclusion_score_weights_atm: float = 0.3
    inclusion_score_weights_pmjdy: float = 0.3
    
    @model_validator(mode='after')
    def validate_tls_configuration(self):
        """Validate TLS configuration - cert and key paths required when TLS enabled."""
        if self.tls_enabled and (not self.ssl_cert_path or not self.ssl_key_path):
            # Disable TLS if cert/key paths are not provided
            object.__setattr__(self, 'tls_enabled', False)
        return self
    
    @model_validator(mode='after')
    def validate_environment(self):
        """Validate app_environment is one of the allowed values."""
        valid_envs = ["development", "staging", "production"]
        if self.app_environment not in valid_envs:
            raise ValueError(
                f"app_environment must be one of {valid_envs}, got {self.app_environment}"
            )
        return self
    
    def load_from_secrets_manager(self) -> None:
        """
        Load secrets from AWS Secrets Manager when enabled.
        
        This method fetches secrets from AWS Secrets Manager and updates
        the configuration values. It should be called after initial
        configuration loading in production environments.
        
        Raises:
            boto3.exceptions.Boto3Error: If secrets cannot be retrieved
        """
        if not self.aws_secrets_manager_enabled:
            return
        
        try:
            # Create Secrets Manager client
            session = boto3.session.Session()
            client = session.client(
                service_name="secretsmanager",
                region_name=self.aws_region,
                aws_access_key_id=self.aws_access_key_id,
                aws_secret_access_key=self.aws_secret_access_key
            )
            
            # Retrieve secret value
            response = client.get_secret_value(SecretId=self.aws_secret_name)
            
            # Parse secret JSON
            if "SecretString" in response:
                secrets = json.loads(response["SecretString"])
                
                # Update configuration with secrets
                # Database secrets
                if "neon_database_url" in secrets:
                    self.neon_database_url = secrets["neon_database_url"]
                
                # AWS credentials
                if "aws_access_key_id" in secrets:
                    self.aws_access_key_id = secrets["aws_access_key_id"]
                if "aws_secret_access_key" in secrets:
                    self.aws_secret_access_key = secrets["aws_secret_access_key"]
                
                # LangFuse credentials
                if "langfuse_public_key" in secrets:
                    self.langfuse_public_key = secrets["langfuse_public_key"]
                if "langfuse_secret_key" in secrets:
                    self.langfuse_secret_key = secrets["langfuse_secret_key"]
                
                # Redis URL
                if "redis_url" in secrets:
                    self.redis_url = secrets["redis_url"]
                
        except Exception as e:
            # Log error and re-raise
            import logging
            logger = logging.getLogger(__name__)
            logger.error(
                f"Failed to load secrets from AWS Secrets Manager: {e}"
            )
            raise
    
    @property
    def database_settings(self) -> DatabaseSettings:
        """Get database configuration as a separate settings object."""
        return DatabaseSettings(
            neon_database_url=self.neon_database_url,
            database_pool_min_size=self.database_pool_min_size,
            database_pool_max_size=self.database_pool_max_size,
            database_timeout=self.database_timeout
        )
    
    @property
    def bedrock_settings(self) -> AWSBedrockSettings:
        """Get AWS Bedrock configuration as a separate settings object."""
        return AWSBedrockSettings(
            aws_region=self.aws_region,
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
            bedrock_orchestrator_model=self.bedrock_orchestrator_model,
            bedrock_kyc_model=self.bedrock_kyc_model,
            bedrock_financial_model=self.bedrock_financial_model,
            bedrock_agent_timeout=self.bedrock_agent_timeout
        )
    
    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.app_environment == "production"
    
    @property
    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.app_environment == "development"


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached application settings.
    
    This function loads settings from environment variables and .env file,
    and optionally from AWS Secrets Manager in production. The result is
    cached to avoid repeated loading.
    
    Returns:
        Settings: Application configuration settings
    
    Example:
        >>> from config.settings import get_settings
        >>> settings = get_settings()
        >>> print(settings.app_name)
        India Geo SaaS Platform
    """
    settings = Settings()
    
    # Load from Secrets Manager if enabled
    if settings.aws_secrets_manager_enabled:
        settings.load_from_secrets_manager()
    
    return settings
