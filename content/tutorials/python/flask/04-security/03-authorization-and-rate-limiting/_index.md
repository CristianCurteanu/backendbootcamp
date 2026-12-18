---
title: "Authorization, API Keys and Rate Limiting"
linkTitle: "Authorization and Rate Limiting"
description: "Decide what each caller may do: deny by default, role and object-level checks that stop IDOR, hashed API keys with scopes, and a token-bucket rate limiter."
weight: 3
---

{{< part "concept" "Authentication says who, authorization says what" >}}

Knowing **who** is calling (authentication) does not decide **what** they may do (authorization). Broken access control is the first item of the OWASP Top 10 and, in APIs, **Broken Object Level Authorization (BOLA)**, also called **IDOR** (insecure direct object reference), tops the API list. It is the bug where `GET /orders/42` returns the order to anyone who is logged in, because the code checked *that* you are authenticated, not that order 42 is **yours**.

A reliable authorization design has four habits:

1. **Deny by default.** Every route requires authentication unless it is explicitly marked public. A forgotten decorator on a new route then fails closed, not open. In Flask you can enforce this centrally in one `before_request` hook.
2. **Check at the object, not just at the route.** Role checks (`admin`, `editor`) answer "may this kind of user use this feature?". Object checks answer "may *this* user touch *this* record?". The safest pattern is to **scope the query**: `select(Order).where(Order.id == id, Order.owner_id == user.id)`. When the row does not belong to the caller it simply does not exist, and you return `404` and leak nothing (a `403` confirms the id is valid).
3. **Keep policy in one place.** A function such as `can(user, "refund", order)` is easier to test and audit than conditions scattered across views. Tests should cover the matrix of roles and ownership.
4. **Least privilege for machines.** API keys and tokens should carry **scopes** (`orders:read`), be stored **hashed** (like passwords, but a fast hash is fine for high-entropy random keys), be shown only once, and be revocable and rotatable.

The other half of protecting an API is **rate limiting**. It limits abuse (credential stuffing, scraping), contains accidents (a client with a retry loop) and shares capacity fairly. The common algorithms are:

- **Fixed window**: count requests per minute. Simple, but allows a burst of twice the limit around the window boundary.
- **Sliding window**: counts the last N seconds exactly (a log) or approximately (weighted windows). Smoother, more memory.
- **Token bucket**: a bucket refills at a steady rate up to a capacity, and each request takes a token. It allows short bursts and enforces an average rate, and it is what most gateways use.

A good limiter identifies the caller (API key, user id, then IP), answers `429 Too Many Requests` with a **`Retry-After`** header, and exposes the remaining budget in headers so clients can slow down politely. In production the counters live in a **shared store** (Redis) so that all workers agree.

```mermaid
flowchart TD
  R["request"] --> A{"authenticated or public?"}
  A -->|"no"| U["401"]
  A -->|"yes"| L{"rate limit ok?"}
  L -->|"no"| T["429 + Retry-After"]
  L -->|"yes"| P{"role / scope allows the action?"}
  P -->|"no"| F["403"]
  P -->|"yes"| O{"object belongs to caller?"}
  O -->|"no"| N["404"]
  O -->|"yes"| OK["200"]
```

{{< part "code" "Default deny, object scope, API keys and a limiter" >}}

### Users, data and a deny-by-default hook

Routes are protected unless they carry the `@public` mark, and a `before_request` hook enforces it for the whole app. A `requires` decorator adds role checks. The identity comes from an `X-Api-Key` header or a session user, to keep the example short.

```python {output=auto}
import hashlib
import hmac
import secrets
from functools import wraps

from flask import Flask, abort, g, jsonify, request

app = Flask(__name__)

USERS = {1: {"name": "ada", "role": "customer"}, 2: {"name": "grace", "role": "customer"}, 3: {"name": "root", "role": "admin"}}
ORDERS = {10: {"id": 10, "owner": 1, "total": 500}, 11: {"id": 11, "owner": 2, "total": 900}, 12: {"id": 12, "owner": 1, "total": 120}}

def public(view):
    view.is_public = True
    return view

def requires(*roles):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if g.user["role"] not in roles:
                abort(403, description="role not allowed")
            return view(*args, **kwargs)
        return wrapper
    return decorator

@app.before_request
def authenticate():
    view = app.view_functions.get(request.endpoint)
    g.user = None
    header = request.headers.get("X-User")
    if header and header.isdigit() and int(header) in USERS:
        g.user = {"id": int(header), **USERS[int(header)]}
    if g.user is None and not getattr(view, "is_public", False):
        abort(401)
```

