---
title: "Observability"
linkTitle: "Observability"
description: "See inside a running service: structured JSON logs with request context, RED metrics in Prometheus format, liveness and readiness probes, and trace propagation."
weight: 3
---

{{< part "concept" "You cannot fix what you cannot see" >}}

In production you cannot attach a debugger. You learn what the service is doing from the signals it emits. **Observability** is the ability to answer new questions about a running system from those signals, without shipping new code. There are three main kinds, often called the three pillars:

- **Logs**: a record of events with context. Useful for "what happened to this request?". Make them **structured** (JSON, one object per line), so a log system can filter on fields such as `request_id`, `user_id` and `status`.
- **Metrics**: numbers aggregated over time, cheap to store and fast to query. Useful for "is something wrong, and since when?". For request-driven services, the **RED method** is a good start: **R**ate (requests per second), **E**rrors (failed per second) and **D**uration (latency, as a histogram so you can read p50, p95, p99).
- **Traces**: the path of one request across services, with the time spent in each step. Useful for "where is the time going?". Traces rely on a **trace id** passed between services, standardized as the W3C `traceparent` header.

Two more signals belong to operations. **Health checks** let an orchestrator decide what to do with an instance: **liveness** ("is the process stuck? restart it") and **readiness** ("can it serve traffic now? if not, remove it from the load balancer"). Keep them separate: a failing database should make an instance *unready*, not trigger a restart loop.

A good rule is to design the **signals for the questions you will ask at 3 a.m.**: which endpoint is failing, for whom, since which deploy, and which dependency is slow.

```mermaid
flowchart LR
  A["Service"] --> L["Logs (JSON)"] --> LS["Log store"]
  A --> M["Metrics (/metrics)"] --> P["Prometheus"] --> G["Dashboards and alerts"]
  A --> T["Traces (traceparent)"] --> TS["Trace backend"]
```

{{< part "code" "Logs, metrics, health and trace context" >}}

### Structured logs with request context

A formatter writes one JSON object per line. A `contextvars` value (the request id) is added to every record, so each log line of a request can be joined later.

```python {output=auto}
import io
import json
import logging
import time
from contextvars import ContextVar

request_id: ContextVar[str] = ContextVar("request_id", default="-")

class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {"level": record.levelname, "logger": record.name, "message": record.getMessage(),
                   "request_id": request_id.get()}
        payload.update(getattr(record, "fields", {}))
        if record.exc_info:
            payload["error"] = repr(record.exc_info[1])
        return json.dumps(payload, sort_keys=True)

stream = io.StringIO()
handler = logging.StreamHandler(stream)
handler.setFormatter(JsonFormatter())
log = logging.getLogger("shop")
log.handlers[:] = [handler]
log.setLevel(logging.INFO)
log.propagate = False

request_id.set("req-42")
log.info("order created", extra={"fields": {"order_id": 7, "amount": 1999}})
try:
    1 / 0
except ZeroDivisionError:
    log.error("payment failed", exc_info=True, extra={"fields": {"order_id": 7}})
for line in stream.getvalue().splitlines():
    print(line)
```

### An access log and RED metrics in one middleware

One pure ASGI middleware measures every request: it counts by method, route template and status, records latency in histogram buckets, and writes one access-log line. Use the route **template** (`/items/{id}`), not the raw path, so the number of label values stays small.

```python {cont=true}
from collections import defaultdict
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient
from starlette.middleware import Middleware

BUCKETS = (0.005, 0.01, 0.05, 0.1, 0.5, 1.0)
requests_total: dict[tuple, int] = defaultdict(int)
duration_buckets: dict[tuple, int] = defaultdict(int)
duration_sum: dict[tuple, float] = defaultdict(float)
duration_count: dict[tuple, int] = defaultdict(int)

class Metrics:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        status = 500

        async def capture(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture)
        finally:
            elapsed = time.perf_counter() - started
            route = scope.get("route")
            template = getattr(route, "path", "unmatched")        # set by the router after matching
            key = (scope["method"], template)
            requests_total[(*key, str(status))] += 1
            duration_sum[key] += elapsed
            duration_count[key] += 1
            for bound in BUCKETS:
                if elapsed <= bound:
                    duration_buckets[(*key, str(bound))] += 1
            log.info("request", extra={"fields": {"method": scope["method"], "route": template,
                                                    "status": status, "duration_ms": round(elapsed * 1000, 1)}})

app = FastAPI(middleware=[Middleware(Metrics)])

@app.get("/items/{item_id}")
async def item(item_id: int):
    if item_id == 0:
        raise HTTPException(404, "no such item")
    return {"id": item_id}

client = TestClient(app)
stream.truncate(0); stream.seek(0)
for path in ["/items/1", "/items/2", "/items/0", "/nowhere"]:
    client.get(path)
print(sorted((k, v) for k, v in requests_total.items()))
```

### Expose metrics in the Prometheus text format

Prometheus scrapes a plain text endpoint. Counters end in `_total`, and a histogram has cumulative `_bucket` lines plus `_sum` and `_count`.

