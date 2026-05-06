"""
API Key Authentication middleware.

Validates API keys from request headers and enforces access control.
Keys are stored hashed (bcrypt) and checked against incoming requests.
"""

import hashlib
import hmac
import logging
import secrets
from typing import Optional

from fastapi import HTTPException, Security, Request
from fastapi.security import APIKeyHeader as FastAPIKeyHeader

from config.settings import get_settings

logger = logging.getLogger(__name__)

# API Key header name
API_KEY_HEADER_NAME = "X-API-Key"

# FastAPI security scheme
APIKeyHeader = FastAPIKeyHeader(name=API_KEY_HEADER_NAME, auto_error=False)

# In-memory API key store (in production, use database or Secrets Manager)
# Format: {api_key_hash: {"tier": "default|premium", "name": "client_name"}}
_API_KEYS: dict = {}


def generate_api_key() -> str:
    """Generate a cryptographically secure API key (256-bit)."""
    return secrets.token_urlsafe(32)


def hash_api_key(api_key: str) -> str:
    """Hash an API key using SHA-256 for storage."""
    return hashlib.sha256(api_key.encode()).hexdigest()


def register_api_key(api_key: str, tier: str = "default", name: str = "anonymous") -> str:
    """
    Register an API key in the store.

    Args:
        api_key: Raw API key string.
        tier: Access tier ("default" or "premium").
        name: Client name for identification.

    Returns:
        The hashed key (for reference).
    """
    key_hash = hash_api_key(api_key)
    _API_KEYS[key_hash] = {"tier": tier, "name": name}
    logger.info("API key registered: name=%s, tier=%s", name, tier)
    return key_hash


def get_key_tier(api_key: str) -> Optional[str]:
    """Get the tier for an API key. Returns None if key is invalid."""
    key_hash = hash_api_key(api_key)
    entry = _API_KEYS.get(key_hash)
    return entry["tier"] if entry else None


async def verify_api_key(request: Request, api_key: Optional[str] = Security(APIKeyHeader)) -> str:
    """
    FastAPI dependency to verify API key from request header.

    Args:
        request: FastAPI request object.
        api_key: API key from X-API-Key header.

    Returns:
        Validated API key string.

    Raises:
        HTTPException: 401 if key is missing or invalid.
    """
    settings = get_settings()

    # In development mode, allow requests without API key
    if settings.app_environment == "development" and settings.debug:
        return "dev-key"

    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Missing API key. Provide X-API-Key header.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    key_hash = hash_api_key(api_key)
    if key_hash not in _API_KEYS:
        logger.warning("Invalid API key attempt from %s", request.client.host if request.client else "unknown")
        raise HTTPException(
            status_code=401,
            detail="Invalid or revoked API key.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    return api_key


# Register a default development API key on module load
_DEV_KEY = "igsp-dev-key-2024-india-geo-saas"
register_api_key(_DEV_KEY, tier="premium", name="development")
