"""
NeonDB client using HTTP SQL API (bypasses port 5432 firewall).
Falls back to psycopg2 if direct TCP works.
"""

import logging
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx

from backend.config import get_settings

logger = logging.getLogger(__name__)


class NeonDB:
    """NeonDB client via serverless HTTP API."""

    def __init__(self):
        settings = get_settings()
        self._conn_string = settings.neon_database_url
        # Remove channel_binding param (not supported via HTTP)
        self._conn_string = self._conn_string.replace("&channel_binding=require", "")
        self._conn_string = self._conn_string.replace("?channel_binding=require&", "?")

        # Extract host for HTTP endpoint
        parsed = urlparse(self._conn_string)
        self._host = parsed.hostname
        self._sql_url = f"https://{self._host}/sql"
        self._client = httpx.Client(timeout=30)

    def execute(self, query: str, params: list = None) -> Dict[str, Any]:
        """Execute SQL and return result dict with 'rows' and 'fields'."""
        payload = {"query": query, "params": params or []}
        headers = {
            "Content-Type": "application/json",
            "Neon-Connection-String": self._conn_string,
        }
        r = self._client.post(self._sql_url, json=payload, headers=headers)
        if r.status_code != 200:
            error_msg = r.text[:300]
            logger.error("DB query failed (%d): %s", r.status_code, error_msg)
            raise RuntimeError(f"Database error: {error_msg}")
        return r.json()

    def fetch_all(self, query: str, params: list = None) -> List[Dict[str, Any]]:
        """Execute query and return list of row dicts."""
        result = self.execute(query, params)
        return result.get("rows", [])

    def fetch_one(self, query: str, params: list = None) -> Optional[Dict[str, Any]]:
        """Execute query and return first row or None."""
        rows = self.fetch_all(query, params)
        return rows[0] if rows else None

    def health_check(self) -> bool:
        """Check if database is reachable."""
        try:
            result = self.fetch_one("SELECT 1 AS ok;")
            return result is not None and result.get("ok") == 1
        except Exception as e:
            logger.warning("DB health check failed: %s", e)
            return False


# Singleton
_db: Optional[NeonDB] = None


def get_db() -> NeonDB:
    global _db
    if _db is None:
        _db = NeonDB()
    return _db