```python {cont=true}
from fastapi.responses import PlainTextResponse

@app.get("/metrics", response_class=PlainTextResponse, include_in_schema=False)
def metrics():
    lines = ["# TYPE http_requests_total counter"]
    for (method, route, status), count in sorted(requests_total.items()):
        lines.append(f'http_requests_total{{method="{method}",route="{route}",status="{status}"}} {count}')
    lines.append("# TYPE http_request_duration_seconds histogram")
    for (method, route), total in sorted(duration_count.items()):
        for bound in BUCKETS:
            count = duration_buckets.get((method, route, str(bound)), 0)
            lines.append(f'http_request_duration_seconds_bucket{{method="{method}",route="{route}",le="{bound}"}} {count}')
        lines.append(f'http_request_duration_seconds_bucket{{method="{method}",route="{route}",le="+Inf"}} {total}')
        lines.append(f'http_request_duration_seconds_count{{method="{method}",route="{route}"}} {total}')
    return "\n".join(lines) + "\n"

text = client.get("/metrics").text
print([line for line in text.splitlines() if line.startswith("http_requests_total")])
print(any(line.endswith('le="+Inf"} 3') for line in text.splitlines()))
```

### Liveness and readiness

Liveness only says the process answers. Readiness checks the dependencies that are needed to serve traffic, with a short timeout, and returns 503 when they are not available.

```python {cont=true}
import asyncio

dependencies = {"database": True}

async def check_database() -> bool:
    await asyncio.sleep(0)               # stands in for "SELECT 1" with a timeout
    return dependencies["database"]

@app.get("/livez", include_in_schema=False)
def livez():
    return {"status": "alive"}

@app.get("/readyz", include_in_schema=False)
async def readyz():
    try:
        ok = await asyncio.wait_for(check_database(), timeout=1.0)
    except asyncio.TimeoutError:
        ok = False
    if not ok:
        raise HTTPException(503, "database unavailable")
    return {"status": "ready"}

print(client.get("/livez").status_code, client.get("/readyz").status_code)
dependencies["database"] = False
print(client.get("/livez").status_code, client.get("/readyz").status_code)
```

### Carry the trace context

Parse the W3C `traceparent` header (`version-traceid-spanid-flags`), keep the trace id in the context, and send a new span id on outgoing calls. Log lines then carry the trace id as well.

```python {cont=true}
import re
import secrets

TRACEPARENT = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$")

def incoming_trace(header: str | None) -> tuple[str, str]:
    match = TRACEPARENT.match(header or "")
    if match and match.group(1) != "0" * 32:
        return match.group(1), match.group(2)
    return secrets.token_hex(16), ""                 # start a new trace

def outgoing_header(trace_id: str) -> str:
    return f"00-{trace_id}-{secrets.token_hex(8)}-01"

trace_id, parent = incoming_trace("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01")
print(trace_id, parent)
print(incoming_trace("garbage")[1] == "", len(incoming_trace(None)[0]))
print(TRACEPARENT.match(outgoing_header(trace_id)) is not None)
```

```text {filename="Output"}
{"amount": 1999, "level": "INFO", "logger": "shop", "message": "order created", "order_id": 7, "request_id": "req-42"}
{"error": "ZeroDivisionError('division by zero')", "level": "ERROR", "logger": "shop", "message": "payment failed", "order_id": 7, "request_id": "req-42"}
[(('GET', '/items/{item_id}', '200'), 2), (('GET', '/items/{item_id}', '404'), 1), (('GET', 'unmatched', '404'), 1)]
['http_requests_total{method="GET",route="/items/{item_id}",status="200"} 2', 'http_requests_total{method="GET",route="/items/{item_id}",status="404"} 1', 'http_requests_total{method="GET",route="unmatched",status="404"} 1']
True
200 200
200 503
4bf92f3577b34da6a3ce929d0e0e4736 00f067aa0ba902b7
True 32
True
```

### Read the results

- Each log line is a JSON object with the request id, and the error line carries the exception.
- The counters grouped requests by route template: two requests to `/items/1` and `/items/2` became one series `/items/{item_id}`, and the unknown path became `unmatched`, so labels stay few.
- The metrics text follows the Prometheus format, with cumulative histogram buckets that end at `+Inf` and equal the request count.
- Readiness turned to 503 when the database check failed, while liveness stayed 200, so the orchestrator stops sending traffic but does not restart the process.
- A valid `traceparent` was parsed, and a bad or missing one started a new trace.

{{< part "ops" "Operating on signals" >}}

