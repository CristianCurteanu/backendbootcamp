---
title: "Idempotency and Caching"
linkTitle: "Idempotency and Caching"
description: "Make writes safe to retry with idempotency keys, serve conditional GETs with ETag and 304, and cache expensive reads with a TTL and stampede protection."
weight: 4
---

{{< part "concept" "Networks repeat requests, so design for it" >}}

A client sends `POST /payments` and the connection drops before the response arrives. Did the payment happen? The client cannot know, so it **retries**. If the server treats the retry as a new request, the customer is charged twice. Retries come from clients, proxies, mobile networks and your own retry code, so they are normal, not exceptional.

An operation is **idempotent** if doing it many times has the same effect as doing it once. `GET`, `PUT` and `DELETE` are idempotent by definition. `POST` is not, so for important `POST` requests the client sends an **`Idempotency-Key`** header, a unique value per logical operation. The server stores the key with the **result**. A repeat with the same key returns the stored result instead of acting again. This is how payment APIs such as Stripe's work.

The same thinking applies to reads. Most reads are repeated, and most results change slowly. Two tools avoid repeating the work:

- **HTTP conditional requests.** The server sends an `ETag`. The client sends it back in `If-None-Match`. If nothing changed, the server answers **304 Not Modified** with no body.
- **Server-side caching** (cache-aside). Keep expensive results in memory or Redis for a short **TTL** (time to live). When many requests arrive for an expired entry at once, they all recompute it: a **cache stampede**. A **single-flight** lock lets one request recompute while the others wait for its result.

Caching has one hard problem, invalidation. Prefer short TTLs and keys that include everything the result depends on (user, language, filters).

```mermaid
flowchart LR
  C["Client + Idempotency-Key"] --> S{"Key seen?"}
  S -- "no" --> W["Do the work, store key + result in one transaction"]
  S -- "yes, same payload" --> R["Return the stored result"]
  S -- "yes, other payload" --> X["Reject with 422"]
```

{{< part "code" "Retry-safe writes and cheap reads" >}}

### Where the keys are stored

The key and the order are written in **one transaction**, so there is never an order without a record, or a record without an order. A unique constraint on the key is the lock.

```python {output=auto}
import asyncio
import hashlib
import json
import tempfile
from pathlib import Path
from typing import Annotated
from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    item: Mapped[str]
    quantity: Mapped[int]

class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    key: Mapped[str] = mapped_column(primary_key=True)
    request_hash: Mapped[str]
    response_json: Mapped[str]

engine = create_async_engine(f"sqlite+aiosqlite:///{Path(tempfile.mkdtemp()) / 'shop.db'}")
Session = async_sessionmaker(engine, expire_on_commit=False)

async def setup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def get_session():
    async with Session() as session:
        yield session

Db = Annotated[AsyncSession, Depends(get_session)]
asyncio.run(setup())
print(sorted(Base.metadata.tables))
```

### An idempotent POST endpoint

The first request creates the order and stores the response. A repeat with the same key and body replays it. The same key with a different body is a client bug, and it is rejected.

```python {cont=true}
class OrderCreate(BaseModel):
    item: str = Field(min_length=1)
    quantity: int = Field(gt=0)

app = FastAPI()

def fingerprint(body: OrderCreate) -> str:
    return hashlib.sha256(json.dumps(body.model_dump(), sort_keys=True).encode()).hexdigest()

async def stored_for(db: AsyncSession, key: str) -> IdempotencyRecord | None:
    return (await db.execute(select(IdempotencyRecord).where(IdempotencyRecord.key == key))).scalar_one_or_none()

@app.post("/orders", status_code=201)
async def create_order(body: OrderCreate, db: Db, response: Response,
                       idempotency_key: Annotated[str, Header(min_length=8, max_length=64)]):
    digest = fingerprint(body)
    existing = await stored_for(db, idempotency_key)
    if existing is None:
        order = Order(item=body.item, quantity=body.quantity)
        db.add(order)
        await db.flush()                                   # assigns order.id
        result = {"id": order.id, "item": order.item, "quantity": order.quantity}
        db.add(IdempotencyRecord(key=idempotency_key, request_hash=digest, response_json=json.dumps(result)))
        try:
            await db.commit()
            return result
        except IntegrityError:                             # a concurrent request stored the key first
            await db.rollback()
            existing = await stored_for(db, idempotency_key)
    if existing.request_hash != digest:
        raise HTTPException(422, "Idempotency-Key was already used with a different request")
    response.headers["Idempotency-Replayed"] = "true"
    response.status_code = 201
    return json.loads(existing.response_json)

client = TestClient(app)
headers = {"Idempotency-Key": "key-0001-abcd"}
first = client.post("/orders", json={"item": "pen", "quantity": 2}, headers=headers)
again = client.post("/orders", json={"item": "pen", "quantity": 2}, headers=headers)
print(first.json(), first.headers.get("idempotency-replayed"))
print(again.json(), again.headers.get("idempotency-replayed"))
print(client.post("/orders", json={"item": "ink", "quantity": 1}, headers=headers).status_code)
print(client.post("/orders", json={"item": "pen", "quantity": 2}).status_code)
```

