---
title: "Yield Dependencies and Lifespan"
linkTitle: "Yield Dependencies and Lifespan"
description: "Manage resources with yield dependencies per request and with the lifespan handler per process, including cleanup order, errors and shared application state."
weight: 2
---

{{< part "concept" "Two lifetimes: per request and per process" >}}

Backend code owns resources: database connections, HTTP clients, file handles, thread pools. Each resource has a **lifetime**, and getting the lifetime wrong is a common source of leaks and slow services. FastAPI gives you two tools, one for each lifetime.

**Per request: a dependency with `yield`.** Code before `yield` runs when the request starts and supplies the value. Code after `yield` runs after the response is sent, even when the endpoint raised an error. It is the natural place to open a session, then commit, roll back and close it.

**Per process: the `lifespan` handler.** An async context manager passed to `FastAPI(lifespan=...)`. Code before `yield` runs once at **startup**, and code after it once at **shutdown**. Use it for things that are expensive to create and safe to share: a connection pool, an `httpx.AsyncClient`, a loaded machine-learning model, a cache client.

Rule of thumb:

| Resource | Lifetime | Tool |
|---|---|---|
| Connection pool, shared HTTP client, model | Process | `lifespan` |
| Database session, transaction | Request | `yield` dependency |
| Settings object | Process | `lifespan` or cached function |

The lifespan can yield a dictionary, and Starlette exposes it on `request.state` for every request. This is clearer than module-level globals, and it is tested easily.

```mermaid
flowchart LR
  S["Process start"] --> L1["lifespan: before yield (create pool)"]
  L1 --> R["Requests: dependency before yield, endpoint, dependency after yield"]
  R --> L2["lifespan: after yield (close pool)"]
```

{{< part "code" "Resources with the right lifetime" >}}

### A yield dependency and its cleanup

The code after `yield` always runs, so a failed request does not leak the resource. The events list shows the order.

```python {output=auto}
from typing import Annotated
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient

events: list[str] = []

class Session:
    def __init__(self):
        self.open = True
        events.append("session opened")

    def close(self):
        self.open = False
        events.append("session closed")

def get_session():
    session = Session()
    try:
        yield session
    finally:
        session.close()

app = FastAPI()

@app.get("/ok")
def ok(session: Annotated[Session, Depends(get_session)]):
    events.append(f"handling, open={session.open}")
    return {"ok": True}

@app.get("/fail")
def fail(session: Annotated[Session, Depends(get_session)]):
    raise HTTPException(404, "nope")

client = TestClient(app)
client.get("/ok")
client.get("/fail")
print(events)
```

### Commit on success, roll back on error

A session dependency usually owns the transaction. The exception from the endpoint arrives inside the dependency at the `yield`, so you can decide what to do.

```python {cont=true}
class TxSession(Session):
    def __init__(self):
        super().__init__()
        self.log = []

def get_tx():
    session = TxSession()
    try:
        yield session
        events.append("commit")
    except Exception:
        events.append("rollback")
        raise
    finally:
        session.close()

@app.post("/transfer")
def transfer(fail_now: bool, session: Annotated[TxSession, Depends(get_tx)]):
    if fail_now:
        raise HTTPException(409, "conflict")
    return {"moved": True}

events.clear()
client.post("/transfer?fail_now=false")
client.post("/transfer?fail_now=true")
print(events)
```

### Order of cleanup with several yield dependencies

Dependencies exit in the **reverse** order of creation, like nested `with` blocks. A dependent that needs its parent can rely on the parent still being open.

```python {cont=true}
def outer():
    events.append("outer start")
    yield "outer"
    events.append("outer end")

def inner(parent: Annotated[str, Depends(outer)]):
    events.append(f"inner start (parent={parent})")
    yield "inner"
    events.append("inner end")

@app.get("/nested")
def nested(value: Annotated[str, Depends(inner)]):
    events.append("endpoint")
    return {"value": value}

events.clear()
client.get("/nested")
print(events)
```

### A lifespan for process-wide resources

The lifespan runs once at startup and shutdown. Whatever it yields becomes available as `request.state`. The test client runs it when used as a context manager.

```python {cont=true}
from contextlib import asynccontextmanager
from fastapi import Request

class Pool:
    def __init__(self):
        self.closed = False

    def query(self, sql: str) -> list[int]:
        return [1, 2, 3]

@asynccontextmanager
async def lifespan(app: FastAPI):
    events.append("startup: create pool")
    pool = Pool()
    yield {"pool": pool}              # exposed as request.state.pool
    pool.closed = True
    events.append("shutdown: pool closed")

lifespan_app = FastAPI(lifespan=lifespan)

def get_pool(request: Request) -> Pool:
    return request.state.pool

@lifespan_app.get("/numbers")
def numbers(pool: Annotated[Pool, Depends(get_pool)]):
    return {"rows": pool.query("select n from numbers")}

events.clear()
with TestClient(lifespan_app) as lifespan_client:
    print(lifespan_client.get("/numbers").json())
    print(events)
print(events)
```

