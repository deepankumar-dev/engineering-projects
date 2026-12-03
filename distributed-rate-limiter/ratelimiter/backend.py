"""
Redis connection helper with a graceful fakeredis fallback.

Real Redis is a separate server process shared by every app instance --
that's the whole point of a *distributed* rate limiter. This module tries
to connect to one first. If none is reachable (e.g. this is a laptop demo
and `redis-server` isn't installed), it transparently falls back to
`fakeredis`, an in-memory, single-process, Redis-protocol-compatible
stand-in.

IMPORTANT: fakeredis is a demo/test convenience only. It runs inside this
one Python process, so it does NOT provide cross-process/cross-instance
shared state -- which is the exact property this whole project is about.
In production you must point REDIS_URL at a real, reachable Redis (or
Redis-compatible, e.g. AWS ElastiCache/Redis Cluster) instance so all app
instances see the same counters. See README.md for how to run this
against real Redis.
"""
from __future__ import annotations

import logging
import os

import redis

logger = logging.getLogger("ratelimiter.backend")


def get_redis_client(redis_url: str | None = None) -> tuple[redis.Redis, bool]:
    """
    Returns (client, is_real_redis).

    Tries REDIS_URL (or redis://localhost:6379/0 by default) first; falls
    back to an in-memory fakeredis instance if nothing is reachable.
    """
    url = redis_url or os.environ.get("REDIS_URL", "redis://localhost:6379/0")

    try:
        client = redis.Redis.from_url(url, socket_connect_timeout=1, decode_responses=False)
        client.ping()
        logger.info("Connected to real Redis at %s", url)
        return client, True
    except Exception as exc:  # noqa: BLE001 - any connection failure -> fallback
        logger.warning(
            "Could not reach real Redis at %s (%s). "
            "Falling back to in-memory fakeredis for this demo. "
            "This is NOT safe for a real multi-instance deployment -- "
            "see README.md 'Running against real Redis'.",
            url,
            exc,
        )
        import fakeredis

        client = fakeredis.FakeStrictRedis(decode_responses=False)
        return client, False