### Object-level checks

The first route is **vulnerable**: it checks that someone is logged in, and nothing more. The second scopes the query to the owner, and an admin sees everything through an explicit policy function.

```python {cont=true}
def can_view(user, order):
    return user["role"] == "admin" or order["owner"] == user["id"]

@app.get("/vulnerable/orders/<int:order_id>")
def vulnerable_order(order_id):
    return ORDERS.get(order_id) or abort(404)

@app.get("/orders/<int:order_id>")
def get_order(order_id):
    order = ORDERS.get(order_id)
    if order is None or not can_view(g.user, order):
        abort(404)                                     # not yours looks the same as missing
    return order

@app.get("/orders")
def list_orders():
    return {"orders": [o for o in ORDERS.values() if can_view(g.user, o)]}

@app.delete("/orders/<int:order_id>")
@requires("admin")
def delete_order(order_id):
    ORDERS.pop(order_id, None)
    return "", 204

@app.get("/health")
@public
def health():
    return {"ok": True}

@app.get("/forgotten")
def forgotten():
    return {"secret": "would be open without the default-deny hook"}
```

### API keys with scopes, stored hashed

A key is `prefix.secret`. The prefix is stored in clear to find the record, and only a SHA-256 hash of the secret is stored. The comparison is constant time, and the scopes limit the key. The plaintext is shown once, at creation.

```python {cont=true}
API_KEYS = {}

def create_key(owner_id, scopes):
    prefix, secret = secrets.token_hex(4), secrets.token_urlsafe(24)
    API_KEYS[prefix] = {"hash": hashlib.sha256(secret.encode()).hexdigest(), "owner": owner_id, "scopes": set(scopes), "revoked": False}
    return f"{prefix}.{secret}"

def check_key(presented, needed_scope):
    prefix, _, secret = presented.partition(".")
    record = API_KEYS.get(prefix)
    digest = hashlib.sha256(secret.encode()).hexdigest()
    if not record or record["revoked"] or not hmac.compare_digest(record["hash"], digest):
        return None
    return record if needed_scope in record["scopes"] else False

@app.get("/api/orders")
@public
def api_orders():
    result = check_key(request.headers.get("X-Api-Key", ""), "orders:read")
    if result is None:
        abort(401)
    if result is False:
        abort(403, description="missing scope orders:read")
    return {"orders": [o["id"] for o in ORDERS.values() if o["owner"] == result["owner"]]}
```

### A token-bucket rate limiter

The bucket refills continuously. The clock is injected, so the example controls time and the output is stable. The hook runs before the view, identifies the caller by user or IP, and sets the standard headers.

```python {cont=true}
class TokenBucket:
    def __init__(self, rate_per_second, capacity, clock):
        self.rate, self.capacity, self.clock = rate_per_second, capacity, clock
        self.state = {}

    def take(self, key):
        now = self.clock()
        tokens, stamp = self.state.get(key, (self.capacity, now))
        tokens = min(self.capacity, tokens + (now - stamp) * self.rate)
        if tokens >= 1:
            self.state[key] = (tokens - 1, now)
            return True, int(tokens - 1), 0
        self.state[key] = (tokens, now)
        return False, 0, int((1 - tokens) / self.rate) + 1

clock = [0.0]
limiter = TokenBucket(rate_per_second=1, capacity=3, clock=lambda: clock[0])

@app.before_request
def rate_limit():
    if request.endpoint == "health":
        return
    key = f"user:{g.user['id']}" if g.user else f"ip:{request.remote_addr}"
    allowed, remaining, retry_after = limiter.take(key)
    g.rate_headers = {"X-RateLimit-Limit": "3", "X-RateLimit-Remaining": str(remaining)}
    if not allowed:
        response = jsonify(error="rate limit exceeded")
        response.status_code = 429
        response.headers["Retry-After"] = str(retry_after)
        return response

@app.after_request
def add_rate_headers(response):
    for name, value in getattr(g, "rate_headers", {}).items():
        response.headers.setdefault(name, value)
    return response
```

### Exercise the policy

Ada (user 1) is a customer. Each line first advances the clock by ten seconds so that the bucket is full again. The same ids are requested through the vulnerable and the scoped routes, then through an API key, and finally the limiter is pushed past its budget.

