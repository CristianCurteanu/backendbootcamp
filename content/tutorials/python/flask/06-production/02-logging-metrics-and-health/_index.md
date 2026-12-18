---
title: "Logging, Metrics and Health Checks"
linkTitle: "Logging, Metrics and Health"
description: "Make a Flask service observable: JSON logs with request ids, latency histograms, error counts, trace context, probes and profiling."
weight: 2
---

{{< part "concept" "If you cannot see it, you cannot operate it" >}}

A Flask service in production answers questions that you cannot answer by reading code: Is it healthy? Which route is slow? Which requests failed, for whom, since which release? Observability gives you the answers from the outside through three signals:

- **Logs** record discrete events. Useful logs are **structured** (one JSON object per line with stable fields such as `level`, `message`, `request_id`, `route`, `status`, `duration_ms`), so a log system can filter and aggregate them. A **request id** carried in a `contextvars` variable and added by a logging **filter** appears on *every* line written while handling a request, including those from libraries, so one request can be followed from start to end.
- **Metrics** are numbers aggregated over time. The **RED** method gives the minimum for a request-driven service: **R**ate (requests per second), **E**rrors (failed requests per second) and **D**uration (latency distribution). Durations belong in a **histogram** with fixed buckets, because averages hide the slow tail, and percentiles (p95, p99) can be computed from buckets. Label by the **route pattern** (`/orders/<int:id>`) and never by the raw URL, because every distinct label value becomes a separate time series.
- **Traces** follow one request across services. The W3C **`traceparent`** header (`00-<trace-id>-<parent-span-id>-<flags>`) carries the trace id, and each service creates a child span and forwards the header on outgoing calls. OpenTelemetry automates this for Flask (`opentelemetry-instrumentation-flask`) and SQLAlchemy, and the lesson shows the underlying mechanism.

Flask gives you four hooks to attach all of this in one place: `before_request` (start the clock, set the request id), `after_request` (status and headers, log the access line), `teardown_request` (runs even for exceptions, so you see failures) and `errorhandler` (turn unexpected exceptions into a logged `500`). Put the code in one small module so every route is covered, with no per-view logging calls to forget.

Two more pieces make a service operable. **Probes** let the platform decide what to do: *liveness* ("restart me if I am stuck"), *readiness* ("send me traffic only when the database is reachable") and sometimes *startup*. Keep liveness cheap and independent of dependencies, or a database outage restarts every instance. And **profiling** answers "why is it slow" when the cause is Python code and not the database: Werkzeug's `ProfilerMiddleware` or `py-spy` on a live process.

```mermaid
flowchart LR
  R["request"] --> B["before_request: request id, trace context, timer"]
  B --> V["view"]
  V --> A["after_request: status, duration"]
  A --> L["JSON access log + metrics"]
  V -.->|"exception"| T["teardown_request: error log + counter"]
  H["/livez /readyz /metrics"] --> P["platform: restart, route, scrape"]
```

{{< part "code" "Instrumenting one app, once" >}}

### JSON logs with a request id on every line

The `RequestContext` filter copies the current request id (from a `ContextVar`) onto each record, so even a library's log line carries it. The formatter writes one JSON object per line to a stream (standing in for stdout).

```python {output=auto}
import contextvars
import io
import json
import logging
import logging.config
import re
import secrets
import time
from collections import defaultdict

from flask import Flask, g, jsonify, request
from werkzeug.exceptions import HTTPException

request_id_var = contextvars.ContextVar("request_id", default="-")
log_stream = io.StringIO()

class RequestContext(logging.Filter):
    def filter(self, record):
        record.request_id = request_id_var.get()
        return True

class JsonFormatter(logging.Formatter):
    def format(self, record):
        data = {"level": record.levelname, "logger": record.name, "message": record.getMessage(), "request_id": record.request_id}
        data.update(getattr(record, "fields", {}))
        if record.exc_info:
            data["exception"] = record.exc_info[0].__name__
        return json.dumps(data, sort_keys=True)

logging.config.dictConfig({
    "version": 1, "disable_existing_loggers": False,
    "filters": {"ctx": {"()": RequestContext}},
    "formatters": {"json": {"()": JsonFormatter}},
    "handlers": {"stream": {"class": "logging.StreamHandler", "stream": log_stream, "formatter": "json", "filters": ["ctx"]}},
    "loggers": {"app": {"handlers": ["stream"], "level": "INFO", "propagate": False}, "sqlalchemy.engine": {"handlers": [], "level": "WARNING"}},
})
log = logging.getLogger("app")
request_id_var.set("boot")
log.info("service starting", extra={"fields": {"version": "1.4.2"}})
print(log_stream.getvalue().strip())
request_id_var.set("-")
```