### Duplicates that arrive at the same time

Two identical requests race. The unique key lets exactly one win, and the other replays the result. We count orders afterwards.

```python {cont=true}
import httpx

async def race():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        payload, key = {"item": "desk", "quantity": 1}, {"Idempotency-Key": "race-key-0001"}
        responses = await asyncio.gather(*(http.post("/orders", json=payload, headers=key) for _ in range(5)))
    async with Session() as session:
        desks = (await session.execute(select(Order).where(Order.item == "desk"))).scalars().all()
    return sorted({r.json()["id"] for r in responses}), len(desks), sorted({r.status_code for r in responses})

print(asyncio.run(race()))
```

### Conditional GET with ETag

Hash the representation and send it as an `ETag`. If the client sends the same value in `If-None-Match`, answer 304 and skip the body.

```python {cont=true}
from fastapi import Request

@app.get("/orders/{order_id}")
async def get_order(order_id: int, request: Request, db: Db):
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "order not found")
    body = {"id": order.id, "item": order.item, "quantity": order.quantity}
    etag = '"' + hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16] + '"'
    headers = {"ETag": etag, "Cache-Control": "private, max-age=0, must-revalidate"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(json.dumps(body), media_type="application/json", headers=headers)

fresh = client.get("/orders/1")
print(fresh.status_code, fresh.headers["etag"])
cached = client.get("/orders/1", headers={"If-None-Match": fresh.headers["etag"]})
print(cached.status_code, repr(cached.content))
```

### A TTL cache with single-flight

A dictionary with expiry times, and one lock per key so that only one coroutine recomputes. A fake clock makes expiry testable.

```python {cont=true}
class TTLCache:
    def __init__(self, ttl: float, clock):
        self.ttl, self.clock = ttl, clock
        self.items: dict[str, tuple[float, object]] = {}
        self.locks: dict[str, asyncio.Lock] = {}

    async def get_or_set(self, key: str, compute):
        hit = self.items.get(key)
        if hit and hit[0] > self.clock():
            return hit[1]
        lock = self.locks.setdefault(key, asyncio.Lock())
        async with lock:                                   # single flight
            hit = self.items.get(key)
            if hit and hit[0] > self.clock():              # another task filled it while we waited
                return hit[1]
            value = await compute()
            self.items[key] = (self.clock() + self.ttl, value)
            return value

now = [0.0]
cache = TTLCache(ttl=30, clock=lambda: now[0])
backend_calls = []

async def expensive():
    backend_calls.append(1)
    await asyncio.sleep(0.05)
    return {"report": "ready"}

async def burst():
    await asyncio.gather(*(cache.get_or_set("daily", expensive) for _ in range(20)))
    first = len(backend_calls)
    await cache.get_or_set("daily", expensive)                # still fresh
    now[0] = 31.0                                              # time passes beyond the TTL
    await cache.get_or_set("daily", expensive)
    return first, len(backend_calls)

print(asyncio.run(burst()))
asyncio.run(engine.dispose())
```

```text {filename="Output"}
['idempotency_records', 'orders']
{'id': 1, 'item': 'pen', 'quantity': 2} None
{'id': 1, 'item': 'pen', 'quantity': 2} true
422
422
([2], 1, [201])
200 "23300019d237f05b"
304 b''
(1, 2)
```

### Read the results

- The repeat with the same key and body returned the same order id with `Idempotency-Replayed: true`, and no second order was created. A different body under the same key got 422, and a missing key got 422.
- Five simultaneous identical requests produced one order. Every response carried that same id, and the status stayed 201.
- The second `GET` with the matching `ETag` returned 304 with an empty body.
- Twenty parallel requests for a cold cache entry made one backend call. After the TTL passed, a single new call refreshed it.

{{< part "ops" "Retry safety and caches in production" >}}

- **Store the key and the result atomically.** If you save the key first and the result later, a crash leaves a key with no result, and retries get stuck. Write both in the transaction that does the work, as above.
- **Expire keys.** Keep idempotency records for 24 hours or the longest retry window you support, then purge them. A table that grows forever becomes a problem.
- **Scope keys.** Combine the key with the authenticated user or tenant, so one customer's key cannot collide with another's, and a guessed key does not reveal someone else's result.
- **Decide what a replay returns.** Return the original status and body. Also return the original error for failures that are final (a validation error) but allow retry after temporary failures (a 503).
- **Cache per user carefully.** A shared cache keyed only by URL can serve one user's data to another. Include the user or tenant in the key, or mark responses `Cache-Control: private`.
- **Add jitter to TTLs.** Many entries that expire at the same moment cause a spike. Add a random few percent to each TTL.
- **In-process caches are per worker.** Four workers means four caches and four recomputations. For one shared cache use Redis, with the same single-flight idea (a short lock key).
- **Never cache errors blindly.** A cached 500 outlives the incident. Cache successes, and failures only for a very short time.
- **Measure the hit rate.** Export hits, misses and compute time. A cache with a low hit rate only adds complexity.