```python {cont=true}
c = app.test_client()
ada, grace, root = {"X-User": "1"}, {"X-User": "2"}, {"X-User": "3"}
print("no login       :", c.get("/orders/10").status_code, "| public health:", c.get("/health").status_code, "| forgotten route:", c.get("/forgotten").status_code)
def tick():
    clock[0] += 10                                   # let every bucket refill

tick()
print("vulnerable     :", c.get("/vulnerable/orders/11", headers=ada).status_code, "(ada reads grace's order)")
tick()
print("scoped         :", c.get("/orders/11", headers=ada).status_code, c.get("/orders/999", headers=ada).status_code, "| own:", c.get("/orders/10", headers=ada).status_code)
tick()
print("list           :", [o["id"] for o in c.get("/orders", headers=ada).get_json()["orders"]], [o["id"] for o in c.get("/orders", headers=root).get_json()["orders"]])
tick()
print("role           :", c.delete("/orders/10", headers=ada).status_code, c.delete("/orders/10", headers=root).status_code)

reader, writer = create_key(1, ["orders:read"]), create_key(2, ["orders:write"])
tick()
print("api keys       :", c.get("/api/orders", headers={"X-Api-Key": reader}).get_json(), c.get("/api/orders", headers={"X-Api-Key": writer}).status_code, c.get("/api/orders", headers={"X-Api-Key": "bad.key"}).status_code)
API_KEYS[reader.split(".")[0]]["revoked"] = True
tick()
print("after revoke   :", c.get("/api/orders", headers={"X-Api-Key": reader}).status_code, "| stored hash is not the key:", reader.split(".")[1] not in str(API_KEYS))

def tick():
    clock[0] += 10                                   # let every bucket refill

statuses = [c.get("/orders", headers=grace) for _ in range(5)]
print("burst of 5     :", [r.status_code for r in statuses], "| remaining:", [r.headers["X-RateLimit-Remaining"] for r in statuses[:3]], "| Retry-After:", statuses[3].headers["Retry-After"])
clock[0] += 2
print("2 seconds later:", [c.get("/orders", headers=grace).status_code for _ in range(3)])
```

```text {filename="Output"}
no login       : 401 | public health: 200 | forgotten route: 401
vulnerable     : 200 (ada reads grace's order)
scoped         : 404 404 | own: 200
list           : [10, 12] [10, 11, 12]
role           : 403 204
api keys       : {'orders': [12]} 403 401
after revoke   : 401 | stored hash is not the key: True
burst of 5     : [200, 200, 200, 429, 429] | remaining: ['2', '1', '0'] | Retry-After: 2
2 seconds later: [200, 200, 429]
```

### Read the results

- Without identity every route answered `401`, including the `/forgotten` route that has no decorator at all, because the hook denies by default. Only the route marked `@public` was open.
- The vulnerable route returned grace's order to ada (`200`), and the scoped route answered `404` for both someone else's order and a non-existent one, so nothing is confirmed. Ada saw her two orders, the admin saw all three, and deleting needed the admin role (`403` for ada, `204` for root).
- The API key with `orders:read` worked, the key with another scope got `403`, an invented key got `401`, and a revoked key stopped working. The stored value is the hash, not the key.
- The bucket allowed three requests and then returned `429` with `Retry-After`, along with decreasing remaining counts. After two seconds of refill, two more requests got through, and the third was limited again, which is the average rate of one per second.

{{< part "ops" "Authorization and limits in production" >}}