### Metrics: counters and a latency histogram

A tiny registry holds counters and histograms, and renders the Prometheus text format. Labels use the route pattern. In production use `prometheus_client`, which does the same with multi-process support.

```python {cont=true}
BUCKETS = (0.005, 0.01, 0.05, 0.1, 0.5, 1.0)

class Metrics:
    def __init__(self):
        self.requests = defaultdict(int)
        self.errors = defaultdict(int)
        self.hist = defaultdict(lambda: [0] * (len(BUCKETS) + 1))
        self.sums = defaultdict(float)

    def observe(self, method, route, status, seconds):
        self.requests[(method, route, str(status))] += 1
        if status >= 500:
            self.errors[(method, route)] += 1
        buckets = self.hist[(method, route)]
        for i, bound in enumerate(BUCKETS):
            if seconds <= bound:
                buckets[i] += 1
        buckets[-1] += 1
        self.sums[(method, route)] += seconds

    def render(self):
        lines = ["# TYPE http_requests_total counter"]
        lines += [f'http_requests_total{{method="{m}",route="{r}",status="{s}"}} {n}' for (m, r, s), n in sorted(self.requests.items())]
        lines.append("# TYPE http_request_duration_seconds histogram")
        for (m, r), buckets in sorted(self.hist.items()):
            for bound, count in zip(BUCKETS, buckets):
                lines.append(f'http_request_duration_seconds_bucket{{method="{m}",route="{r}",le="{bound}"}} {count}')
            lines.append(f'http_request_duration_seconds_bucket{{method="{m}",route="{r}",le="+Inf"}} {buckets[-1]}')
        return "\n".join(lines) + "\n"

metrics = Metrics()
```

### The hooks: request id, trace context, timing, errors

One module attaches everything. The trace context is parsed from `traceparent` if present (or started), a child span id is created, and the same trace id is placed on the response. The catch-all error handler logs an unexpected exception once, with the route, and passes HTTP errors such as `404` through unchanged. `teardown_request` only restores the request id variable.

```python {cont=true}
TRACEPARENT = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$")

def new_span():
    return secrets.token_hex(8)

app = Flask(__name__)
SLOW_MS = 50

@app.before_request
def start():
    g.started = time.perf_counter()
    match = TRACEPARENT.match(request.headers.get("traceparent", ""))
    g.trace_id = match.group(1) if match else secrets.token_hex(16)
    g.parent_span, g.span = (match.group(2) if match else None), new_span()
    g.request_id = request.headers.get("X-Request-ID") or secrets.token_hex(4)
    g.token = request_id_var.set(g.request_id)

@app.after_request
def finish(response):
    elapsed = time.perf_counter() - g.started
    route = request.url_rule.rule if request.url_rule else "unmatched"
    metrics.observe(request.method, route, response.status_code, elapsed)
    response.headers["X-Request-ID"] = g.request_id
    response.headers["traceparent"] = f"00-{g.trace_id}-{g.span}-01"
    fields = {"method": request.method, "route": route, "status": response.status_code, "duration_ms": round(elapsed * 1000, 2), "trace_id": g.trace_id}
    log.log(logging.WARNING if elapsed * 1000 > SLOW_MS else logging.INFO, "request", extra={"fields": fields})
    return response

@app.teardown_request
def cleanup(error):
    if "token" in g:
        request_id_var.reset(g.token)

@app.errorhandler(Exception)
def unexpected(error):
    if isinstance(error, HTTPException):
        return error                                   # 404, 405 and friends keep their own status
    log.error("unhandled exception", exc_info=(type(error), error, None), extra={"fields": {"route": request.url_rule.rule if request.url_rule else None}})
    return jsonify(error="internal error", request_id=g.request_id), 500
```

### Routes, probes and an outgoing call

The routes include a fast one, a slow one, a failing one and an order route that forwards the trace context to a downstream service (simulated). The readiness probe checks a dependency, and liveness does not.

