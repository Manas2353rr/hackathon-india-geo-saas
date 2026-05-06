"""
Caching module using Upstash Redis (REST API).

Provides serverless-compatible caching for the India Geo SaaS Platform.
Uses Upstash Redis REST API for low-latency caching without persistent connections.
"""

from src.cache.upstash_cache import UpstashCache, get_cache

__all__ = ["UpstashCache", "get_cache"]
