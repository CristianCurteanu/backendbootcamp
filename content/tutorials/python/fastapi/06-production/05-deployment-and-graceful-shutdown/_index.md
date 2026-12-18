---
title: "Deployment and Graceful Shutdown"
linkTitle: "Deployment and Graceful Shutdown"
description: "Run FastAPI in production: size workers, handle proxy headers, build images and probes, and shut down without dropping in-flight requests, with a checklist."
weight: 5
---

{{< part "concept" "A deploy is a controlled restart, under traffic" >}}

Code that passes tests can still fail in production for reasons that have nothing to do with business logic: too few workers, wrong client IPs behind a proxy, a container that is killed in the middle of a request, or a rollout that sends traffic to an instance that is not ready. Deployment is the discipline of making these cases boring.

**Processes and workers.** Uvicorn runs one event loop per process. One process uses one CPU core for Python code, so to use several cores you run several worker processes (`uvicorn --workers N`, or a process manager such as Gunicorn with Uvicorn workers), or you run many single-process containers and let the orchestrator scale them. In containers, the second option is common: one process per container, many replicas. Size by measurement: for an async service that mostly waits on I/O, start near the number of cores, and for a service with CPU-heavy work, fewer workers plus a separate worker pool for the heavy part.

**Behind a proxy.** In production a load balancer or reverse proxy (nginx, Envoy, a cloud load balancer) sits in front, terminates TLS and forwards requests. Your app then sees the proxy's address and the `http` scheme. The proxy sends the real values in `X-Forwarded-For` and `X-Forwarded-Proto` headers, and Uvicorn can apply them with `--proxy-headers` and `--forwarded-allow-ips`, but only from proxies you trust, because any client can send these headers.

**The lifecycle of an instance.** An instance starts, runs the lifespan startup (open pools), becomes **ready**, serves traffic, then receives a termination signal (`SIGTERM`). A **graceful shutdown** means: stop accepting new connections, finish the requests in flight, run the lifespan shutdown (close pools, flush buffers), then exit, all within a **grace period** (30 seconds by default in Kubernetes) after which the process is killed with `SIGKILL`.

**Rolling deploys.** The orchestrator starts new instances, waits for their readiness probe, adds them to the load balancer, then removes and terminates old ones. Because removing an instance from the load balancer takes a moment to propagate, a well-behaved service keeps serving for a short time after `SIGTERM`, rather than closing at once.

```mermaid
sequenceDiagram
  participant O as Orchestrator
  participant LB as Load balancer
  participant S as Service instance
  O->>S: SIGTERM
  O->>LB: remove from pool
  S->>S: readiness = false, stop accepting new connections
  S->>S: finish in-flight requests
  S->>S: lifespan shutdown (close pools)
  S-->>O: exit 0 before the grace period ends
```

{{< part "code" "Sizing, proxy headers, images and a real graceful shutdown" >}}

### Choose a worker count from the numbers

A small helper turns measurements into a starting point. This is a first estimate, and you confirm it with a load test. The idea: workers needed = peak requests per second times the average time one request holds a worker, divided by the target utilization.

```python {output=auto}
import math

def workers_needed(peak_rps: float, mean_seconds: float, cpu_share: float, utilization: float = 0.6) -> int:
    """cpu_share is the fraction of a request's time spent on the CPU (the rest is waiting on I/O)."""
    busy_cpu_seconds_per_second = peak_rps * mean_seconds * cpu_share
    return max(1, math.ceil(busy_cpu_seconds_per_second / utilization))

print(workers_needed(peak_rps=200, mean_seconds=0.05, cpu_share=0.3))     # async API, mostly I/O
print(workers_needed(peak_rps=200, mean_seconds=0.05, cpu_share=1.0))     # CPU-bound handlers
print(workers_needed(peak_rps=5, mean_seconds=0.02, cpu_share=0.5))       # small internal service
```

### Trust proxy headers only from known proxies

Starlette's `ProxyHeadersMiddleware` (used by Uvicorn) rewrites the client address from `X-Forwarded-For`, but only when the direct peer is in the trusted list. The example calls it directly with two peers.

```python {cont=true}
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

app = FastAPI()

@app.get("/whoami")
def whoami(request: Request):
    return {"client": request.client.host, "scheme": request.url.scheme}

async def call(peer: str, trusted: str):
    wrapped = ProxyHeadersMiddleware(app, trusted_hosts=trusted)
    sent = []
    scope = {"type": "http", "method": "GET", "path": "/whoami", "raw_path": b"/whoami", "query_string": b"",
             "headers": [(b"x-forwarded-for", b"203.0.113.9"), (b"x-forwarded-proto", b"https"), (b"host", b"example.test")],
             "client": (peer, 5000), "server": ("example.test", 80), "scheme": "http", "http_version": "1.1"}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    await wrapped(scope, receive, send)
    return next(m["body"] for m in sent if m["type"] == "http.response.body")

import asyncio
print(asyncio.run(call("10.0.0.5", trusted="10.0.0.5")))      # trusted proxy: values are applied
print(asyncio.run(call("198.51.100.7", trusted="10.0.0.5")))  # untrusted peer: header ignored
```

