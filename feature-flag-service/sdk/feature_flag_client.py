"""
feature_flag_client.py
=======================

A small, dependency-light client SDK for the feature-flag-service.

Usage:

    from feature_flag_client import FeatureFlagClient

    client = FeatureFlagClient(base_url="http://127.0.0.1:8000", poll_interval=30)
    if client.is_enabled("new_checkout_flow", user_id="user-123", environment="production"):
        ...

Design:
- The client keeps an in-memory cache of the full flag list, refreshed by a
  background daemon thread on a polling interval (default 30s), so normal
  `is_enabled()` calls do NOT hit the network -- they read cache + do the
  same consistent-hashing rollout math locally.
- On first use, if the cache is empty, it does a synchronous fetch so the
  first call still works.
- If the service is unreachable, the client falls back to the last known
  cache (or a caller-supplied default) instead of raising, so a flag-service
  outage does not take down the calling application.
"""
from __future__ import annotations

import hashlib
import threading
import time
from typing import Optional, Dict, Any

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None


class FeatureFlagClient:
    def __init__(self, base_url: str, poll_interval: float = 30.0, timeout: float = 5.0,
                 auto_start: bool = True):
        """
        base_url: root URL of the feature-flag-service, e.g. "http://127.0.0.1:8000"
        poll_interval: seconds between background cache refreshes
        timeout: HTTP request timeout in seconds
        auto_start: start the background polling thread immediately
        """
        if requests is None:
            raise RuntimeError("The 'requests' package is required for FeatureFlagClient")

        self.base_url = base_url.rstrip("/")
        self.poll_interval = poll_interval
        self.timeout = timeout

        self._cache: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_refresh_ok = False

        if auto_start:
            self.start()
            # Do a synchronous first fetch so callers get real data immediately
            # instead of racing the background thread.
            self.refresh()

    # ------------------------------------------------------------------
    # Background polling
    # ------------------------------------------------------------------
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _poll_loop(self):
        while not self._stop_event.is_set():
            if self._stop_event.wait(self.poll_interval):
                break
            self.refresh()

    def refresh(self) -> bool:
        """Fetch the full flag list from the service and replace the cache.
        Returns True on success, False if the request failed (cache kept as-is)."""
        try:
            resp = requests.get(f"{self.base_url}/api/flags", timeout=self.timeout)
            resp.raise_for_status()
            flags = resp.json()
            with self._lock:
                self._cache = {f["name"]: f for f in flags}
            self._last_refresh_ok = True
            return True
        except Exception:
            self._last_refresh_ok = False
            return False

    # ------------------------------------------------------------------
    # Evaluation (mirrors the server's consistent-hashing logic)
    # ------------------------------------------------------------------
    @staticmethod
    def _bucket(flag_name: str, user_id: str) -> int:
        key = f"{flag_name}:{user_id}".encode("utf-8")
        digest = hashlib.md5(key).hexdigest()
        return int(digest[:8], 16) % 100

    def is_enabled(self, flag_name: str, user_id: Optional[str] = None,
                    environment: Optional[str] = None, default: bool = False) -> bool:
        """
        Returns whether `flag_name` is enabled for the given user_id/environment,
        using the locally cached flag definition (no network call on the hot path).

        Falls back to `default` if the flag is unknown / cache is empty and no
        successful refresh has happened yet.
        """
        with self._lock:
            flag = self._cache.get(flag_name)

        if flag is None:
            # Try a one-off synchronous fetch in case this is a brand new flag
            # and we just haven't polled yet.
            self.refresh()
            with self._lock:
                flag = self._cache.get(flag_name)
            if flag is None:
                return default

        if not flag.get("enabled", False):
            return False

        rules = flag.get("targeting_rules") or {}
        envs = rules.get("environments") or []
        if envs and (environment is None or environment not in envs):
            return False

        user_ids = rules.get("user_ids") or []
        if user_id is not None and user_id in user_ids:
            return True

        pct = flag.get("rollout_percentage", 0)
        if pct >= 100:
            return True
        if pct <= 0:
            return False
        if user_id is None:
            return False

        bucket = self._bucket(flag_name, user_id)
        return bucket < pct

    def get_flag(self, flag_name: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            return self._cache.get(flag_name)

    def all_flags(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return dict(self._cache)
