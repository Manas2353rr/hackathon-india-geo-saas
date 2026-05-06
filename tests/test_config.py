"""
Unit tests for configuration module.

Tests environment variable loading, validation, and AWS Secrets Manager integration.
"""

import os
import pytest
from unittest.mock import patch, MagicMock
from pydantic import ValidationError
from config.settings import (
    Settings,
    DatabaseSettings,
    AWSBedrockSettings,
    ObservabilitySettings,
    FinancialInclusionSettings,
    get_settings,
)


class TestDatabaseSettings:
    """Test database configuration settings."""
    
    def test_valid_database_settings(self):
        """Test valid database configuration."""
        settings = DatabaseSettings(
            neon_database_url="postgresql://user:pass@localhost:5432/db",
            database_pool_min_size=5,
            database_pool_max_size=20,
            database_timeout=10
        )
        assert settings.database_pool_min_size == 5
        assert settings.database_pool_max_size == 20
        assert settings.database_timeout == 10
    
    def test_invalid_pool_size(self):
        """Test that max pool size must be >= min pool size."""
        with pytest.raises(ValidationError) as exc_info:
            DatabaseSettings(
                neon_database_url="postgresql://user:pass@localhost:5432/db",
                database_pool_min_size=20,
                database_pool_max_size=10
            )
        assert "database_pool_max_size" in str(exc_info.value)


class TestAWSBedrockSettings:
    """Test AWS Bedrock configuration settings."""
    
    def test_valid_bedrock_settings(self):
        """Test valid Bedrock configuration."""
        settings = AWSBedrockSettings(
            aws_region="us-east-1",
            aws_access_key_id="test_key",
            aws_secret_access_key="test_secret",
            bedrock_orchestrator_model="anthropic.claude-opus-4-7",
            bedrock_kyc_model="anthropic.claude-sonnet-4-6",
            bedrock_financial_model="anthropic.claude-sonnet-4-6",
            bedrock_agent_timeout=30
        )
        assert settings.aws_region == "us-east-1"
        assert settings.bedrock_agent_timeout == 30
    
    def test_timeout_bounds(self):
        """Test that agent timeout is within valid range."""
        with pytest.raises(ValidationError):
            AWSBedrockSettings(
                aws_region="us-east-1",
                aws_access_key_id="test_key",
                aws_secret_access_key="test_secret",
                bedrock_agent_timeout=500  # Exceeds max of 300
            )


class TestObservabilitySettings:
    """Test observability configuration settings."""
    
    def test_valid_log_level(self):
        """Test valid log level values."""
        for level in ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]:
            settings = ObservabilitySettings(
                langfuse_public_key="test_public",
                langfuse_secret_key="test_secret",
                log_level=level
            )
            assert settings.log_level == level
    
    def test_invalid_log_level(self):
        """Test that invalid log level raises error."""
        with pytest.raises(ValidationError) as exc_info:
            ObservabilitySettings(
                langfuse_public_key="test_public",
                langfuse_secret_key="test_secret",
                log_level="INVALID"
            )
        assert "log_level" in str(exc_info.value)
    
    def test_log_level_case_insensitive(self):
        """Test that log level is case-insensitive."""
        settings = ObservabilitySettings(
            langfuse_public_key="test_public",
            langfuse_secret_key="test_secret",
            log_level="info"
        )
        assert settings.log_level == "INFO"


class TestFinancialInclusionSettings:
    """Test financial inclusion configuration settings."""
    
    def test_valid_weights(self):
        """Test valid inclusion score weights that sum to 1.0."""
        settings = FinancialInclusionSettings(
            unbanked_zone_threshold=0.5,
            inclusion_score_weights_branch=0.4,
            inclusion_score_weights_atm=0.3,
            inclusion_score_weights_pmjdy=0.3
        )
        assert settings.inclusion_score_weights_branch == 0.4
        assert settings.inclusion_score_weights_atm == 0.3
        assert settings.inclusion_score_weights_pmjdy == 0.3
    
    def test_invalid_weights_sum(self):
        """Test that weights must sum to 1.0."""
        with pytest.raises(ValidationError) as exc_info:
            FinancialInclusionSettings(
                unbanked_zone_threshold=0.5,
                inclusion_score_weights_branch=0.5,
                inclusion_score_weights_atm=0.3,
                inclusion_score_weights_pmjdy=0.3  # Sum = 1.1
            )
        assert "sum to 1.0" in str(exc_info.value)


