---
title: "Middleware and Request Context"
linkTitle: "Middleware and Request Context"
description: "Write pure ASGI middleware for request IDs, timing and error boundaries, carry context with contextvars, and avoid the pitfalls of BaseHTTPMiddleware."
weight: 1
---

{{< part "concept" "Code that wraps every request" >}}

**Middleware** is code that wraps your whole application. Each request passes through the middleware stack on the way in, reaches the router, and the response passes back out through the same stack in reverse. It is the right place for **cross-cutting concerns**: request ids, timing, logging, security headers, compression, error boundaries.

Because middleware wraps the app, **order matters**. The middleware added **last** is the **outermost**, so it sees the request first and the response last. A middleware that must catch every error (an **error boundary**) should be near the outside. One that needs the authenticated user must be inside whatever authenticates.

In FastAPI and Starlette there are two ways to write one:

- **`@app.middleware("http")` and `BaseHTTPMiddleware`**: a simple function `async def mw(request, call_next)`. Easy to write, but it wraps the request in extra machinery that has known costs: it runs the app in a separate task, which **breaks `contextvars` set by the endpoint**, interacts badly with streaming and background tasks, and adds overhead.
- **Pure ASGI middleware**: a class with `__init__(self, app)` and `async def __call__(self, scope, receive, send)`. A few more lines, but it has no hidden tasks, handles streaming correctly, and is the form that Starlette's own middleware uses. Prefer it for anything that matters.

The tool for carrying per-request data without passing it through every function is **`contextvars.ContextVar`**. A value set at the start of a request is visible to all code that runs for that request, even deep in libraries, and does not leak between concurrent requests. Request ids in logs depend on it.

```mermaid
flowchart LR
  C["Client"] --> M1["Error boundary"] --> M2["Request ID and timing"] --> M3["Other middleware"] --> R["Router and endpoint"]
  R --> M3 --> M2 --> M1 --> C
```

{{< part "code" "Pure ASGI middleware, context and errors" >}}

### A request id with a context variable

The middleware reuses an incoming `X-Request-ID` or makes one, stores it in a context variable, and adds it to the response. Any code can then read it with `request_id.get()`.

```python {output=auto}
import uuid
from contextvars import ContextVar
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware import Middleware

request_id: ContextVar[str] = ContextVar("request_id", default="-")

class RequestID:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = dict(scope["headers"]).get(b"x-request-id", b"").decode()
        rid = incoming if 8 <= len(incoming) <= 64 and incoming.isascii() else uuid.uuid4().hex
        token = request_id.set(rid)

        async def send_with_id(message):
            if message["type"] == "http.response.start":
                message["headers"] = list(message["headers"]) + [(b"x-request-id", rid.encode())]
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            request_id.reset(token)

app = FastAPI(middleware=[Middleware(RequestID)])

def deep_helper() -> str:
    return f"helper sees {request_id.get()}"       # no parameter passing needed

@app.get("/who")
async def who():
    return {"message": deep_helper()}

client = TestClient(app)
print(client.get("/who", headers={"X-Request-ID": "abc-12345"}).json())
generated = client.get("/who")
print(len(generated.headers["x-request-id"]), generated.json()["message"].endswith(generated.headers["x-request-id"]))
```

### Timing in a second middleware, and order

Stack two middleware and watch the order in which they run. The one passed first to `middleware=[...]` is the outermost.

```python {cont=true}
import time

events: list[str] = []

def tracer(name: str):
    class Trace:
        def __init__(self, app):
            self.app = app
        async def __call__(self, scope, receive, send):
            if scope["type"] != "http":
                await self.app(scope, receive, send)
                return
            events.append(f"{name} in")
            await self.app(scope, receive, send)
            events.append(f"{name} out")
    return Trace

class Timing:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()

        async def send_timed(message):
            if message["type"] == "http.response.start":
                millis = (time.perf_counter() - started) * 1000
                message["headers"] = list(message["headers"]) + [(b"server-timing", f"app;dur={millis:.1f}".encode())]
            await send(message)

        await self.app(scope, receive, send_timed)

ordered = FastAPI(middleware=[Middleware(tracer("outer")), Middleware(tracer("inner")), Middleware(Timing)])

@ordered.get("/ping")
async def ping():
    events.append("endpoint")
    return {"ok": True}

response = TestClient(ordered).get("/ping")
print(events)
print(response.headers["server-timing"].startswith("app;dur="))
```

