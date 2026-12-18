---
title: "Rate Limiting and Abuse Protection"
linkTitle: "Rate Limiting and Abuse Protection"
description: "Limit request rates with a token bucket, identify clients safely behind proxies, protect login endpoints, cap request sizes and plan distributed limits."
weight: 4
---

{{< part "concept" "Capacity is shared, so someone has to say no" >}}

Every API has finite capacity: CPU, database connections, downstream quotas. Without limits, one buggy client in a retry loop, one scraper or one attacker trying a million passwords can use all of it, and every other user suffers. **Rate limiting** is the protection that fairly says "slow down" (HTTP **429 Too Many Requests**) before the system falls over.

Limits serve four goals: **availability** (one client cannot starve others), **cost control** (expensive calls and paid downstream APIs), **security** (brute force, credential stuffing, enumeration) and **fairness** (plans such as free and pro).

The common algorithms:

| Algorithm | Idea | Behavior |
|---|---|---|
| **Fixed window** | Count requests per clock minute | Simple, but allows a double burst at the boundary |
| **Sliding window** | Count over the last 60 seconds | Smoother, a bit more state |
| **Token bucket** | A bucket refills at a steady rate, a request takes a token | Allows short **bursts**, enforces the **average** rate |
| **Concurrency limit** | At most N requests in flight | Protects slow, expensive operations |

The **token bucket** is the usual choice. It has a **capacity** (burst size) and a **refill rate**. A client that is quiet builds up tokens and may then burst. A client that keeps hammering gets exactly the refill rate.

A good 429 response tells the client **when to retry**: the `Retry-After` header (seconds), and ideally the `RateLimit-*` headers that describe the policy. Well-behaved clients then back off instead of retrying harder.

The first design question is **whom to limit**: the user, the API key, the IP address, or a combination. Pick the most specific identity you trust. The IP is weak (many users share one behind NAT) but it is all you have before login.

```mermaid
flowchart LR
  R["Request"] --> I["Identify client (key, user, IP)"] --> B{"Token available?"}
  B -- "yes" --> E["Handle request"]
  B -- "no" --> T["429 + Retry-After"]
```

{{< part "code" "A token bucket and where to apply it" >}}

### A token bucket you can test

The bucket takes the clock as an argument, so a test can move time forward without sleeping. `allow` returns whether the request may proceed and how long to wait if not.

```python {output=auto}
from dataclasses import dataclass

@dataclass
class TokenBucket:
    capacity: float
    refill_per_second: float
    tokens: float = None
    updated: float = 0.0

    def __post_init__(self):
        if self.tokens is None:
            self.tokens = self.capacity

    def allow(self, now: float, cost: float = 1.0) -> tuple[bool, float]:
        elapsed = max(0.0, now - self.updated)
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_per_second)
        self.updated = now
        if self.tokens >= cost:
            self.tokens -= cost
            return True, 0.0
        return False, (cost - self.tokens) / self.refill_per_second

bucket = TokenBucket(capacity=3, refill_per_second=1, updated=100.0)
print([bucket.allow(100.0)[0] for _ in range(5)])      # a burst of 3 passes, then blocked
allowed, wait = bucket.allow(100.0)
print(allowed, round(wait, 2))
print(bucket.allow(101.0)[0], bucket.allow(101.0)[0])    # one second later: one token refilled
print(bucket.allow(200.0)[0], round(bucket.tokens, 1))   # long idle: refills only up to capacity
```

### A limiter dependency with 429 and Retry-After

One bucket per client key, created on first use. The dependency raises 429 with the headers a client needs to back off.

```python {cont=true}
import math
import time
from typing import Annotated, Callable
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

class RateLimiter:
    def __init__(self, capacity: int, per_second: float, clock: Callable[[], float] = time.monotonic):
        self.capacity, self.per_second, self.clock = capacity, per_second, clock
        self.buckets: dict[str, TokenBucket] = {}

    def check(self, key: str, cost: float = 1.0) -> None:
        now = self.clock()
        bucket = self.buckets.setdefault(key, TokenBucket(self.capacity, self.per_second, updated=now))
        allowed, wait = bucket.allow(now, cost)
        if not allowed:
            raise HTTPException(
                429, "rate limit exceeded",
                headers={"Retry-After": str(math.ceil(wait)), "RateLimit-Limit": str(self.capacity),
                         "RateLimit-Remaining": "0"})

clock_now = [1000.0]
limiter = RateLimiter(capacity=2, per_second=1, clock=lambda: clock_now[0])

def client_key(request: Request) -> str:
    return request.headers.get("x-api-key") or (request.client.host if request.client else "unknown")

def rate_limit(request: Request) -> None:
    limiter.check(client_key(request))

app = FastAPI()

@app.get("/search", dependencies=[Depends(rate_limit)])
def search():
    return {"results": []}

client = TestClient(app)
print([client.get("/search", headers={"X-API-Key": "key-a"}).status_code for _ in range(3)])
blocked = client.get("/search", headers={"X-API-Key": "key-a"})
print(blocked.status_code, blocked.headers["retry-after"], blocked.headers["ratelimit-remaining"])
print(client.get("/search", headers={"X-API-Key": "key-b"}).status_code)    # another client is unaffected
clock_now[0] += 2.0
print(client.get("/search", headers={"X-API-Key": "key-a"}).status_code)    # tokens refilled
```

