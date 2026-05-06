"""
Upstash Redis Cache implementation using REST API.

This module provides a serverless-compatible caching layer using Upstash Redis
REST API. It's designed for AgentCore deployment where persistent Redis
connections are not ideal.

Features:
- REST-based (no persistent connections needed)
- TTL-based expiration per cache entry
- JSON serialization for complex objects
- Automatic key prefixing for namespace isolation
- Graceful fallback when cache is unavailable
"""

import json
import logging
from functools import lru_cache
from typing import Any, Optional

import httpx

from config.settings import get_settings

logger = logging.getLogger(__name__)


class UpstashCache:
    """
    Upstash Redis cache client using REST API.

    Provides get/set/delete operations with TTL support.
    All operations are non-blocking and fail gracefully
    (cache miss on errors, never blocks the main flow).

    Attributes:
        url: Upstash Redis REST URL
        token: Upstash Redis REST token
        prefix: Key prefix for namespace isolation

    Example:
        >>> cache = UpstashCache()
        >>> cache.set("pincode:171001", {"villages": [...]}, ttl=86400)
        >>> data = cache.get("pincode:171001")
    """

    def __init__(
        self,
        url: Optional[str] = None,
        token: Optional[str] = None,
        prefix: str = "india-geo:",
    ):
        """
        Initialize Upstash Redis cache.

        Args:
            url: Upstash Redis REST URL. If None, reads from settings.
            token: Upstash Redis REST token. If None, reads from settings.
            prefix: Key prefix for namespace isolation.
        """
        settings = get_settings()

        self._url = url or getattr(settings, "upstash_redis_rest_url", None)
        self._token = token or getattr(settings, "upstash_redis_rest_token", None)
        self._prefix = prefix
        self._enabled = bool(self._url and self._token)

        if self._enabled:
            self._client = httpx.Client(
                base_url=self._url,
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=5.0,
            )
            logger.info("Upstash Redis cache initialized: %s", self._url)
        else:
            self._client = None
            logger.warning(
                "Upstash Redis cache DISABLED (missing URL or token). "
                "Using in-memory fallback."
            )

    @property
    def enabled(self) -> bool:
        """Check if cache is enabled and configured."""
        return self._enabled

    def get(self, key: str) -> Optional[Any]:
        """
        Get a value from cache.

        Args:
            key: Cache key (prefix is added automatically).

        Returns:
            Cached value (deserialized from JSON) or None if not found/error.
        """
        if not self._enabled:
            return None

        full_key = f"{self._prefix}{key}"

        try:
            response = self._client.get(f"/get/{full_key}")

            if response.status_code == 200:
                data = response.json()
                result = data.get("result")

                if result is None:
                    return None

                # Deserialize JSON
                try:
                    return json.loads(result)
                except (json.JSONDecodeError, TypeError):
                    return result

            return None

        except Exception as e:
            logger.debug("Cache GET failed for key '%s': %s", key, e)
            return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """
        Set a value in cache with optional TTL.

        Args:
            key: Cache key (prefix is added automatically).
            value: Value to cache (will be JSON serialized).
            ttl: Time-to-live in seconds. None = no expiry.

        Returns:
            True if set successfully, False otherwise.
        """
        if not self._enabled:
            return False

        full_key = f"{self._prefix}{key}"

        try:
            # Serialize value to JSON
            serialized = json.dumps(value, default=str)

            if ttl and ttl > 0:
                # SET with EX (expiry in seconds)
                response = self._client.get(
                    f"/set/{full_key}/{serialized}/ex/{ttl}"
                )
            else:
                response = self._client.get(f"/set/{full_key}/{serialized}")

            return response.status_code == 200

        except Exception as e:
            logger.debug("Cache SET failed for key '%s': %s", key, e)
            return False

    def delete(self, key: str) -> bool:
        """
        Delete a key from cache.

        Args:
            key: Cache key (prefix is added automatically).

        Returns:
            True if deleted successfully, False otherwise.
        """
        if not self._enabled:
            return False

        full_key = f"{self._prefix}{key}"

        try:
            response = self._client.get(f"/del/{full_key}")
            return response.status_code == 200
        except Exception as e:
            logger.debug("Cache DELETE failed for key '%s': %s", key, e)
            return False

    def exists(self, key: str) -> bool:
        """
        Check if a key exists in cache.

        Args:
            key: Cache key (prefix is added automatically).

        Returns:
            True if key exists, False otherwise.
        """
        if not self._enabled:
            return False

        full_key = f"{self._prefix}{key}"

        try:
            response = self._client.get(f"/exists/{full_key}")
            if response.status_code == 200:
                data = response.json()
                return data.get("result", 0) == 1
            return False
        except Exception as e:
            logger.debug("Cache EXISTS failed for key '%s': %s", key, e)
            return False

    def set_pincode(self, pincode: str, data: Any) -> bool:
        """Cache pincode → geo hierarchy mapping (24h TTL)."""
        settings = get_settings()
        return self.set(f"pincode:{pincode}", data, ttl=settings.cache_pincode_ttl)

    def get_pincode(self, pincode: str) -> Optional[Any]:
        """Get cached pincode data."""
        return self.get(f"pincode:{pincode}")

    def set_district_score(self, district: str, state: str, data: Any) -> bool:
        """Cache district inclusion score (6h TTL)."""
        settings = get_settings()
        key = f"score:{state}:{district}"
        return self.set(key, data, ttl=settings.cache_district_score_ttl)

    def get_district_score(self, district: str, state: str) -> Optional[Any]:
        """Get cached district score."""
        return self.get(f"score:{state}:{district}")

    def set_fuzzy_match(self, name: str, state: Optional[str], data: Any) -> bool:
        """Cache fuzzy match results (1h TTL)."""
        key = f"fuzzy:{name}:{state or 'all'}"
        return self.set(key, data, ttl=3600)

    def get_fuzzy_match(self, name: str, state: Optional[str]) -> Optional[Any]:
        """Get cached fuzzy match results."""
        return self.get(f"fuzzy:{name}:{state or 'all'}")

    def set_state_aggregation(self, state: str, data: Any) -> bool:
        """Cache state aggregation (6h TTL)."""
        settings = get_settings()
        return self.set(f"state:{state}", data, ttl=settings.cache_district_score_ttl)

    def get_state_aggregation(self, state: str) -> Optional[Any]:
        """Get cached state aggregation."""
        return self.get(f"state:{state}")

    def flush_all(self) -> bool:
        """Flush all cached data (use with caution)."""
        if not self._enabled:
            return False

        try:
            response = self._client.get("/flushdb")
            return response.status_code == 200
        except Exception as e:
            logger.error("Cache FLUSHDB failed: %s", e)
            return False

    def health_check(self) -> bool:
        """Check if Upstash Redis is reachable."""
        if not self._enabled:
            return False

        try:
            response = self._client.get("/ping")
            if response.status_code == 200:
                data = response.json()
                return data.get("result") == "PONG"
            return False
        except Exception as e:
            logger.debug("Cache health check failed: %s", e)
            return False


@lru_cache()
def get_cache() -> UpstashCache:
    """
    Get the global Upstash cache instance (cached singleton).

    Returns:
        Configured UpstashCache instance.
    """
    return UpstashCache()
