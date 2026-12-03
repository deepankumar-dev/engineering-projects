"""
Core distributed rate limiter.

Algorithm: sliding-window-log, implemented with a Redis sorted set (ZSET)
per rate-limit key.

    key -> ZSET { member: unique request id, score: request timestamp (ms) }

For every incoming request we, in a SINGLE atomic round-trip to Redis:

    1. Drop every entry in the ZSET older than (now - window_ms)   [ZREMRANGEBYSCORE]
    2. Count what's left                                          [ZCARD]
    3. If count < limit: record this request (ZADD) and refresh
       the key's TTL so idle keys are garbage-collected            [EXPIRE]
    4. Return whether the request was allowed, the count, and the
       remaining quota.

Why this has to be atomic, and why that's the hard/interesting part of a
*distributed* rate limiter:

  In a single-process limiter you could just use an in-memory dict
  guarded by a thread lock -- one process, one lock, done. But a real API
  is usually horizontally scaled: many app instances behind a load
  balancer, all needing to agree on "how many requests has client X made
  in the last 10 seconds?" That number lives on all of them at once, so
  it has to live in a shared store (Redis) instead.

  Sharing the store introduces a classic check-then-act race: instance A
  reads count=4 (limit 5), instance B reads count=4 at the same moment,
  both decide "allowed" and both write, and the client ends up with 6
  requests recorded against a limit of 5. Doing "read count, decide,
  write" as three separate Redis round trips is NOT safe under
  concurrency for exactly this reason -- and this is precisely the bug
  naive rate limiters have.

  This module closes that race with a Lua script (EVAL), which Redis
  guarantees runs to completion on the server as a single atomic step --
  no other command, from any client, can interleave with it. That is
  what makes the "distributed" claim in this project's name actually
  true, rather than just "the state happens to live in Redis."

Fallback: some lightweight Redis-compatible test doubles (older
`fakeredis` builds without the optional `lupa` Lua interpreter) don't
support EVAL. For that case we provide a second, still-atomic
implementation built on Redis's WATCH/MULTI/EXEC optimistic-locking
transactions, wrapped in a bounded retry loop. It is slower (multiple
round trips) but gives the same correctness guarantee. The limiter picks
the Lua path automatically and only drops to WATCH/MULTI if EVAL isn't
available.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Optional

import redis
from redis.exceptions import ResponseError

# ---------------------------------------------------------------------------
# The atomic Lua script.
#
# KEYS[1] = the rate limit key, e.g. "ratelimit:{ip}:{route}"
# ARGV[1] = window size in milliseconds
# ARGV[2] = max requests allowed per window
# ARGV[3] = current timestamp in milliseconds
# ARGV[4] = unique id for this request (avoids member collisions when two
#           requests land in the same millisecond)
#
# Returns: {allowed (0/1), current_count_after_this_request, remaining, reset_ms}
# ---------------------------------------------------------------------------
_SLIDING_WINDOW_LUA = """
local key         = KEYS[1]
local window_ms    = tonumber(ARGV[1])
local limit        = tonumber(ARGV[2])
local now          = tonumber(ARGV[3])
local member       = ARGV[4]

local window_start = now - window_ms

-- 1. Evict anything that has aged out of the window.
redis.call('ZREMRANGEBYSCORE', key, '-inf', window_start)

-- 2. How many requests are currently inside the window?
local count = redis.call('ZCARD', key)

local allowed = 0
if count < limit then
    -- 3. Record this request and refresh the TTL so idle keys expire.
    redis.call('ZADD', key, now, member)
    redis.call('PEXPIRE', key, window_ms)
    count = count + 1
    allowed = 1
end

local remaining = limit - count
if remaining < 0 then remaining = 0 end

-- 4. When can the caller retry? Oldest entry's timestamp + window.
local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
local reset_ms = now + window_ms
if #oldest == 2 then
    reset_ms = tonumber(oldest[2]) + window_ms
end