class TestSettings:
    """Test main Settings class."""
    
    @pytest.fixture
    def mock_env(self, monkeypatch):
        """Set up mock environment variables."""
        env_vars = {
            "NEON_DATABASE_URL": "postgresql://user:pass@localhost:5432/db",
            "AWS_ACCESS_KEY_ID": "test_key",
            "AWS_SECRET_ACCESS_KEY": "test_secret",
            "LANGFUSE_PUBLIC_KEY": "test_public",
            "LANGFUSE_SECRET_KEY": "test_secret",
            "APP_ENVIRONMENT": "development",
            "TLS_ENABLED": "false",
        }
        for key, value in env_vars.items():
            monkeypatch.setenv(key, value)
        return env_vars
    
    def test_load_from_env(self, mock_env):
        """Test loading settings from environment variables."""
        settings = Settings()
        assert str(settings.neon_database_url) == mock_env["NEON_DATABASE_URL"]
        assert settings.aws_access_key_id == mock_env["AWS_ACCESS_KEY_ID"]
        assert settings.app_environment == "development"
    
    def test_default_values(self, mock_env):
        """Test that default values are applied."""
        settings = Settings()
        assert settings.api_port == 8000
        assert settings.database_pool_min_size == 5
        assert settings.fuzzy_match_threshold == 0.7
    
    def test_is_production(self, mock_env, monkeypatch):
        """Test production environment detection."""
        monkeypatch.setenv("APP_ENVIRONMENT", "production")
        settings = Settings()
        assert settings.is_production
        assert not settings.is_development
    
    def test_is_development(self, mock_env):
        """Test development environment detection."""
        settings = Settings()
        assert settings.is_development
        assert not settings.is_production
    
    def test_database_settings_property(self, mock_env):
        """Test database_settings property returns DatabaseSettings."""
        settings = Settings()
        db_settings = settings.database_settings
        assert isinstance(db_settings, DatabaseSettings)
        assert db_settings.database_pool_min_size == 5
    
    def test_bedrock_settings_property(self, mock_env):
        """Test bedrock_settings property returns AWSBedrockSettings."""
        settings = Settings()
        bedrock_settings = settings.bedrock_settings
        assert isinstance(bedrock_settings, AWSBedrockSettings)
        assert bedrock_settings.bedrock_agent_timeout == 30


class TestSecretsManagerIntegration:
    """Test AWS Secrets Manager integration."""
    
    @pytest.fixture
    def mock_env(self, monkeypatch):
        """Set up mock environment variables."""
        env_vars = {
            "NEON_DATABASE_URL": "postgresql://user:pass@localhost:5432/db",
            "AWS_ACCESS_KEY_ID": "test_key",
            "AWS_SECRET_ACCESS_KEY": "test_secret",
            "LANGFUSE_PUBLIC_KEY": "test_public",
            "LANGFUSE_SECRET_KEY": "test_secret",
            "AWS_SECRETS_MANAGER_ENABLED": "true",
            "AWS_SECRET_NAME": "test-secret",
            "TLS_ENABLED": "false",
        }
        for key, value in env_vars.items():
            monkeypatch.setenv(key, value)
        return env_vars
    
    @patch("boto3.session.Session")
    def test_load_from_secrets_manager(self, mock_session, mock_env):
        """Test loading secrets from AWS Secrets Manager."""
        # Mock Secrets Manager client
        mock_client = MagicMock()
        mock_client.get_secret_value.return_value = {
            "SecretString": '{"neon_database_url": "postgresql://prod:pass@prod:5432/prod"}'
        }
        mock_session.return_value.client.return_value = mock_client
        
        settings = Settings()
        settings.load_from_secrets_manager()
        
        # Verify secret was loaded
        assert str(settings.neon_database_url) == "postgresql://prod:pass@prod:5432/prod"
        mock_client.get_secret_value.assert_called_once_with(
            SecretId="test-secret"
        )
    
    @patch("boto3.session.Session")
    def test_secrets_manager_disabled(self, mock_session, mock_env, monkeypatch):
        """Test that Secrets Manager is not called when disabled."""
        monkeypatch.setenv("AWS_SECRETS_MANAGER_ENABLED", "false")
        
        settings = Settings()
        settings.load_from_secrets_manager()
        
        # Verify Secrets Manager was not called
        mock_session.assert_not_called()
    
    @patch("boto3.session.Session")
    def test_secrets_manager_error_handling(self, mock_session, mock_env):
        """Test error handling when Secrets Manager fails."""
        # Mock Secrets Manager client to raise exception
        mock_client = MagicMock()
        mock_client.get_secret_value.side_effect = Exception("Connection failed")
        mock_session.return_value.client.return_value = mock_client
        
        settings = Settings()
        
        with pytest.raises(Exception) as exc_info:
            settings.load_from_secrets_manager()
        
        assert "Connection failed" in str(exc_info.value)


