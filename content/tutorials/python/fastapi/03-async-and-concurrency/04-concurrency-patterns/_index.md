---
title: "Concurrency Patterns"
linkTitle: "Concurrency Patterns"
description: "Call other services concurrently with gather and TaskGroup, bound parallelism with semaphores, add timeouts and partial results, and retry safely with backoff."
weight: 4
---

{{< part "concept" "Most backend latency is waiting on other services" >}}

A typical endpoint calls other systems: a user service, a pricing service, a recommendations service. Called one after another, the delays **add up**. Called **concurrently**, the response takes about as long as the slowest call. `asyncio` is built for exactly this, but concurrency adds new ways to fail, so you need a few firm patterns.

- **Fan out with a task group.** `asyncio.TaskGroup` (Python 3.11+) starts several tasks and waits for all. If one fails, the others are **cancelled**, and the errors are raised together as an `ExceptionGroup`. This *structured concurrency* guarantees that no task is left running after the block ends. `asyncio.gather` is looser: by default it does not cancel siblings on failure.
- **Bound parallelism.** Starting 10,000 calls at once overloads you and the downstream service. An `asyncio.Semaphore` limits how many run at the same time. This is the **bulkhead** pattern: one slow dependency cannot use all your capacity.
- **Always set a timeout.** A call without a timeout can wait forever and hold a connection. `asyncio.timeout()` puts a deadline on a block. Decide what to do on expiry: fail, or return a **degraded** answer without the optional part.
- **Retry carefully.** Retries fix short glitches, but they multiply load during an outage. Retry only **idempotent** operations, use **exponential backoff with jitter**, and cap attempts.

All of these protect two things: your **latency budget** (the time a client is willing to wait) and the **stability** of the services you call.

```mermaid
flowchart TD
  E["Endpoint"] --> G["TaskGroup"]
  G --> A["call A (timeout)"]
  G --> B["call B (timeout)"]
  G --> C["call C (timeout)"]
  A --> M["merge results, mark missing parts"]
  B --> M
  C --> M
```

{{< part "code" "Patterns, one at a time" >}}

### A downstream service to call

A mock transport plays the downstream services, so the example needs no network. Each path has its own delay, and `/flaky` fails the first time.

```python {output=auto}
import asyncio
import time
import httpx

calls = {"flaky": 0}
in_flight = {"now": 0, "max": 0}

async def downstream(request: httpx.Request) -> httpx.Response:
    in_flight["now"] += 1
    in_flight["max"] = max(in_flight["max"], in_flight["now"])
    try:
        name = request.url.path.strip("/")
        if name == "slow":
            await asyncio.sleep(1.0)
        elif name == "flaky":
            calls["flaky"] += 1
            if calls["flaky"] == 1:
                return httpx.Response(503, json={"error": "try again"})
            await asyncio.sleep(0.01)
        else:
            await asyncio.sleep(0.1)
        return httpx.Response(200, json={"service": name})
    finally:
        in_flight["now"] -= 1

client = httpx.AsyncClient(transport=httpx.MockTransport(downstream), base_url="http://svc")

async def timed(coro):
    started = time.perf_counter()
    result = await coro
    return result, time.perf_counter() - started

async def sequential():
    return [(await client.get(f"/{name}")).json()["service"] for name in ("users", "prices", "stock")]

async def concurrent():
    responses = await asyncio.gather(*(client.get(f"/{n}") for n in ("users", "prices", "stock")))
    return [r.json()["service"] for r in responses]

names, took = asyncio.run(timed(sequential()))
print(names, "sequential is slower than 0.25s:", took > 0.25)
names, took = asyncio.run(timed(concurrent()))
print(names, "concurrent is faster than 0.25s:", took < 0.25)
```

### Structured concurrency with TaskGroup

A task group cancels the other tasks when one fails, and collects errors into an `ExceptionGroup`. Use `except*` to handle them by type.