### The container image

This is the shape of a production image: a slim base, dependencies installed first for layer caching, a non-root user, and `exec` form so that signals reach Uvicorn. It is shown as text, not run here.

```text {filename="Dockerfile"}
FROM python:3.12-slim AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock

COPY app ./app
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000
# exec form: Uvicorn is PID 1 and receives SIGTERM directly
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "10.0.0.0/8", "--timeout-graceful-shutdown", "25"]
```

### A graceful shutdown you can watch

The example starts a real `uvicorn.Server` in this process on a free port, begins a slow request, asks the server to exit while the request is in flight, and checks that the request still finishes and the lifespan shutdown ran. `should_exit = True` is what the signal handler sets when `SIGTERM` arrives.

```python {cont=true}
import contextlib
import socket
import httpx
import uvicorn

events: list[str] = []

@contextlib.asynccontextmanager
async def lifespan(app):
    events.append("startup")
    yield
    events.append("shutdown")

graceful = FastAPI(lifespan=lifespan)

@graceful.get("/slow")
async def slow():
    events.append("slow started")
    await asyncio.sleep(0.5)
    events.append("slow finished")
    return {"done": True}

async def demo():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    config = uvicorn.Config(graceful, host="127.0.0.1", port=port, log_level="warning", timeout_graceful_shutdown=5)
    server = uvicorn.Server(config)
    serving = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
        request = asyncio.create_task(client.get("/slow"))
        while "slow started" not in events:
            await asyncio.sleep(0.01)
        server.should_exit = True          # what SIGTERM triggers
        response = await request
        await serving
    return response.json()

print(asyncio.run(demo()))
print(events)
```

### Make readiness follow the shutdown

Once shutdown begins, the instance should say "not ready" so the load balancer stops sending new requests, and keep serving the ones in flight. A small flag in the app state does it, and the lifespan flips it first.

```python {cont=true}
from fastapi import HTTPException
import contextlib

@contextlib.asynccontextmanager
async def draining_lifespan(app):
    app.state.accepting = True
    yield
    app.state.accepting = False
    await asyncio.sleep(0)            # in production: wait a few seconds for the load balancer to notice

ready_app = FastAPI(lifespan=draining_lifespan)

@ready_app.get("/readyz")
def readyz(request: Request):
    if not request.app.state.accepting:
        raise HTTPException(503, "draining")
    return {"status": "ready"}

with TestClient(ready_app) as client:
    print(client.get("/readyz").status_code)
print(ready_app.state.accepting)
```

```text {filename="Output"}
5
17
1
b'{"client":"203.0.113.9","scheme":"https"}'
b'{"client":"198.51.100.7","scheme":"http"}'
{'done': True}
['startup', 'slow started', 'slow finished', 'shutdown']
200
False
```

### Read the results

- The first helper gave a small worker count for the I/O-bound API and a much larger one for CPU-bound handlers, which shows why the CPU share matters more than raw request rate.
- The trusted proxy case reported the real client `203.0.113.9` and scheme `https`. The untrusted peer kept its own address and `http`, so a client cannot spoof its address.
- The server finished the slow request after the exit was requested: the events show `slow started`, then `slow finished`, then `shutdown`. No request was cut off.
- The readiness endpoint answered 200 while running, and the flag was false after shutdown began.

{{< part "ops" "Rollouts that do not drop requests" >}}

- **Match the timeouts.** The orchestrator's grace period (`terminationGracePeriodSeconds`) must be longer than Uvicorn's `--timeout-graceful-shutdown`, which must be longer than your slowest legitimate request. Otherwise `SIGKILL` cuts requests off.
- **Delay the shutdown slightly.** Load balancer updates are not instant. A `preStop` hook with a short sleep (for example 5 seconds), or a delay in the lifespan, keeps the instance serving until traffic has moved away.
- **Use all three probes.** A *startup* probe protects slow starts, *readiness* gates traffic, and *liveness* restarts a stuck process. Keep liveness simple and cheap, as the observability lesson showed.
- **Make PID 1 receive signals.** Use the exec form of `CMD`, not a shell string. A shell as PID 1 may not forward `SIGTERM`, and the process is killed after the grace period instead of exiting cleanly.
- **Run as non-root with a read-only filesystem** when possible, drop capabilities, and pin dependencies with a lock file so that two builds of one commit are the same.
- **Run migrations separately.** Run schema changes as a one-off job before the rollout, and make them compatible with the old and new code at the same time (expand, then contract). Do not run them in every instance at startup.
- **Roll out gradually.** Use rolling updates with a surge limit, or canary releases that send a small share of traffic to the new version, with automatic rollback on error-rate alerts. Keep the previous image available.
- **Set resource requests and limits.** Memory limits should leave room for peaks. An out-of-memory kill looks like a crash with no log line, so watch the container restart reason.
- **Pool sizes are per process.** With N workers and replicas, total database connections are `pool_size` times N times replicas. Check it against the database's `max_connections`, or use a pooler such as PgBouncer.
- **Protect secrets.** Inject them as environment variables or mounted files from a secret store, never bake them into the image, and rotate them.