- **Mind label cardinality.** Every distinct combination of label values is a separate time series. Never use user ids, raw URLs or request ids as metric labels. Use route templates and status classes. High cardinality is the common way to break a metrics system.
- **Alert on symptoms, not causes.** Page on user-facing signals: error rate above a threshold and p99 latency above your SLO. Use causes (CPU, queue depth) for dashboards and tickets. Define **SLOs** (for example 99.9% of requests under 500 ms) and alert on the **burn rate** of the error budget.
- **Use histograms for latency.** Averages hide the slow tail. Choose bucket bounds around your SLO. Compute quantiles in the metrics system, across instances, from the buckets.
- **Log at the right level, and not the secrets.** `INFO` for business events, `WARNING` for recoverable surprises, `ERROR` for failed operations. Never log tokens, passwords, full card numbers or whole request bodies. Add a redaction filter for known keys.
- **Sample carefully.** At high volume, logging every request line is costly. Keep errors at 100%, and sample successful requests. Keep the trace sampling decision consistent across services.
- **Use OpenTelemetry for traces.** The `opentelemetry-instrumentation-fastapi`, `-httpx` and `-sqlalchemy` packages create spans for requests, outgoing calls and queries, and propagate `traceparent` for you. Export with OTLP to a collector. The manual parsing above shows what they do.
- **Prometheus multi-process mode.** With several Uvicorn workers, each process has its own counters. The `prometheus_client` multiprocess mode or a per-pod scrape with aggregation in the query solves this. Do not scrape one random worker.
- **Do not expose `/metrics` publicly.** Serve it on an internal port or behind network policy, as it reveals your routes and traffic.
- **Add deploy markers.** Put the version and commit in a metric (`build_info`) and in logs, so you can tell whether a problem began with a release.

| Symptom | Likely cause | First action |
|---|---|---|
| Metrics system slow or out of memory | Label cardinality explosion | Remove ids and raw paths from labels |
| Cannot find the logs of one request | No request id in logs | Add the context variable and formatter |
| Instances restart in a loop during a database outage | Liveness checks the database | Move dependency checks to readiness |
| Alerts fire for single slow requests | Alerting on averages or on single events | Alert on SLO burn rate over a window |

{{< part "impact" "What you can do now" >}}

- Emit structured, correlated logs and aggregate RED metrics with bounded labels.
- Expose the Prometheus format and read histograms and cumulative buckets.
- Separate liveness from readiness, and propagate W3C trace context.
- Choose signals and alerts that point to user impact.

{{< callout type="exercise" title="Exercise: A health endpoint with dependency detail" >}}
Write `GET /health` that checks two dependencies: `database` and `cache`, each a function returning `True` or raising. Return 200 with `{"status": "ok", "checks": {"database": "ok", "cache": "ok"}}` when both pass. If a check fails or takes longer than 0.2 seconds, return 503 with the failing check marked `"fail"` or `"timeout"` while the other is still reported. Check the four situations: both ok, database fails, cache times out, both fail.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import asyncio
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

state = {"database": "ok", "cache": "ok"}

async def check_database():
    if state["database"] == "fail":
        raise ConnectionError("down")
    return True

async def check_cache():
    if state["cache"] == "slow":
        await asyncio.sleep(1)
    return True

CHECKS = {"database": check_database, "cache": check_cache}
app = FastAPI()

async def run(name, check):
    try:
        await asyncio.wait_for(check(), timeout=0.2)
        return name, "ok"
    except asyncio.TimeoutError:
        return name, "timeout"
    except Exception:
        return name, "fail"

@app.get("/health")
async def health():
    results = dict(await asyncio.gather(*(run(n, c) for n, c in CHECKS.items())))
    healthy = all(v == "ok" for v in results.values())
    return JSONResponse({"status": "ok" if healthy else "degraded", "checks": results}, status_code=200 if healthy else 503)

client = TestClient(app)
assert client.get("/health").json() == {"status": "ok", "checks": {"database": "ok", "cache": "ok"}}
state["database"] = "fail"
r = client.get("/health")
assert r.status_code == 503 and r.json()["checks"] == {"database": "fail", "cache": "ok"}
state.update(database="ok", cache="slow")
r = client.get("/health")
assert r.status_code == 503 and r.json()["checks"] == {"database": "ok", "cache": "timeout"}
state["database"] = "fail"
assert client.get("/health").json()["checks"] == {"database": "fail", "cache": "timeout"}
```

</details>

{{< quiz id="fa23a" q="Which label is safe to use on a Prometheus metric?" options="The route template, such as /items/{item_id}|The user id|The full request URL with ids" answer="0" explain="Labels must have few distinct values. Ids and raw URLs create a new time series per value and overload the metrics system." >}}

{{< quiz id="fa23b" q="Why separate liveness from readiness?" options="A dependency outage should stop traffic, not restart healthy processes|They are the same check with two names|Readiness restarts the container" answer="0" explain="Liveness decides restarts. Readiness decides whether to receive traffic. A broken database should only make the instance unready." >}}

**Further reading**

- [W3C Trace Context](https://www.w3.org/TR/trace-context/)
- [Prometheus: Exposition formats](https://prometheus.io/docs/instrumenting/exposition_formats/) and [Histograms and summaries](https://prometheus.io/docs/practices/histograms/)
- [OpenTelemetry Python: FastAPI instrumentation](https://opentelemetry-python-contrib.readthedocs.io/en/latest/instrumentation/fastapi/fastapi.html)
- [Kubernetes: Liveness, readiness and startup probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/)
- Betsy Beyer et al., eds., *Site Reliability Engineering* (O'Reilly, 2016), the chapter on monitoring distributed systems. Free at [sre.google](https://sre.google/sre-book/monitoring-distributed-systems/).
- Charity Majors, Liz Fong-Jones and George Miranda, *Observability Engineering* (O'Reilly, 2022).