```python {cont=true}
async def fetch(name: str) -> str:
    response = await client.get(f"/{name}")
    response.raise_for_status()
    return response.json()["service"]

async def with_group(names):
    results = {}
    async with asyncio.TaskGroup() as group:
        tasks = {name: group.create_task(fetch(name)) for name in names}
    return {name: task.result() for name, task in tasks.items()}

print(asyncio.run(with_group(["users", "prices"])))

async def failing_group():
    codes = []
    try:
        async with asyncio.TaskGroup() as group:
            group.create_task(fetch("flaky"))      # returns 503 the first time
            group.create_task(fetch("slow"))       # would take a second
    except* httpx.HTTPStatusError as errors:       # a return is not allowed inside except*
        codes = [e.response.status_code for e in errors.exceptions]
    return codes

started = time.perf_counter()
print(asyncio.run(failing_group()), "slow task was cancelled:", time.perf_counter() - started < 0.5)
calls["flaky"] = 0
```

### Timeouts and a partial result

A deadline protects the latency budget. The optional part is dropped with a marker, so the client still gets the important data quickly.

```python {cont=true}
async def optional(name: str, seconds: float):
    try:
        async with asyncio.timeout(seconds):
            return await fetch(name)
    except TimeoutError:
        return None

async def dashboard():
    users, extra = await asyncio.gather(fetch("users"), optional("slow", 0.2))
    return {"users": users, "extra": extra, "degraded": extra is None}

result, took = asyncio.run(timed(dashboard()))
print(result, "answered within 0.5s:", took < 0.5)
```

### Bound concurrency with a semaphore

Twenty calls are scheduled, but only four run at a time. `in_flight` records the highest number of simultaneous calls.

```python {cont=true}
async def bounded(limit: int, count: int):
    in_flight["max"] = 0
    gate = asyncio.Semaphore(limit)

    async def one(i: int):
        async with gate:
            return await fetch("users")

    results = await asyncio.gather(*(one(i) for i in range(count)))
    return len(results), in_flight["max"]

print(asyncio.run(bounded(limit=4, count=20)))
```

### Retry with exponential backoff and jitter

Retry only the idempotent `GET`, wait longer each time with a random spread, and stop after a few attempts.

```python {cont=true}
import random

async def get_with_retry(path: str, attempts: int = 3, base: float = 0.01):
    for attempt in range(1, attempts + 1):
        response = await client.get(path)
        if response.status_code < 500:
            return response.json(), attempt
        if attempt == attempts:
            response.raise_for_status()
        delay = base * (2 ** (attempt - 1)) * random.uniform(0.5, 1.5)
        await asyncio.sleep(delay)

print(asyncio.run(get_with_retry("/flaky")))
```

```text {filename="Output"}
['users', 'prices', 'stock'] sequential is slower than 0.25s: True
['users', 'prices', 'stock'] concurrent is faster than 0.25s: True
{'users': 'users', 'prices': 'prices'}
[503] slow task was cancelled: True
{'users': 'users', 'extra': None, 'degraded': True} answered within 0.5s: True
(20, 4)
({'service': 'flaky'}, 2)
```

### Read the results

- Three calls of 0.1 s took more than 0.25 s one by one and less than 0.25 s together. The total became the time of the slowest call.
- In the failing group, the 503 error cancelled the one-second task, so the block ended quickly, and `except*` handled the grouped error by type.
- The dashboard returned in well under a second with `degraded: true`, because the slow optional call was cut at 0.2 s.
- With a limit of 4, the highest number of simultaneous calls was 4, not 20.
- The flaky service succeeded on attempt 2, after one short, jittered wait.

{{< part "ops" "Concurrency without self-inflicted outages" >}}

- **Share one client.** Create a single `httpx.AsyncClient` in the lifespan, so connections are pooled and reused. A new client per request defeats keep-alive and exhausts sockets. Set explicit timeouts (`httpx.Timeout(connect=1, read=3, write=3, pool=1)`) and pool limits.
- **Respect a time budget.** If the client waits 2 seconds, your internal calls together must finish earlier. Pass a deadline down, and give each call a share of it.
- **Retries need a budget.** If every client retries 3 times during an outage, the downstream service sees 4 times the load and cannot recover. Cap retries with a token budget per process, retry only on timeouts, connection errors and 502, 503 and 504, and never retry non-idempotent writes without an idempotency key.
- **Add a circuit breaker for hard failures.** After N consecutive failures, stop calling for a cool-down period and fail fast. Libraries such as `pybreaker` or `aiobreaker` provide this.
- **Cancellation is normal.** When a client disconnects, the server may cancel your task with `CancelledError`. Do cleanup in `finally`, never swallow `CancelledError`, and use `asyncio.shield` only for work that must finish.
- **Do not fire and forget.** `asyncio.create_task(...)` without keeping a reference can be garbage collected mid-run, and its errors vanish. Keep tasks in a set, or use a task group.
- **Measure in-flight requests.** Export the number of concurrent downstream calls and queue wait as metrics. A growing queue in front of a semaphore is the earliest sign of saturation.