### An error boundary

Put one middleware near the outside that turns any unhandled exception into a clean 500 with the request id, and logs the real error. Exceptions raised in the app and in inner middleware reach it. The request id middleware sits outside it, so the id is still set when the error is handled.

```python {cont=true}
import json
import logging

logger = logging.getLogger("api")
logs: list[str] = []

class ListHandler(logging.Handler):
    def emit(self, record):
        logs.append(f"{record.levelname} {record.getMessage()}")

logger.addHandler(ListHandler())
logger.setLevel(logging.INFO)

class ErrorBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def track(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, track)
        except Exception:
            logger.exception("unhandled error request_id=%s", request_id.get())
            if started:
                raise                                   # the response is already partly sent
            body = json.dumps({"title": "Internal Server Error", "status": 500, "request_id": request_id.get()}).encode()
            await send({"type": "http.response.start", "status": 500,
                        "headers": [(b"content-type", b"application/problem+json")]})
            await send({"type": "http.response.body", "body": body})

# the request id is outermost, so it is still set when the boundary handles the error
safe = FastAPI(middleware=[Middleware(RequestID), Middleware(ErrorBoundary)])

@safe.get("/crash")
async def crash():
    raise RuntimeError("database password is hunter2")

crashed = TestClient(safe).get("/crash", headers={"X-Request-ID": "trace-0001"})
print(crashed.status_code, crashed.json())
print(logs[0].split("\n")[0], "hunter2" in crashed.text)
```

### The BaseHTTPMiddleware trap with context variables

A value set inside the endpoint is not visible to code after `call_next` in `BaseHTTPMiddleware`, because the app ran in a different task. A pure ASGI middleware sees it.

```python {cont=true}
from starlette.middleware.base import BaseHTTPMiddleware

user_var: ContextVar[str] = ContextVar("user_var", default="unset")
seen: dict[str, str] = {}

class SimpleMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        seen["base_http"] = user_var.get()          # runs after the endpoint
        return response

class PureMiddleware:
    def __init__(self, app):
        self.app = app
    async def __call__(self, scope, receive, send):
        await self.app(scope, receive, send)
        seen["pure_asgi"] = user_var.get()

for label, cls in [("base_http", SimpleMiddleware), ("pure_asgi", PureMiddleware)]:
    test_app = FastAPI(middleware=[Middleware(cls)])

    @test_app.get("/login")
    async def login():
        user_var.set("ada")                         # set during the endpoint
        return {"ok": True}

    TestClient(test_app).get("/login")
print(seen)
```

```text {filename="Output"}
{'message': 'helper sees abc-12345'}
32 True
['outer in', 'inner in', 'endpoint', 'inner out', 'outer out']
True
500 {'title': 'Internal Server Error', 'status': 500, 'request_id': 'trace-0001'}
ERROR unhandled error request_id=trace-0001 False
{'base_http': 'unset', 'pure_asgi': 'ada'}
```

### Read the results

- The helper function read the request id with no parameters, and the id came from the header when valid, or was generated.
- The outer middleware wrapped the inner one: the events ran `outer in`, `inner in`, endpoint, `inner out`, `outer out`.
- The crash returned a generic problem with the request id, and the secret appeared only in the server log, not in the response.
- After the endpoint set a context variable, the pure ASGI middleware saw `ada`, while `BaseHTTPMiddleware` still saw `unset`.

{{< part "ops" "Middleware in production" >}}

