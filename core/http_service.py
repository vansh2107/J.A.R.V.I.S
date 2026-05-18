"""
core/http_service.py — Central High-Performance HTTP Service with Pooling & Retries
─────────────────────────────────────────────────────────────────────────────
Manages central requests.Session connection pools, enforcing unified timeouts,
exponential backoff retries, and non-blocking async execution adapters.
"""

from __future__ import annotations

import asyncio
import logging
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry
from typing import Any, Dict, Optional

log = logging.getLogger("jarvis.http_service")


class CentralHTTPService:
    """
    Central pooled HTTP service for the J.A.R.V.I.S + VERONICA ecosystem.
    Provides async-friendly pooled connections and unified timeouts.
    """

    _session: Optional[requests.Session] = None

    @classmethod
    def get_session(cls) -> requests.Session:
        """Lazy-instantiate a highly concurrent pooled requests Session."""
        if cls._session is None:
            session = requests.Session()
            
            # Configure retry strategy with backoff factor
            retry_strategy = Retry(
                total=3,
                backoff_factor=1,
                status_forcelist=[429, 500, 502, 503, 504],
                raise_on_status=False
            )
            
            # Configure high-performance thread-safe connection pooling
            adapter = HTTPAdapter(
                pool_connections=50,
                pool_maxsize=50,
                max_retries=retry_strategy
            )
            session.mount("https://", adapter)
            session.mount("http://", adapter)
            
            cls._session = session
            log.info("CentralHTTPService: Connection pooled session initialized successfully.")
            
        return cls._session

    @classmethod
    def post(
        cls,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        json: Optional[Dict[str, Any]] = None,
        timeout: float = 10.0
    ) -> requests.Response:
        """Synchronous connection-pooled POST request."""
        session = cls.get_session()
        return session.post(url, headers=headers, json=json, timeout=timeout)

    @classmethod
    async def post_async(
        cls,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        json: Optional[Dict[str, Any]] = None,
        timeout: float = 10.0
    ) -> requests.Response:
        """Asynchronous non-blocking pooled POST executing safely in thread executors."""
        return await asyncio.to_thread(cls.post, url, headers, json, timeout)