```python {cont=true}
DEPENDENCIES = {"database": True}
outgoing = []

def call_downstream(path):
    headers = {"traceparent": f"00-{g.trace_id}-{new_span()}-01", "X-Request-ID": g.request_id}
    outgoing.append((path, headers))
    return {"ok": True}

@app.get("/orders/<int:order_id>")
def order(order_id):
    log.info("loading order", extra={"fields": {"order_id": order_id}})
    call_downstream("/inventory")
    return {"id": order_id}

@app.get("/slow")
def slow():
    time.sleep(0.07)
    return {"slow": True}

@app.get("/boom")
def boom():
    raise ValueError("unexpected")

@app.get("/livez")
def livez():
    return {"status": "alive"}

@app.get("/readyz")
def readyz():
    failed = [name for name, ok in DEPENDENCIES.items() if not ok]
    return ({"status": "unavailable", "failed": failed}, 503) if failed else {"status": "ready"}

@app.get("/metrics")
def metrics_endpoint():
    return metrics.render(), 200, {"Content-Type": "text/plain; version=0.0.4"}
```

### Exercise it and read the signals

A trace header arrives from an upstream service, a request fails, another is slow, and the dependency goes down. The log lines show the fields that matter, and the metrics aggregate by route pattern.

```python {cont=true}
log_stream.seek(0); log_stream.truncate()
c = app.test_client()
upstream = "00-" + "ab" * 16 + "-" + "cd" * 8 + "-01"
r = c.get("/orders/7", headers={"traceparent": upstream, "X-Request-ID": "req-7"})
print(r.status_code, r.headers["X-Request-ID"], r.headers["traceparent"].split("-")[1] == "ab" * 16, "| forwarded:", outgoing[0][1]["traceparent"].split("-")[1] == "ab" * 16, outgoing[0][1]["X-Request-ID"])
c.get("/orders/8"); c.get("/slow"); c.get("/nothing")
bad = c.get("/boom", headers={"X-Request-ID": "req-boom"})
print(bad.status_code, bad.get_json())
for line in log_stream.getvalue().splitlines():
    entry = json.loads(line)
    print({k: ("<float>" if k == "duration_ms" else ("<32 hex>" if k == "trace_id" else ("<8 hex>" if k == "request_id" and not v.startswith("req-") else v))) for k, v in entry.items() if k in ("level", "message", "request_id", "route", "status", "duration_ms", "trace_id", "order_id", "exception")})
```

### Probes and metrics output

Liveness stays healthy when a dependency fails, readiness turns `503`, and the metrics text shows the counters and the histogram buckets of the slow route.

```python {cont=true}
DEPENDENCIES["database"] = False
print(c.get("/livez").status_code, c.get("/readyz").status_code, c.get("/readyz").get_json())
DEPENDENCIES["database"] = True
text = metrics.render()
print([l for l in text.splitlines() if l.startswith("http_requests_total")][:6])
print([l.split("}")[0].split(",")[-1] + " " + l.split()[-1] for l in text.splitlines() if 'route="/slow"' in l and "bucket" in l])
```

### Profile a slow handler

When the time is spent in Python, a profiler shows where. Werkzeug's `ProfilerMiddleware` profiles each request and writes a report. Here it wraps a separate copy of the app so that the normal one stays clean.

```python {cont=true}
from werkzeug.middleware.profiler import ProfilerMiddleware

def fib(n):
    return n if n < 2 else fib(n - 1) + fib(n - 2)

profiled = Flask("profiled")

@profiled.get("/calc")
def calc():
    return {"value": fib(20)}

report = io.StringIO()
profiled.wsgi_app = ProfilerMiddleware(profiled.wsgi_app, stream=report, restrictions=(6,), sort_by=("cumulative",))
profiled.test_client().get("/calc")
text = report.getvalue()
print("profile captured:", "PATH: '/calc'" in text, "| fib is the hot spot:", "fib" in text, "| recursive calls counted:", bool(re.search(r"\d+/\d+\s+[\d.]+\s+[\d.]+\s+[\d.]+\s+[\d.]+ .*fib", text)))
```

