"""
Example usage of the configuration module.

This script demonstrates how to use the configuration settings in your application.
"""

from config import get_settings


def main():
    """Demonstrate configuration usage."""
    
    # Get application settings (cached)
    settings = get_settings()
    
    print("=" * 60)
    print("India Geo SaaS Platform - Configuration")
    print("=" * 60)
    
    # Application settings
    print(f"\nApplication: {settings.app_name}")
    print(f"Version: {settings.app_version}")
    print(f"Environment: {settings.app_environment}")
    print(f"Debug Mode: {settings.debug}")
    
    # API settings
    print(f"\nAPI Server:")
    print(f"  Host: {settings.api_host}")
    print(f"  Port: {settings.api_port}")
    print(f"  Workers: {settings.api_workers}")
    print(f"  Auto-reload: {settings.api_reload}")
    
    # Database settings
    print(f"\nDatabase:")
    print(f"  URL: {settings.neon_database_url}")
    print(f"  Pool Size: {settings.database_pool_min_size}-{settings.database_pool_max_size}")
    print(f"  Timeout: {settings.database_timeout}s")
    
    # AWS Bedrock settings
    print(f"\nAWS Bedrock:")
    print(f"  Region: {settings.aws_region}")
    print(f"  Orchestrator Model: {settings.bedrock_orchestrator_model}")
    print(f"  KYC Model: {settings.bedrock_kyc_model}")
    print(f"  Financial Model: {settings.bedrock_financial_model}")
    print(f"  Agent Timeout: {settings.bedrock_agent_timeout}s")
    
    # Rate limiting
    print(f"\nRate Limiting:")
    print(f"  Default: {settings.rate_limit_default} req/min")
    print(f"  Premium: {settings.rate_limit_premium} req/min")
    print(f"  Burst: {settings.rate_limit_burst} req/sec")
    
    # Caching
    print(f"\nCaching:")
    print(f"  Redis URL: {settings.redis_url}")
    print(f"  Pincode TTL: {settings.cache_pincode_ttl}s")
    print(f"  District Score TTL: {settings.cache_district_score_ttl}s")
    
    # Observability
    print(f"\nObservability:")
    print(f"  LangFuse Host: {settings.langfuse_host}")
    print(f"  Log Level: {settings.log_level}")
    print(f"  Log Format: {settings.log_format}")
    
    # Security
    print(f"\nSecurity:")
    print(f"  TLS Enabled: {settings.tls_enabled}")
    if settings.tls_enabled:
        print(f"  SSL Cert: {settings.ssl_cert_path}")
        print(f"  SSL Key: {settings.ssl_key_path}")
    
    # Fuzzy matching
    print(f"\nFuzzy Matching:")
    print(f"  Threshold: {settings.fuzzy_match_threshold}")
    print(f"  Max Alternatives: {settings.fuzzy_match_max_alternatives}")
    
    # Financial inclusion
    print(f"\nFinancial Inclusion Scoring:")
    print(f"  Unbanked Zone Threshold: {settings.unbanked_zone_threshold}")
    print(f"  Weights:")
    print(f"    Branch Density: {settings.inclusion_score_weights_branch}")
    print(f"    ATM Density: {settings.inclusion_score_weights_atm}")
    print(f"    PMJDY Coverage: {settings.inclusion_score_weights_pmjdy}")
    
    # AWS Secrets Manager
    print(f"\nAWS Secrets Manager:")
    print(f"  Enabled: {settings.aws_secrets_manager_enabled}")
    if settings.aws_secrets_manager_enabled:
        print(f"  Secret Name: {settings.aws_secret_name}")
    
    # Environment detection
    print(f"\nEnvironment Detection:")
    print(f"  Is Production: {settings.is_production}")
    print(f"  Is Development: {settings.is_development}")
    
    print("\n" + "=" * 60)
    
    # Demonstrate using specific settings groups
    print("\nUsing specific settings groups:")
    print("=" * 60)
    
    db_settings = settings.database_settings
    print(f"\nDatabase Settings (as separate object):")
    print(f"  Pool Min: {db_settings.database_pool_min_size}")
    print(f"  Pool Max: {db_settings.database_pool_max_size}")
    
    bedrock_settings = settings.bedrock_settings
    print(f"\nBedrock Settings (as separate object):")
    print(f"  Region: {bedrock_settings.aws_region}")
    print(f"  Timeout: {bedrock_settings.bedrock_agent_timeout}s")
    
    print("\n" + "=" * 60)


if __name__ == "__main__":
    main()