### A stricter limit for login attempts

Login endpoints are the target of password guessing. Limit by the **username and IP together**, with a small bucket, so an attacker cannot try many passwords for one account.

```python {cont=true}
login_limiter = RateLimiter(capacity=5, per_second=1 / 60, clock=lambda: clock_now[0])    # 5 tries, then one per minute

@app.post("/login")
def login(request: Request, username: str, password: str):
    login_limiter.check(f"{username.lower()}|{request.client.host}")
    if password != "right-password":
        raise HTTPException(401, "incorrect username or password")
    return {"ok": True}

attempts = [client.post("/login?username=Ada&password=guess").status_code for _ in range(7)]
print(attempts)
print(client.post("/login?username=Bo&password=right-password").status_code)
```

### Charge more for expensive calls

A cost lets one limiter protect cheap and expensive routes with one budget.

```python {cont=true}
heavy_limiter = RateLimiter(capacity=10, per_second=1, clock=lambda: clock_now[0])

@app.post("/reports")
def reports(request: Request):
    heavy_limiter.check(client_key(request), cost=5)       # a report costs five tokens
    return {"queued": True}

print([client.post("/reports", headers={"X-API-Key": "key-c"}).status_code for _ in range(3)])
```

### Find the real client IP behind a proxy

Behind a load balancer every request seems to come from the proxy. Trust `X-Forwarded-For` only when the direct peer is a proxy you control, and read it from the right end.

```python {cont=true}
TRUSTED_PROXIES = {"10.0.0.5"}

def real_ip(peer: str, forwarded_for: str | None) -> str:
    if peer not in TRUSTED_PROXIES or not forwarded_for:
        return peer                                         # never trust the header from strangers
    hops = [h.strip() for h in forwarded_for.split(",")]
    for hop in reversed(hops):                              # walk from the nearest hop
        if hop not in TRUSTED_PROXIES:
            return hop
    return peer

print(real_ip("203.0.113.9", "1.1.1.1"))                    # attacker sets the header, ignored
print(real_ip("10.0.0.5", "198.51.100.7, 10.0.0.5"))
print(real_ip("10.0.0.5", "6.6.6.6, 198.51.100.7, 10.0.0.5"))    # a spoofed first entry is ignored
```

```text {filename="Output"}
[True, True, True, False, False]
False 1.0
True False
True 2.0
[200, 200, 429]
429 1 0
200
200
[401, 401, 401, 401, 401, 429, 429]
200
[200, 200, 429]
203.0.113.9
198.51.100.7
198.51.100.7
```

### Read the results

- The bucket allowed a burst of three, refused the fourth and fifth, said how long to wait, refilled one token per second, and never held more than its capacity after a long idle time.
- A request beyond the burst got 429 with `Retry-After`. A different key had its own bucket, and after two seconds the first key could call again.
- After five login attempts for the same user and IP, the sixth and seventh were refused, while another user was unaffected.
- A report cost five tokens, so only two fit in a bucket of ten.
- A client-supplied `X-Forwarded-For` was ignored unless the direct peer was a trusted proxy.

{{< part "ops" "Limits that hold in production" >}}

- **In-process limits are per worker.** With four workers and four instances a "10 per second" limit is really up to 160. For exact limits use a shared store, normally **Redis**, with an **atomic** script (Lua or `INCR` with `EXPIRE`) so that concurrent requests cannot both pass. Libraries such as `slowapi` and `fastapi-limiter` wrap this. Keep the limiter in the proxy or API gateway when possible (nginx `limit_req`, Envoy, Cloudflare), where it protects before Python runs.
- **Fail open or closed?** Decide what happens if Redis is down. For general limits, **fail open** (allow) so that a cache outage is not an API outage. For login and payment limits, consider failing closed.
- **Bound the memory.** A dictionary of buckets keyed by IP grows without limit. Expire idle buckets, or use a TTL store, or an attacker can fill your memory with fake keys.
- **Return useful headers.** `Retry-After` is standard. `RateLimit-Limit`, `RateLimit-Remaining` and `RateLimit-Reset` follow an IETF draft and are widely used. Document your policy.
- **Do not rely on the IP alone.** Many real users share an address (offices, mobile carriers), and attackers rotate addresses. Combine per-IP, per-account and per-API-key limits.
- **Slow down attackers, not users.** For login, add exponential delay and notify the account owner after repeated failures, instead of locking accounts outright. A hard lockout lets an attacker lock out any user (a denial of service).
- **Cap body size and time.** Limit request bodies at the proxy (for example 1 MB), set server timeouts, and cap concurrency for slow endpoints with a semaphore. Slow-loris style clients hold connections open without sending much.
- **Protect expensive parts first.** Search, exports, report generation and AI calls deserve stricter limits than reads of single records.
- **Test with a fake clock.** Injecting the clock, as above, makes limits testable in milliseconds.