class TestGetSettings:
    """Test get_settings function."""
    
    @pytest.fixture
    def mock_env(self, monkeypatch):
        """Set up mock environment variables."""
        env_vars = {
            "NEON_DATABASE_URL": "postgresql://user:pass@localhost:5432/db",
            "AWS_ACCESS_KEY_ID": "test_key",
            "AWS_SECRET_ACCESS_KEY": "test_secret",
            "LANGFUSE_PUBLIC_KEY": "test_public",
            "LANGFUSE_SECRET_KEY": "test_secret",
            "TLS_ENABLED": "false",
        }
        for key, value in env_vars.items():
            monkeypatch.setenv(key, value)
        return env_vars
    
    def test_get_settings_returns_settings(self, mock_env):
        """Test that get_settings returns Settings instance."""
        # Clear cache first
        get_settings.cache_clear()
        
        settings = get_settings()
        assert isinstance(settings, Settings)
    
    def test_get_settings_caching(self, mock_env):
        """Test that get_settings caches the result."""
        # Clear cache first
        get_settings.cache_clear()
        
        settings1 = get_settings()
        settings2 = get_settings()
        
        # Should return the same instance due to caching
        assert settings1 is settings2
    
    @patch("boto3.session.Session")
    def test_get_settings_with_secrets_manager(self, mock_session, mock_env, monkeypatch):
        """Test get_settings with Secrets Manager enabled."""
        monkeypatch.setenv("AWS_SECRETS_MANAGER_ENABLED", "true")
        
        # Mock Secrets Manager client
        mock_client = MagicMock()
        mock_client.get_secret_value.return_value = {
            "SecretString": '{"neon_database_url": "postgresql://prod:pass@prod:5432/prod"}'
        }
        mock_session.return_value.client.return_value = mock_client
        
        # Clear cache first
        get_settings.cache_clear()
        
        settings = get_settings()
        
        # Verify secret was loaded
        assert str(settings.neon_database_url) == "postgresql://prod:pass@prod:5432/prod"


class TestSecuritySettings:
    """Test security configuration validation."""
    
    @pytest.fixture
    def mock_env(self, monkeypatch):
        """Set up mock environment variables."""
        env_vars = {
            "NEON_DATABASE_URL": "postgresql://user:pass@localhost:5432/db",
            "AWS_ACCESS_KEY_ID": "test_key",
            "AWS_SECRET_ACCESS_KEY": "test_secret",
            "LANGFUSE_PUBLIC_KEY": "test_public",
            "LANGFUSE_SECRET_KEY": "test_secret",
        }
        for key, value in env_vars.items():
            monkeypatch.setenv(key, value)
        return env_vars
    
    def test_tls_enabled_requires_cert_paths(self, mock_env, monkeypatch):
        """Test that TLS enabled requires SSL cert and key paths."""
        monkeypatch.setenv("TLS_ENABLED", "true")
        
        with pytest.raises(ValidationError) as exc_info:
            Settings()
        
        error_msg = str(exc_info.value)
        assert "ssl_cert_path" in error_msg or "ssl_key_path" in error_msg
    
    def test_tls_disabled_no_cert_required(self, mock_env, monkeypatch):
        """Test that TLS disabled does not require cert paths."""
        monkeypatch.setenv("TLS_ENABLED", "false")
        
        settings = Settings()
        assert not settings.tls_enabled
        assert settings.ssl_cert_path is None
        assert settings.ssl_key_path is None
    
    def test_tls_enabled_with_cert_paths(self, mock_env, monkeypatch):
        """Test valid TLS configuration with cert paths."""
        monkeypatch.setenv("TLS_ENABLED", "true")
        monkeypatch.setenv("SSL_CERT_PATH", "/path/to/cert.pem")
        monkeypatch.setenv("SSL_KEY_PATH", "/path/to/key.pem")
        
        settings = Settings()
        assert settings.tls_enabled
        assert settings.ssl_cert_path == "/path/to/cert.pem"
        assert settings.ssl_key_path == "/path/to/key.pem"


class TestEnvironmentValidation:
    """Test environment-specific validation."""
    
    @pytest.fixture
    def mock_env(self, monkeypatch):
        """Set up mock environment variables."""
        env_vars = {
            "NEON_DATABASE_URL": "postgresql://user:pass@localhost:5432/db",
            "AWS_ACCESS_KEY_ID": "test_key",
            "AWS_SECRET_ACCESS_KEY": "test_secret",
            "LANGFUSE_PUBLIC_KEY": "test_public",
            "LANGFUSE_SECRET_KEY": "test_secret",
            "TLS_ENABLED": "false",
        }
        for key, value in env_vars.items():
            monkeypatch.setenv(key, value)
        return env_vars
    
    def test_valid_environments(self, mock_env, monkeypatch):
        """Test valid environment values."""
        for env in ["development", "staging", "production"]:
            monkeypatch.setenv("APP_ENVIRONMENT", env)
            settings = Settings()
            assert settings.app_environment == env
    
    def test_invalid_environment(self, mock_env, monkeypatch):
        """Test that invalid environment raises error."""
        monkeypatch.setenv("APP_ENVIRONMENT", "testing")
        
        with pytest.raises(ValidationError) as exc_info:
            Settings()
        
        assert "app_environment" in str(exc_info.value)