| Symptom | Likely cause | First action |
|---|---|---|
| Endpoint time equals the sum of its calls | Calls awaited one by one | `TaskGroup` or `gather` |
| Outage gets worse when clients retry | Retries without backoff or budget | Backoff, jitter, attempt cap |
| `Task exception was never retrieved` | Fire-and-forget task failed | Await it, or use a task group |
| Pool timeouts under load | One client per request, or small pool | Share one client, size the pool |

{{< part "impact" "What you can do now" >}}

- Fan out calls with `TaskGroup`, handle grouped errors with `except*`, and cancel siblings on failure.
- Bound parallelism with a semaphore and protect latency with timeouts and partial results.
- Write a safe retry with backoff, jitter and a cap, for idempotent calls only.
- Explain how retries and missing timeouts turn a small fault into an outage.

{{< callout type="exercise" title="Exercise: A price aggregator" >}}
Write `async def best_price(sku, vendors, per_call_timeout=0.2)` where `vendors` is a dict of vendor name to an async function `quote(sku) -> float`. Call all vendors concurrently, each with its own timeout. Ignore vendors that time out or raise an exception, and return `{"best": (vendor, price), "skipped": [vendor names]}`. Return `{"best": None, "skipped": [...]}` when nobody answers. Test it with three fake vendors: one fast, one slower than the timeout, and one that raises.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import asyncio

async def best_price(sku, vendors, per_call_timeout=0.2):
    async def ask(name, quote):
        try:
            async with asyncio.timeout(per_call_timeout):
                return name, await quote(sku)
        except Exception:
            return name, None

    answers = await asyncio.gather(*(ask(name, quote) for name, quote in vendors.items()))
    prices = [(name, price) for name, price in answers if price is not None]
    skipped = sorted(name for name, price in answers if price is None)
    best = min(prices, key=lambda item: item[1]) if prices else None
    return {"best": best, "skipped": skipped}

async def fast(sku):
    await asyncio.sleep(0.01)
    return 12.5

async def late(sku):
    await asyncio.sleep(1)
    return 1.0

async def broken(sku):
    raise RuntimeError("vendor down")

async def cheap(sku):
    return 9.0

result = asyncio.run(best_price("pen", {"fast": fast, "late": late, "broken": broken}))
assert result == {"best": ("fast", 12.5), "skipped": ["broken", "late"]}
result = asyncio.run(best_price("pen", {"fast": fast, "cheap": cheap}))
assert result == {"best": ("cheap", 9.0), "skipped": []}
assert asyncio.run(best_price("pen", {"late": late, "broken": broken})) == {"best": None, "skipped": ["broken", "late"]}
```

</details>

{{< quiz id="fa12a" q="What does asyncio.TaskGroup do when one task raises?" options="It cancels the other tasks and raises an ExceptionGroup|It ignores the error and waits for the rest|It retries the failed task" answer="0" explain="A TaskGroup gives structured concurrency: when a task fails, siblings are cancelled and the errors are raised together." >}}

{{< quiz id="fa12b" q="Which requests are safe to retry automatically?" options="Idempotent ones, such as GET|Any POST that creates a payment|Only requests that returned 200" answer="0" explain="Retrying an idempotent operation has the same effect as running it once. Non-idempotent writes need an idempotency key." >}}

**Further reading**

- [Python: asyncio Task Groups and timeouts](https://docs.python.org/3/library/asyncio-task.html)
- [HTTPX: Async support, timeouts and pool limits](https://www.python-httpx.org/advanced/timeouts/)
- [AWS Builders' Library: Timeouts, retries and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)
- Michael T. Nygard, *Release It!*, 2nd edition (Pragmatic Bookshelf, 2018), on timeouts, circuit breakers and bulkheads.
- Matthew Fowler, *Python Concurrency with asyncio* (Manning, 2022).
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on the trouble with distributed systems.