return {allowed, count, remaining, reset_ms}
"""


@dataclass
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    count: int
    reset_at_ms: int  # epoch ms when the caller can expect quota to free up
    key: str
    used_lua: bool


class RateLimitExceeded(Exception):
    """Raised by decorator-style usage when a call is throttled."""

    def __init__(self, result: RateLimitResult):
        self.result = result
        retry_after = max(0, (result.reset_at_ms - int(time.time() * 1000)) / 1000)
        super().__init__(
            f"Rate limit exceeded for '{result.key}': "
            f"{result.count}/{result.limit} in window, retry in {retry_after:.2f}s"
        )


class RateLimiter:
    """
    Distributed sliding-window-log rate limiter backed by Redis.

    One instance can be shared by any number of endpoints/decorators; each
    call to `.check()` supplies its own key/limit/window, so a single
    limiter instance is enough for a whole app with per-route limits.
    """

    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self._script_sha: Optional[str] = None
        self._lua_supported: Optional[bool] = None
        self._register_script()

    def _register_script(self) -> None:
        try:
            self._script_sha = self.redis.script_load(_SLIDING_WINDOW_LUA)
            self._lua_supported = True
        except ResponseError:
            # e.g. fakeredis built without the optional `lupa` Lua interpreter
            self._lua_supported = False

    def check(self, key: str, limit: int, window_seconds: float) -> RateLimitResult:
        """
        Record one request against `key` and decide allow/deny.

        `key` should uniquely identify the (client, resource) pair being
        limited, e.g. f"{client_ip}:{route}".
        """
        window_ms = int(window_seconds * 1000)
        now_ms = int(time.time() * 1000)
        redis_key = f"ratelimit:{key}"

        if self._lua_supported:
            try:
                allowed, count, remaining, reset_ms = self.redis.evalsha(
                    self._script_sha,
                    1,
                    redis_key,
                    window_ms,
                    limit,
                    now_ms,
                    f"{now_ms}-{uuid.uuid4().hex[:8]}",
                )
                return RateLimitResult(
                    allowed=bool(allowed),
                    limit=limit,
                    remaining=int(remaining),
                    count=int(count),
                    reset_at_ms=int(reset_ms),
                    key=key,
                    used_lua=True,
                )
            except ResponseError:
                # SHA got evicted from the script cache, or scripting isn't
                # available after all -- fall back and don't try Lua again.
                self._lua_supported = False

        return self._check_with_watch(redis_key, key, limit, window_ms, now_ms)

    def _check_with_watch(
        self, redis_key: str, logical_key: str, limit: int, window_ms: int, now_ms: int
    ) -> RateLimitResult:
        """
        Optimistic-locking fallback using WATCH/MULTI/EXEC. Provides the
        same atomicity guarantee as the Lua script (the transaction is
        aborted and retried if the key changes between WATCH and EXEC),
        at the cost of extra round trips.
        """
        window_start = now_ms - window_ms
        member = f"{now_ms}-{uuid.uuid4().hex[:8]}"

        for _ in range(10):  # bounded retries against contention
            with self.redis.pipeline() as pipe:
                try:
                    pipe.watch(redis_key)
                    pipe.zremrangebyscore(redis_key, "-inf", window_start)
                    count = pipe.zcard(redis_key)

                    pipe.multi()
                    allowed = count < limit
                    if allowed:
                        pipe.zadd(redis_key, {member: now_ms})
                        pipe.pexpire(redis_key, window_ms)
                        count += 1
                    pipe.execute()

                    oldest = self.redis.zrange(redis_key, 0, 0, withscores=True)
                    reset_ms = now_ms + window_ms
                    if oldest:
                        reset_ms = int(oldest[0][1]) + window_ms

                    remaining = max(0, limit - count)
                    return RateLimitResult(
                        allowed=allowed,
                        limit=limit,
                        remaining=remaining,
                        count=count,
                        reset_at_ms=reset_ms,
                        key=logical_key,
                        used_lua=False,
                    )
                except redis.WatchError:
                    continue  # another client raced us; retry

        # Extremely unlikely with only a handful of concurrent writers, but
        # fail safe (deny) rather than silently skip the limit.
        return RateLimitResult(
            allowed=False,
            limit=limit,
            remaining=0,
            count=limit,
            reset_at_ms=now_ms + window_ms,
            key=logical_key,
            used_lua=False,
        )
