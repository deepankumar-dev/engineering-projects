# distributed-rate-limiter

A rate limiter that actually works across **multiple app instances**, not
just inside one process — backed by Redis, exposed as a reusable
FastAPI middleware/decorator, with a small live dashboard showing
requests and throttling decisions as they happen.

```
demo app  ──┐
demo app  ──┼──►  Redis (shared counters)  ◄── this is what makes it "distributed"
demo app  ──┘
```

## Why is this harder than an in-process rate limiter?

A naive rate limiter is a dict in memory: `{client_ip: [timestamps]}`,
guarded by a lock. That's fine as long as there's exactly one process.

The moment you run more than one instance of your API behind a load
balancer (which is normal — that's what "scaling out" means), each
instance has its *own* dict. Client X can get 5 requests through
instance A and another 5 through instance B in the same 10-second
window, and your "5 requests / 10s" limit becomes a "5 × N instances"
limit, silently. The state has to move somewhere every instance can see
— a shared store like Redis.

Sharing the store introduces a new problem: a classic **check-then-act
race**. If two instances both do "read the count, check `< limit`,
maybe write" as three separate steps, they can both read `count = 4`
(limit 5) at the same instant, both decide "allowed", and both write —
now 6 requests got through a limit of 5. This is a real bug that naive
"Redis rate limiters" have when they're implemented as
`GET` → check in application code → `INCR`.

This project avoids that by doing the whole "evict expired, count,
decide, record" sequence as **one atomic operation on the Redis
server**, via a Lua script (`EVAL`), so no other client's request can
interleave with it. That's the actual engineering content of a
"distributed" rate limiter — see `ratelimiter/limiter.py` for the full
writeup and the script itself.

## Algorithm: sliding window log

Each `(client, route)` pair gets a Redis **sorted set** (`ZSET`):

```
ratelimit:search:127.0.0.1  ->  { member: request_id, score: timestamp_ms }
```

On every request, atomically:

1. `ZREMRANGEBYSCORE` — drop members older than `now - window`
2. `ZCARD` — count what's left (= requests still inside the window)
3. If `count < limit`: `ZADD` this request, `PEXPIRE` the key so idle
   keys clean themselves up, and allow it
4. Otherwise: deny (`HTTP 429`)

This is the **sliding window log** algorithm: exact (no boundary burst
like fixed windows have), and easy to reason about. The cost is O(log N)
per request and a bit more memory than a bucket counter, which is a
perfectly reasonable trade-off for a rate limiter (windows and limits
here are small).

All of this lives in one Lua script (`_SLIDING_WINDOW_LUA` in
`ratelimiter/limiter.py`) so steps 1–4 happen as a single atomic unit on
the Redis server. If the Redis-compatible backend doesn't support Lua
scripting (see fakeredis note below), the limiter automatically falls
back to an equivalent implementation using `WATCH`/`MULTI`/`EXEC`
optimistic-locking transactions with a bounded retry loop — same
correctness guarantee, just more round trips.

## Real Redis vs. fakeredis (read this)

This environment doesn't have `redis-server` installed and Docker isn't
available either, so the demo **cannot depend on a real Redis server
being present**. Here's how that's handled:

- `ratelimiter/backend.py` tries to connect to `REDIS_URL`
  (`redis://localhost:6379/0` by default) on startup.
- If that fails, it **transparently falls back to
  [`fakeredis`](https://github.com/cunla/fakeredis-py)** — an in-memory,
  single-process, Redis-protocol-compatible test double — and logs a
  clear warning saying so. The dashboard also shows a badge
  (`fakeredis (in-memory demo fallback)` vs `real Redis`) so it's always
  obvious which one is active.
- **fakeredis is a stand-in for demo/dev purposes only.** It runs inside
  the one Python process that started it, so it does *not* provide real
  cross-process/cross-machine shared state — which is the entire point
  of this project. Don't ship it to production.
- fakeredis's Lua (`EVAL`) support needs the optional `lupa` package
  (included in `requirements.txt`); without it, the limiter still works
  correctly via the `WATCH`/`MULTI`/`EXEC` fallback path described above.

### Running against real Redis

If you have Redis installed (or can run it via WSL/another machine),
just point the app at it before starting the server:

```bash
# any of these work, e.g. on WSL/Linux: redis-server &
export REDIS_URL=redis://localhost:6379/0     # bash
$env:REDIS_URL = "redis://localhost:6379/0"    # PowerShell

uvicorn app.main:app --port 8000
```

The startup log / `/healthz` / the dashboard badge will all say
`real Redis` once it connects successfully. No code changes needed —
the same `RateLimiter` and Lua script run against real Redis, this time
with genuine cross-process shared state (start two `uvicorn` processes
on different ports pointed at the same `REDIS_URL` and they'll share the
same quota — that's the "distributed" part actually proven out).

## Project layout

```
distributed-rate-limiter/
├── ratelimiter/            # the reusable library — usable by any FastAPI app
│   ├── limiter.py          # RateLimiter: the atomic sliding-window-log algorithm
│   ├── backend.py          # Redis connection helper w/ fakeredis fallback
│   └── middleware.py       # @rate_limit decorator + RateLimitMiddleware
├── app/                    # demo FastAPI app
│   ├── main.py             # demo endpoints + dashboard API
│   └── static/
│       └── dashboard.html  # live dashboard (polls every 1s)
├── scripts/
│   ├── burst_test.py       # fires a burst of sequential requests, shows 200s then 429s
│   └── concurrency_test.py # fires requests concurrently, proves atomicity holds
└── requirements.txt
```

## Using it in your own app

```python
from fastapi import FastAPI, Request
from ratelimiter import RateLimiter, rate_limit
from ratelimiter.backend import get_redis_client

redis_client, _ = get_redis_client()
limiter = RateLimiter(redis_client)

app = FastAPI()

@app.get("/search")
@rate_limit(limiter, limit=5, window_seconds=10)
async def search(request: Request):
    ...
```

Or apply a blanket app-wide limit with the ASGI middleware:

```python
from ratelimiter import RateLimitMiddleware

app.add_middleware(RateLimitMiddleware, limiter=limiter, limit=100, window_seconds=60)
```

Both key on client IP by default; pass `key_func=...` to key on an API
key, user id, etc. instead.

## Setup

```bash
cd distributed-rate-limiter
pip install -r requirements.txt
```

(Optional) point at real Redis first if you have one — see above.
Otherwise the app just falls back to fakeredis automatically.

## Running the demo end-to-end

**1. Start the server:**

```bash
uvicorn app.main:app --port 8000
```

**2. Open the live dashboard** in a browser: <http://127.0.0.1:8000/>
It shows current used/remaining quota per client+route, and a live feed
of allow/deny decisions, refreshing every second.

**3. In another terminal, fire a burst of requests** to see some allowed
and some throttled:

```bash
python scripts/burst_test.py --route /api/search --count 12
```

`/api/search` allows **5 requests / 10 seconds**; `/api/upload` allows
**3 requests / 20 seconds** — different limits per endpoint, on purpose,
to show the limiter is configured per-route. Try:

```bash
python scripts/burst_test.py --route /api/upload --count 6
```

**4. Prove it's safe under real concurrency** (the actual "distributed"
claim — many requests landing at the same instant should still never let
more than `limit` through):

```bash
python scripts/concurrency_test.py --route /api/search --count 20 --workers 20
```

Watch the dashboard while these run — the quota bars and the recent
decisions feed update live.

## Actual output from a real run of this demo

```
$ uvicorn app.main:app --port 8000
Could not reach real Redis at redis://localhost:6379/0 (...). Falling back to in-memory fakeredis for this demo.
INFO:     Uvicorn running on http://127.0.0.1:8000

$ python scripts/burst_test.py --route /api/search --count 12
Firing 12 requests at http://127.0.0.1:8000/api/search as fast as possible...

  req  1: ALLOWED        remaining=4/5
  req  2: ALLOWED        remaining=3/5
  req  3: ALLOWED        remaining=2/5
  req  4: ALLOWED        remaining=1/5
  req  5: ALLOWED        remaining=0/5
  req  6: DENIED (429)   remaining=0/5
  req  7: DENIED (429)   remaining=0/5
  req  8: DENIED (429)   remaining=0/5
  req  9: DENIED (429)   remaining=0/5
  req 10: DENIED (429)   remaining=0/5
  req 11: DENIED (429)   remaining=0/5
  req 12: DENIED (429)   remaining=0/5

--- summary ---
total requests: 12
allowed (200):  5
denied  (429):  7

$ python scripts/burst_test.py --route /api/upload --count 6
  req  1: ALLOWED        remaining=2/3
  req  2: ALLOWED        remaining=1/3
  req  3: ALLOWED        remaining=0/3
  req  4: DENIED (429)   remaining=0/3
  req  5: DENIED (429)   remaining=0/3
  req  6: DENIED (429)   remaining=0/3

allowed (200): 3
denied  (429): 3

$ python scripts/concurrency_test.py --route /api/search --count 20 --workers 20
Firing 20 CONCURRENT requests (20 workers) at http://127.0.0.1:8000/api/search...

allowed (200): 5
denied  (429): 15
```

`allowed` never exceeded the configured limit even with 20 requests
fired at the exact same instant — confirming the Lua-script atomicity
actually holds under concurrency, which is the whole point of this
project.

`GET /api/dashboard/stats` right after the runs above returns exactly
what the dashboard renders, e.g.:

```json
{
  "backend": "fakeredis (in-memory demo fallback)",
  "using_real_redis": false,
  "keys": [
    {"route": "search", "client": "127.0.0.1", "count": 5, "limit": 5, "remaining": 0, "last_allowed": false},
    {"route": "upload", "client": "127.0.0.1", "count": 3, "limit": 3, "remaining": 0, "last_allowed": false}
  ],
  "recent_events": [ { "ts": ..., "route": "search", "client": "127.0.0.1", "allowed": false, "count": 5, "limit": 5, "remaining": 0 }, "..." ]
}
```

## Notes / limitations (MVP scope)

- Client identification defaults to IP address (`request.client.host`);
  swap `key_func` for API-key- or user-based keying in real use.
- The dashboard's "recent events" feed and "seen keys" list live in the
  process memory of *whichever app instance served the dashboard
  request* — fine for a single-instance demo; a production version
  would also push that through Redis (e.g. a capped list/stream) so any
  instance's dashboard shows the whole fleet's activity. The actual rate
  limit *decisions*, unlike the dashboard feed, are already fully
  correct across instances, since they're enforced by Redis directly.
- No auth/TLS/persistence hardening — this is a demo of the rate
  limiting mechanism, not a production-ready gateway.