```text {filename="Output"}
['session opened', 'handling, open=True', 'session closed', 'session opened', 'session closed']
['session opened', 'commit', 'session closed', 'session opened', 'rollback', 'session closed']
['outer start', 'inner start (parent=outer)', 'endpoint', 'inner end', 'outer end']
{'rows': [1, 2, 3]}
['startup: create pool']
['startup: create pool', 'shutdown: pool closed']
```

### Read the results

- `/fail` still closed the session: the cleanup in `finally` ran although the endpoint raised.
- The transfer committed once and rolled back once, based on whether the endpoint raised.
- In `/nested`, `inner end` came before `outer end`: cleanup runs in reverse order.
- The pool was created once at startup, shared by requests through `request.state`, and closed at shutdown.

{{< part "ops" "Lifetimes in production" >}}

- **Create expensive things once.** Creating a database engine or an `httpx.AsyncClient` per request wastes connections and time. Build it in `lifespan`, and close it there.
- **Remember: one lifespan per process.** With four Uvicorn workers you get four pools. Size each pool as `total_connections / workers`, or the database will refuse connections.
- **Clean up in `finally`.** Without it, an exception skips the cleanup. Use context managers where you can.
- **Do not hold a session across slow work.** A yield dependency keeps its value until the response is sent. If an endpoint calls a slow external service while holding a database connection, the pool runs dry under load. Do the slow call first, or release the connection before it.
- **Shutdown is a deadline.** Orchestrators send SIGTERM and wait a grace period. Keep shutdown code short, and let in-flight requests finish (see the deployment lesson).
- **Do not use the old `on_event` hooks in new code.** `@app.on_event("startup")` is deprecated in favor of `lifespan`, because a single context manager keeps setup and teardown together.
- **Watch for exceptions in cleanup.** An error after `yield` is raised after the response was started and cannot change the response. Log it, and keep cleanup code simple.

| Symptom | Likely cause | First action |
|---|---|---|
| `too many connections` from the database | One pool per worker times many workers, or a pool per request | Create one pool in `lifespan`, size it per worker |
| Connections never return to the pool | Cleanup not in `finally` | Use `try/finally` or a context manager |
| `AttributeError: state has no attribute` | Lifespan did not run, for example the test client without `with` | Use `with TestClient(app)` |
| Slow shutdown, requests killed | Long cleanup or no graceful stop | Shorten cleanup, raise the grace period |

{{< part "impact" "What you can do now" >}}

- Write yield dependencies that always clean up, and that commit or roll back based on the outcome.
- Predict the order of setup and cleanup in a dependency tree.
- Use `lifespan` for process-wide resources and pass them through `request.state`.
- Size pools and plan shutdown with workers and orchestrators in mind.

{{< callout type="exercise" title="Exercise: A shared client with a request counter" >}}
Write a lifespan that creates a `Metrics` object (`requests = 0`) at startup, yields `{"metrics": metrics}`, and records `closed = True` at shutdown. Write a dependency `get_metrics(request)` and an endpoint `GET /ping` that increments the counter and returns the new count. Use the test client in a `with` block, call `/ping` three times, and check that the last call returns 3. After the `with` block, check that the object has `closed` set to `True`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from contextlib import asynccontextmanager
from typing import Annotated
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

class Metrics:
    def __init__(self):
        self.requests = 0
        self.closed = False

holder = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    metrics = Metrics()
    holder["metrics"] = metrics
    yield {"metrics": metrics}
    metrics.closed = True

def get_metrics(request: Request) -> Metrics:
    return request.state.metrics

app = FastAPI(lifespan=lifespan)

@app.get("/ping")
def ping(metrics: Annotated[Metrics, Depends(get_metrics)]):
    metrics.requests += 1
    return {"count": metrics.requests}

with TestClient(app) as client:
    counts = [client.get("/ping").json()["count"] for _ in range(3)]
    assert counts == [1, 2, 3]
    assert holder["metrics"].closed is False
assert holder["metrics"].closed is True
```

</details>

{{< quiz id="fa6a" q="When does the code after yield in a yield dependency run?" options="After the response, even if the endpoint raised|Only when the endpoint succeeds|Before the endpoint" answer="0" explain="It runs after the request is handled. Use try/finally to make cleanup run for failures too." >}}

{{< quiz id="fa6b" q="Where should a shared HTTP client or connection pool be created?" options="In the lifespan handler|In every endpoint|In a yield dependency" answer="0" explain="Pools are expensive and meant to be shared. The lifespan runs once per process, creating it at startup and closing it at shutdown." >}}

**Further reading**

- [FastAPI: Dependencies with yield](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/)
- [FastAPI: Lifespan events](https://fastapi.tiangolo.com/advanced/events/)
- [Starlette: Lifespan](https://starlette.dev/lifespan/)
- [ASGI: Lifespan protocol](https://asgi.readthedocs.io/en/latest/specs/lifespan.html)
- Matthew Fowler, *Python Concurrency with asyncio* (Manning, 2022), on async context managers and resource management.
- Michael T. Nygard, *Release It!*, 2nd edition (Pragmatic Bookshelf, 2018), on connection pools and bulkheads.