- **Prefer pure ASGI for hot paths.** `BaseHTTPMiddleware` costs a task per request and has had streaming and cancellation bugs. For logging, ids, headers and metrics, write pure ASGI, or use Starlette's built-in middleware.
- **Do not read the body in middleware.** The request body is a stream that can be consumed once. Reading it to log it breaks the endpoint or doubles memory. Log metadata, not bodies.
- **Mind the order.** Put the request id outermost and the error boundary right inside it, then logging and metrics, then authentication, then anything that needs the user. Write a test that asserts the order, as above.
- **Keep it fast and non-blocking.** Middleware runs for every request, including health checks. A blocking call here is a loop block for the whole service.
- **Propagate trace context.** Read the incoming `traceparent` header (W3C Trace Context) and put its trace id in the context variable, so logs and calls to other services carry it. Return the id so clients can quote it in support requests.
- **Validate incoming ids.** Do not echo an arbitrary `X-Request-ID` into logs or headers. Limit its length and characters, as above, to prevent log injection.
- **Errors after the start.** If the response has begun, you cannot send a new status. Log and re-raise, as the boundary does.
- **Compression and CORS are middleware too.** `GZipMiddleware` and `CORSMiddleware` must be placed deliberately. Compress outside the security headers, and handle CORS before authentication so that preflights, which carry no credentials, are answered.

| Symptom | Likely cause | First action |
|---|---|---|
| Request id missing in logs from background tasks | Context copied before the id was set, or lost in a thread | Pass the id explicitly to the task |
| Context set in an endpoint not visible in middleware | `BaseHTTPMiddleware` runs the app in another task | Use pure ASGI middleware |
| Streaming responses buffered or cut | `BaseHTTPMiddleware` wrapping a stream | Pure ASGI middleware |
| Secret data in error responses | No error boundary | Add one just inside the request id middleware |

{{< part "impact" "What you can do now" >}}

- Write pure ASGI middleware for ids, timing and headers, and know why it beats `BaseHTTPMiddleware`.
- Carry request data with `ContextVar` and predict where it is and is not visible.
- Order middleware deliberately and build an error boundary that logs details but returns none.
- Prepare logs and responses for correlation across services.

{{< callout type="exercise" title="Exercise: A request counter middleware" >}}
Write a pure ASGI middleware `CountRequests` that keeps counts per status code in a dictionary `counts` (for example `{200: 2, 404: 1}`), by watching `http.response.start` messages. Install it on an app with `GET /ok` and read the counts after calling `/ok` twice and an unknown path once. Non-HTTP scopes (such as lifespan) must pass through untouched.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from collections import Counter
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware import Middleware

counts: Counter = Counter()

class CountRequests:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def counting_send(message):
            if message["type"] == "http.response.start":
                counts[message["status"]] += 1
            await send(message)

        await self.app(scope, receive, counting_send)

app = FastAPI(middleware=[Middleware(CountRequests)])

@app.get("/ok")
async def ok():
    return {"ok": True}

with TestClient(app) as client:       # also exercises the lifespan scope
    client.get("/ok")
    client.get("/ok")
    client.get("/missing")
assert dict(counts) == {200: 2, 404: 1}, counts
```

</details>

{{< quiz id="fa21a" q="With middleware=[A, B], which one sees the request first?" options="A, the first in the list is outermost|B, the last is outermost|They run in parallel" answer="0" explain="The first middleware in the list wraps all the others, so it sees the request first and the response last." >}}

{{< quiz id="fa21b" q="Why can code after call_next in BaseHTTPMiddleware not see a ContextVar set by the endpoint?" options="The app runs in a different task with its own context copy|ContextVars cannot be changed in endpoints|call_next clears all variables" answer="0" explain="BaseHTTPMiddleware runs the downstream app in a separate task, so values set there do not flow back. Pure ASGI middleware runs in the same task." >}}

**Further reading**

- [ASGI specification: HTTP connection scope and events](https://asgi.readthedocs.io/en/latest/specs/www.html)
- [Starlette: Middleware, pure ASGI middleware](https://starlette.dev/middleware/)
- [Python: contextvars](https://docs.python.org/3/library/contextvars.html)
- [W3C Trace Context](https://www.w3.org/TR/trace-context/)
- Matthew Fowler, *Python Concurrency with asyncio* (Manning, 2022).
- Charity Majors, Liz Fong-Jones and George Miranda, *Observability Engineering* (O'Reilly, 2022).