| Symptom | Likely cause | First action |
|---|---|---|
| Limits seem to allow far more than configured | Per-worker counters | Use Redis or limit at the proxy |
| All users blocked at once | Everyone shares the proxy's IP | Use the real client IP or the API key |
| Memory grows steadily | Buckets never expire | TTL on keys or a bounded cache |
| Clients hammer harder after a 429 | No `Retry-After`, client retries at once | Send `Retry-After`, document backoff |

{{< part "impact" "What you can do now" >}}

- Implement and test a token bucket, and explain bursts, refill and capacity.
- Return correct 429 responses, and choose identities for per-client limits.
- Protect login endpoints and expensive routes with tighter limits and costs.
- Identify clients correctly behind proxies, and plan limits for several workers.

{{< callout type="exercise" title="Exercise: A plan-aware limiter" >}}
Write a dependency `plan_limit` that reads the `X-Plan` header (`free` or `pro`, default `free`) and `X-API-Key`. Free keys get a bucket of capacity 2 with refill 1 token per 10 seconds, and pro keys capacity 10 with refill 1 per second. Use a fake clock. Apply it to `GET /data`. Check that a free key gets 2 successes and then 429, that a pro key gets 10 successes, and that after 20 fake seconds the free key can call twice again.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import math
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

class Bucket:
    def __init__(self, capacity, per_second, now):
        self.capacity, self.per_second, self.tokens, self.updated = capacity, per_second, capacity, now

    def take(self, now):
        self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.per_second)
        self.updated = now
        if self.tokens >= 1:
            self.tokens -= 1
            return 0
        return math.ceil((1 - self.tokens) / self.per_second)

PLANS = {"free": (2, 0.1), "pro": (10, 1.0)}
buckets: dict[str, Bucket] = {}
now = [0.0]

def plan_limit(x_api_key: str = Header(), x_plan: str = Header(default="free")):
    if x_plan not in PLANS:
        raise HTTPException(422, "unknown plan")
    capacity, rate = PLANS[x_plan]
    bucket = buckets.setdefault(x_api_key, Bucket(capacity, rate, now[0]))
    wait = bucket.take(now[0])
    if wait:
        raise HTTPException(429, "rate limit exceeded", headers={"Retry-After": str(wait)})

app = FastAPI()

@app.get("/data", dependencies=[Depends(plan_limit)])
def data():
    return {"ok": True}

client = TestClient(app)
free = {"X-API-Key": "free-key"}
pro = {"X-API-Key": "pro-key", "X-Plan": "pro"}
assert [client.get("/data", headers=free).status_code for _ in range(3)] == [200, 200, 429]
assert [client.get("/data", headers=pro).status_code for _ in range(11)] == [200] * 10 + [429]
now[0] += 20
assert [client.get("/data", headers=free).status_code for _ in range(3)] == [200, 200, 429]
assert client.get("/data", headers={"X-API-Key": "k", "X-Plan": "gold"}).status_code == 422
```

</details>

{{< quiz id="fa20a" q="What does a token bucket allow that a fixed minimum delay between requests does not?" options="Short bursts while keeping the average rate|Unlimited requests|Only one request per minute" answer="0" explain="Unused tokens accumulate up to the bucket capacity, so a quiet client may burst, while the refill rate caps the long-term average." >}}

{{< quiz id="fa20b" q="When may you use the X-Forwarded-For header to find the client IP?" options="Only when the direct peer is a proxy you trust|Always|Never" answer="0" explain="Any client can send that header. It is meaningful only when your own proxy set or appended it, so check the peer first." >}}

**Further reading**

- [RFC 6585: 429 Too Many Requests](https://www.rfc-editor.org/rfc/rfc6585.html#section-4)
- [IETF draft: RateLimit header fields for HTTP](https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/)
- [OWASP API Security Top 10 (2023): API4 Unrestricted Resource Consumption](https://owasp.org/API-Security/editions/2023/en/0xa4-unrestricted-resource-consumption/)
- [OWASP: Authentication Cheat Sheet, brute force protection](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
- [Redis: Rate limiting patterns](https://redis.io/glossary/rate-limiting/)
- Alex Xu, *System Design Interview* (Byte Code LLC, 2020), the chapter on designing a rate limiter.
- Neil Madden, *API Security in Action* (Manning, 2020), the chapter on securing service-to-service and rate limiting.
