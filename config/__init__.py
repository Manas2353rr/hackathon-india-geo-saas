"""
Configuration module for India Geo SaaS Platform.

This module provides centralized configuration management using Pydantic Settings
with support for environment variables, .env files, and AWS Secrets Manager.
"""

from config.settings import (
    Settings,
    DatabaseSettings,
    AWSBedrockSettings,
    AWSSecretsManagerSettings,
    APISettings,
    AuthenticationSettings,
    SessionSettings,
    CachingSettings,
    ObservabilitySettings,
    MCPServerSettings,
    SecuritySettings,
    ApplicationSettings,
    FuzzyMatchingSettings,
    FinancialInclusionSettings,
    get_settings,
)

__all__ = [
    "Settings",
    "DatabaseSettings",
    "AWSBedrockSettings",
    "AWSSecretsManagerSettings",
    "APISettings",
    "AuthenticationSettings",
    "SessionSettings",
    "CachingSettings",
    "ObservabilitySettings",
    "MCPServerSettings",
    "SecuritySettings",
    "ApplicationSettings",
    "FuzzyMatchingSettings",
    "FinancialInclusionSettings",
    "get_settings",
]