```text {filename="Output"}
{"level": "INFO", "logger": "app", "message": "service starting", "request_id": "boot", "version": "1.4.2"}
200 req-7 True | forwarded: True req-7
500 {'error': 'internal error', 'request_id': 'req-boom'}
{'level': 'INFO', 'message': 'loading order', 'order_id': 7, 'request_id': 'req-7'}
{'duration_ms': '<float>', 'level': 'INFO', 'message': 'request', 'request_id': 'req-7', 'route': '/orders/<int:order_id>', 'status': 200, 'trace_id': '<32 hex>'}
{'level': 'INFO', 'message': 'loading order', 'order_id': 8, 'request_id': '<8 hex>'}
{'duration_ms': '<float>', 'level': 'INFO', 'message': 'request', 'request_id': '<8 hex>', 'route': '/orders/<int:order_id>', 'status': 200, 'trace_id': '<32 hex>'}
{'duration_ms': '<float>', 'level': 'WARNING', 'message': 'request', 'request_id': '<8 hex>', 'route': '/slow', 'status': 200, 'trace_id': '<32 hex>'}
{'duration_ms': '<float>', 'level': 'INFO', 'message': 'request', 'request_id': '<8 hex>', 'route': 'unmatched', 'status': 404, 'trace_id': '<32 hex>'}
{'exception': 'ValueError', 'level': 'ERROR', 'message': 'unhandled exception', 'request_id': 'req-boom', 'route': '/boom'}
{'duration_ms': '<float>', 'level': 'INFO', 'message': 'request', 'request_id': 'req-boom', 'route': '/boom', 'status': 500, 'trace_id': '<32 hex>'}
200 503 {'failed': ['database'], 'status': 'unavailable'}
['http_requests_total{method="GET",route="/boom",status="500"} 1', 'http_requests_total{method="GET",route="/livez",status="200"} 1', 'http_requests_total{method="GET",route="/orders/<int:order_id>",status="200"} 2', 'http_requests_total{method="GET",route="/readyz",status="503"} 2', 'http_requests_total{method="GET",route="/slow",status="200"} 1', 'http_requests_total{method="GET",route="unmatched",status="404"} 1']
['le="0.005" 0', 'le="0.01" 0', 'le="0.05" 0', 'le="0.1" 1', 'le="0.5" 1', 'le="1.0" 1', 'le="+Inf" 1']
profile captured: True | fib is the hot spot: True | recursive calls counted: True
```

### Read the results

- The startup log line is JSON with a stable shape. During requests, every line carries the same `request_id`, including the `loading order` line that the view wrote with a plain `log.info`. The filter put it there, so the view did not have to know. Generated ids are masked as `<8 hex>` in the output because they differ on every run.
- The upstream `traceparent` was reused: the response and the downstream call carry the **same trace id**, with a new span id, and the request id was forwarded in the header. The fast routes logged at `INFO`, the slow route at `WARNING`, and the unmatched URL as the route `unmatched` with its real `404` status (the catch-all handler returns HTTP exceptions unchanged, and without that line every 404 would be reported as a 500).
- The failing route returned a JSON `500` with the request id and wrote one `ERROR` line with the exception type and route. The metric labels use route patterns, so `/orders/7` and `/orders/8` count toward the single series `/orders/<int:order_id>`.
- Liveness stayed `200` when the database was down, and readiness turned `503` with the failed dependency. The histogram shows that the 0.07 second request fell into the `0.1` bucket and above, and not into the faster ones.
- The profile report listed `fib` as the hot spot with its recursive call count.

{{< part "ops" "Running observable services" >}}

- **Log to stdout in JSON** and let the platform (Kubernetes, systemd, Docker) collect it. Include the release version and environment in every line, and keep personal data and secrets out. Use sampling for high-volume debug logs, and keep `INFO` for the access line.
- **Propagate context everywhere.** Pass `traceparent` and the request id to outgoing HTTP calls, queue messages and background tasks. Without propagation each service has its own, unrelated story.
- **Alert on symptoms.** Page on error ratio and latency SLOs (for example 99% of requests under 500 ms, 99.9% success), not on CPU. Use multi-window burn-rate alerts from the SRE workbook so that alerts are meaningful and rare.
- **Keep metric cardinality bounded.** Route patterns, methods and status classes are fine. User ids, raw URLs and error messages are not. Check the number of series, since a cardinality explosion can take down your metrics system.
- **Multi-process servers need care.** With Gunicorn each worker has its own registry. Use `prometheus_client`'s multiprocess mode (a shared directory) or push to a collector, and expose metrics on an internal port, never publicly.
- **Probe design.** Liveness should only fail when restarting helps (deadlock). Readiness checks real dependencies with short timeouts and caches the answer for a second or two. Startup probes protect slow starts. Never make every instance depend on the database for liveness.
- **Find slow queries in the database.** Log statements over a threshold using SQLAlchemy's `before_cursor_execute` and `after_cursor_execute` events, enable the database's slow query log or `pg_stat_statements`, and set `statement_timeout`.
- **Profile in production sparingly.** A sampling profiler such as `py-spy dump` or `py-spy record` attaches to a running process with little overhead, while deterministic profilers like `cProfile` slow the process down and belong in staging.