**Production checklist**

| Area | Check |
|---|---|
| Config | Settings from the environment, validated at startup, no secrets in the image |
| Security | HTTPS at the proxy, CORS and headers set, auth on every route, rate limits |
| Observability | Structured logs with request ids, metrics, traces, alerts on SLOs |
| Health | Separate liveness and readiness, startup probe for slow starts |
| Shutdown | Exec-form `CMD`, graceful timeout shorter than the grace period |
| Data | Migrations as a separate step, pool sizes checked against the database |
| Releases | Rolling or canary rollout, a tested rollback, a versioned API contract |

| Symptom | Likely cause | First action |
|---|---|---|
| 502 errors during every deploy | Instance killed or removed from the pool too early | Add a `preStop` delay, check readiness behavior |
| Every request shows the proxy's IP | Proxy headers not enabled | `--proxy-headers` with a restricted `--forwarded-allow-ips` |
| Container restarts without logs | Out-of-memory kill | Check the termination reason, raise or fix the memory limit |
| `SIGTERM` is ignored for 30 seconds | Shell form `CMD`, PID 1 is a shell | Use the exec form |

{{< part "impact" "What you can do now" >}}

- Estimate the number of workers from load figures, and pick between multiple workers per container and many replicas.
- Configure proxy headers safely, and write a lean, non-root image whose process receives signals.
- Explain and test graceful shutdown, and align probe, grace-period and request timeouts.
- Use a production checklist as a gate before the first release.

{{< callout type="exercise" title="Exercise: Count in-flight requests during shutdown" >}}
Add middleware to an app that keeps a counter of requests in flight (increase before calling the next handler, decrease in a `finally`). Expose `GET /inflight` that returns the counter. Then write a lifespan that, on shutdown, waits until the counter is zero (or 2 seconds pass) and records `"drained"` or `"timeout"` in a list. Check both cases: a request that finishes during the wait gives `"drained"`, and one that never finishes within the limit gives `"timeout"`. Run the middleware and the lifespan with the app object directly (no server) by calling the ASGI app and the lifespan context.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import asyncio
import contextlib
import httpx
from fastapi import FastAPI

def build(limit: float, hold: float):
    outcome: list[str] = []
    state = {"inflight": 0}

    @contextlib.asynccontextmanager
    async def lifespan(app):
        yield
        deadline = asyncio.get_running_loop().time() + limit
        while state["inflight"] and asyncio.get_running_loop().time() < deadline:
            await asyncio.sleep(0.01)
        outcome.append("drained" if not state["inflight"] else "timeout")

    app = FastAPI(lifespan=lifespan)

    @app.middleware("http")
    async def count(request, call_next):
        state["inflight"] += 1
        try:
            return await call_next(request)
        finally:
            state["inflight"] -= 1

    @app.get("/slow")
    async def slow():
        await asyncio.sleep(hold)
        return {"ok": True}

    @app.get("/inflight")
    def inflight():
        return {"inflight": state["inflight"]}

    return app, outcome

async def scenario(limit, hold):
    app, outcome = build(limit, hold)
    transport = httpx.ASGITransport(app=app)
    lifespan_cm = app.router.lifespan_context(app)
    await lifespan_cm.__aenter__()
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        task = asyncio.create_task(client.get("/slow"))
        await asyncio.sleep(0.05)
        assert (await client.get("/inflight")).json()["inflight"] == 2   # the slow request and this one
        await lifespan_cm.__aexit__(None, None, None)      # shutdown starts while /slow is still running
        await task
    return outcome

assert asyncio.run(scenario(limit=1.0, hold=0.2)) == ["drained"]
assert asyncio.run(scenario(limit=0.1, hold=0.5)) == ["timeout"]
```

</details>

{{< quiz id="fa25a" q="Why use the exec form of CMD in a Dockerfile for Uvicorn?" options="So Uvicorn is PID 1 and receives SIGTERM directly|It makes the image smaller|It enables HTTPS" answer="0" explain="In shell form, a shell is PID 1 and may not pass signals on, so the graceful shutdown never starts and the container is killed after the grace period." >}}

{{< quiz id="fa25b" q="When should the app trust X-Forwarded-For?" options="Only when the direct peer is a proxy you control|Always|Never, it is deprecated" answer="0" explain="Any client can send the header. Trust it only from known proxies, with a restricted forwarded-allow-ips list." >}}

**Further reading**

- [Uvicorn: Deployment](https://uvicorn.dev/deployment/) and [Settings](https://uvicorn.dev/settings/)
- [FastAPI: Deployment concepts](https://fastapi.tiangolo.com/deployment/concepts/) and [FastAPI in containers](https://fastapi.tiangolo.com/deployment/docker/)
- [Kubernetes: Pod lifecycle and termination](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-termination)
- [The Twelve-Factor App](https://12factor.net/): disposability and config.
- Brendan Burns, Joe Beda and Kelsey Hightower, *Kubernetes: Up and Running*, 3rd edition (O'Reilly, 2022).
- Michael T. Nygard, *Release It!*, 2nd edition (Pragmatic Bookshelf, 2018).