| Symptom | Likely cause | First action |
|---|---|---|
| Customers charged twice after timeouts | No idempotency key on `POST` | Require the header, store results |
| Retry returns 500 forever | Key stored without result | Write key and result in one transaction |
| Backend spikes every 5 minutes | Cache stampede at expiry | Single flight, TTL jitter |
| One user sees another's data | Cache key lacks user | Include user or tenant in the key |

{{< part "impact" "What you can do now" >}}

- Make `POST` operations safe to retry with idempotency keys, including under concurrent duplicates.
- Serve conditional GET with `ETag` and `304`, and set `Cache-Control` on purpose.
- Add a TTL cache with stampede protection, and know where in-process caches stop working.
- Reason about key scoping, expiry and failure handling.

{{< callout type="exercise" title="Exercise: An idempotent counter increment" >}}
Write `POST /counters/{name}/increment` that increases a stored counter by 1 and returns `{"name": ..., "value": ...}`. Require an `Idempotency-Key` header. The same key must never increment twice: store `(key, name, value)` in the same transaction as the increment (use a unique key on the idempotency table), and return the stored value for a repeat. Test: three requests with key `a-key-0001`, then one with `a-key-0002`. The values must be `1, 1, 1, 2`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import asyncio
import tempfile
from pathlib import Path
from typing import Annotated
from fastapi import Depends, FastAPI, Header
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class Counter(Base):
    __tablename__ = "counters"
    name: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[int] = mapped_column(default=0)

class Applied(Base):
    __tablename__ = "applied"
    key: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    value: Mapped[int]

engine = create_async_engine(f"sqlite+aiosqlite:///{Path(tempfile.mkdtemp()) / 'c.db'}")
Session = async_sessionmaker(engine, expire_on_commit=False)

async def setup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with Session() as session:
        session.add(Counter(name="visits"))
        await session.commit()

asyncio.run(setup())

async def get_session():
    async with Session() as session:
        yield session

app = FastAPI()

@app.post("/counters/{name}/increment")
async def increment(name: str, db: Annotated[AsyncSession, Depends(get_session)],
                    idempotency_key: Annotated[str, Header(min_length=8)]):
    done = (await db.execute(select(Applied).where(Applied.key == idempotency_key))).scalar_one_or_none()
    if done:
        return {"name": done.name, "value": done.value}
    await db.execute(update(Counter).where(Counter.name == name).values(value=Counter.value + 1))
    value = (await db.execute(select(Counter.value).where(Counter.name == name))).scalar_one()
    db.add(Applied(key=idempotency_key, name=name, value=value))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        done = (await db.execute(select(Applied).where(Applied.key == idempotency_key))).scalar_one()
        return {"name": done.name, "value": done.value}
    return {"name": name, "value": value}

client = TestClient(app)
values = [client.post("/counters/visits/increment", headers={"Idempotency-Key": k}).json()["value"]
          for k in ["a-key-0001", "a-key-0001", "a-key-0001", "a-key-0002"]]
assert values == [1, 1, 1, 2], values
assert client.post("/counters/visits/increment").status_code == 422
asyncio.run(engine.dispose())
```

</details>

{{< quiz id="fa16a" q="Why store the idempotency key and the result in the same transaction as the work?" options="So a crash cannot leave work done with no record, or a record with no work|To make the key shorter|Because databases forbid separate writes" answer="0" explain="Writing them together makes the operation atomic. A retry then finds either nothing or a complete result." >}}

{{< quiz id="fa16b" q="What does a 304 response to a conditional GET mean?" options="The cached copy is still valid, no body is sent|The resource moved permanently|The server rejected the ETag" answer="0" explain="304 Not Modified tells the client that its stored version is current, so the server sends headers only." >}}

**Further reading**

- [IETF draft: The Idempotency-Key HTTP Header Field](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/)
- [Stripe: Idempotent requests](https://docs.stripe.com/api/idempotent_requests)
- [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111.html)
- [MDN: HTTP conditional requests](https://developer.mozilla.org/en-US/docs/Web/HTTP/Conditional_requests)
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), on exactly-once semantics and idempotence.
- Alex Xu and Sahn Lam, *System Design Interview, Volume 2* (ByteByteGo, 2022), the chapter on payment systems.