| Symptom | Likely cause | First action |
|---|---|---|
| Log lines from libraries lack the request id | The filter is on a logger, not on the handler | Attach the filter to the handler, as shown |
| Metrics system is overloaded | High-cardinality labels (raw URLs, user ids) | Label with the route pattern only |
| Counters reset or disagree between workers | Per-process registries under Gunicorn | Use multiprocess mode or a sidecar collector |
| All instances restart during a database outage | Liveness checks the database | Move the check to readiness |
| p99 latency is high but averages look fine | Averages hide the tail | Use histograms and look at percentiles per route |

{{< part "impact" "What you can do now" >}}

- Emit structured, correlated logs from one place, with request ids that cover library log lines.
- Expose RED metrics with route patterns, latency histograms and Prometheus formatting.
- Propagate W3C trace context, and design liveness, readiness and profiling for real operations.

{{< callout type="exercise" title="Exercise: A slow-request logger" >}}
Build a Flask app with `before_request` and `after_request` hooks that measure each request's duration with an injectable clock (a list `now = [0.0]` read by a function). Log a warning to a list `warnings` as `slow <METHOD> <route> <ms>ms` when the duration exceeds 100 ms, using the route pattern. Add routes `/fast/<int:n>` and `/slow/<int:n>`, where `/slow` advances the clock by 0.25 seconds when called. Check that two fast calls with different ids create no warning, that `/slow/1` and `/slow/2` each create one with the pattern `/slow/<int:n>`, and that an unmatched URL never warns and does not crash the hook.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from flask import Flask, g, request

now = [0.0]
warnings = []
app = Flask(__name__)

@app.before_request
def start():
    g.started = now[0]

@app.after_request
def finish(response):
    elapsed_ms = round((now[0] - g.started) * 1000)
    route = request.url_rule.rule if request.url_rule else "unmatched"
    if elapsed_ms > 100:
        warnings.append(f"slow {request.method} {route} {elapsed_ms}ms")
    return response

@app.get("/fast/<int:n>")
def fast(n):
    return {"n": n}

@app.get("/slow/<int:n>")
def slow(n):
    now[0] += 0.25
    return {"n": n}

c = app.test_client()
c.get("/fast/1"); c.get("/fast/2")
assert warnings == []
c.get("/slow/1"); c.get("/slow/2")
assert warnings == ["slow GET /slow/<int:n> 250ms", "slow GET /slow/<int:n> 250ms"]
assert c.get("/missing").status_code == 404 and len(warnings) == 2
```

</details>

{{< quiz id="fl62a" q="Why must liveness not depend on the database?" options="A database outage would restart every healthy instance and worsen it|Databases cannot be probed|Liveness must be slow" answer="0" explain="Restarting does not fix an external outage. Liveness should fail only when a restart helps, and readiness should carry dependency checks." >}}

{{< quiz id="fl62b" q="Why label metrics with the route pattern and not the URL?" options="Every distinct label value creates a time series, and raw URLs are unbounded|Patterns are shorter|Prometheus forbids slashes" answer="0" explain="Ids in URLs would create a new series per user or object. The pattern keeps the number of series bounded." >}}

**Further reading**

- [Flask documentation: Logging](https://flask.palletsprojects.com/en/stable/logging/) and [Application Dispatching: middleware](https://flask.palletsprojects.com/en/stable/patterns/appdispatch/)
- [W3C Recommendation: Trace Context](https://www.w3.org/TR/trace-context/) and [OpenTelemetry Python documentation](https://opentelemetry.io/docs/languages/python/)
- [Prometheus documentation: Metric and label naming](https://prometheus.io/docs/practices/naming/) and [prometheus_client multiprocess mode](https://prometheus.github.io/client_python/multiprocess/)
- [Werkzeug documentation: Application Profiler](https://werkzeug.palletsprojects.com/en/stable/middleware/profiler/)
- Betsy Beyer et al., eds., *Site Reliability Engineering* (O'Reilly, 2016), the chapter on monitoring distributed systems. Free at [sre.google](https://sre.google/sre-book/monitoring-distributed-systems/).
- Betsy Beyer et al., eds., *The Site Reliability Workbook* (O'Reilly, 2018), the chapter on alerting on SLOs.
- Charity Majors, Liz Fong-Jones and George Miranda, *Observability Engineering* (O'Reilly, 2022).