- **Write authorization tests as a matrix**: for each endpoint, each role and "own" versus "someone else's" object. Run them in CI, and add a test that every route is either marked public or rejects anonymous requests (iterate `app.url_map`).
- **Log denials.** Record `401`, `403` and `429` with user, route and object id. A burst of `403` and `404` on sequential ids is an enumeration attack, and should trigger an alert.
- **Prefer opaque ids for sensitive objects** (UUIDs) as defence in depth, but never as the only control. Always check ownership.
- **Treat API keys as credentials.** Show them once, store hashes, support multiple active keys for rotation, record last-used time, set expiry, and scan your repositories for leaked keys (secret scanning).
- **Rate limit at several layers.** A CDN or gateway limits volume at the edge, and the application limits per account and per route, with stricter rules for login, password reset and expensive endpoints. Use Redis (or the gateway's store) so that all workers share counters, and decide whether to fail open or closed when Redis is down.
- **Be careful with the client identity behind proxies.** Use the real client IP only through a trusted `ProxyFix`, otherwise attackers set `X-Forwarded-For` to dodge limits.
- **Return useful `429` responses**: `Retry-After`, a problem-details body, and a stable limit policy in your docs (the IETF `RateLimit` header fields are being standardized).
- **Review with a threat model.** Walk through each endpoint asking "who may call this, on whose data, how often, with what side effects?" before release.

| Symptom | Likely cause | First action |
|---|---|---|
| Users see each other's records | Object ownership not checked | Scope the query to the caller, add a test with two users |
| New endpoint is publicly reachable | A forgotten decorator, no default-deny | Add the central `before_request` check and a route audit test |
| Limits do not hold with several workers | In-process counters | Move counters to Redis or the gateway |
| Attackers bypass limits by rotating IPs | Only IP-based limits | Add per-account and per-key limits, and bot defences |

{{< part "impact" "What you can do now" >}}

- Design access control as deny by default, with role checks, object checks and one policy function.
- Prevent IDOR by scoping queries to the caller, and avoid confirming that other objects exist.
- Issue, store and verify API keys with scopes and revocation.
- Rate limit with a token bucket, and communicate limits through standard headers.

{{< callout type="exercise" title="Exercise: A tenant-scoped notes API" >}}
Build an app with notes `{id, tenant, text}` for tenants `a` and `b`, and a `before_request` hook that reads the tenant from the header `X-Tenant` and rejects missing or unknown tenants with `401`. `GET /notes` must list only the caller's tenant notes, and `GET /notes/<id>` must return `404` for a note from another tenant. Check that tenant `a` sees only its own notes, gets `404` for tenant `b`'s note id, and that a missing header gives `401`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from flask import Flask, abort, g, request

app = Flask(__name__)
NOTES = [{"id": 1, "tenant": "a", "text": "alpha"}, {"id": 2, "tenant": "b", "text": "beta"}, {"id": 3, "tenant": "a", "text": "gamma"}]

@app.before_request
def identify_tenant():
    tenant = request.headers.get("X-Tenant")
    if tenant not in {"a", "b"}:
        abort(401)
    g.tenant = tenant

@app.get("/notes")
def list_notes():
    return {"notes": [n["id"] for n in NOTES if n["tenant"] == g.tenant]}

@app.get("/notes/<int:note_id>")
def get_note(note_id):
    note = next((n for n in NOTES if n["id"] == note_id and n["tenant"] == g.tenant), None)
    return note or abort(404)

client = app.test_client()
assert client.get("/notes", headers={"X-Tenant": "a"}).get_json() == {"notes": [1, 3]}
assert client.get("/notes/2", headers={"X-Tenant": "a"}).status_code == 404
assert client.get("/notes/2", headers={"X-Tenant": "b"}).get_json()["text"] == "beta"
assert client.get("/notes").status_code == 401
```

</details>

{{< quiz id="fl43a" q="Why return 404 and not 403 for an object that belongs to someone else?" options="403 confirms that the object exists, which leaks information|404 is faster|403 is not an HTTP status" answer="0" explain="Answering the same way for missing and foreign objects stops enumeration. The caller learns nothing about ids they do not own." >}}

{{< quiz id="fl43b" q="What does a token bucket allow that a fixed window does not do well?" options="Short bursts while enforcing an average rate|Unlimited requests|Per-IP identification" answer="0" explain="The bucket holds up to its capacity of tokens, so a burst is possible, and refills at a steady rate so the average stays bounded. It also avoids the double burst at window boundaries." >}}

**Further reading**

- [OWASP API Security Top 10 (2023): API1 Broken Object Level Authorization](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/) and the [Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)
- [RFC 6585: Additional HTTP Status Codes](https://www.rfc-editor.org/rfc/rfc6585.html) (429) and [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#name-retry-after) (Retry-After)
- [Flask-Limiter documentation](https://flask-limiter.readthedocs.io/)
- Ross Anderson, *Security Engineering*, 3rd edition (Wiley, 2020), the chapter on access control.
- Neil Madden, *API Security in Action* (Manning, 2020), the chapters on authorization and rate limiting.
- Betsy Beyer et al., eds., *Site Reliability Engineering* (O'Reilly, 2016), the chapter on handling overload. Free at [sre.google](https://sre.google/sre-book/handling-overload/).
