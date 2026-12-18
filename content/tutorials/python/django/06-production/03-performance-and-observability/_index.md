---
title: "Performance and Observability"
linkTitle: "Performance and Observability"
description: "Find and fix slow Django requests: structured logs with request ids, per-request query budgets, metrics, health checks, connection management and profiling."
weight: 3
---

{{< part "concept" "You cannot tune what you cannot see" >}}

Performance work without measurement is guessing, and operating without signals is flying blind. In production you want to answer, within minutes and without shipping new code: *is the service healthy, which endpoint is slow or failing, for whom, since which deploy, and why?* That is **observability**, and it rests on three kinds of signal: **logs** (what happened in one request), **metrics** (aggregated numbers over time) and **traces** (where the time went across services).

For a Django application the typical causes of slowness are few, and they show up in the signals if you collect the right ones:

- **The database.** Too many queries (N+1), slow queries (missing indexes, large scans), connections opened per request, and lock waits. A per-request **query count and total database time** is the most useful number a Django team can log, because most slow requests are database-bound.
- **External calls** without timeouts, sequential when they could be concurrent.
- **Python work in the request**: serialization of large payloads, template rendering with heavy loops, image processing. A **profiler** finds these.
- **Capacity**: too few workers or threads for the traffic, or memory pressure.

The building blocks that turn this into practice:

- **Structured logging.** One JSON object per line with stable fields (`level`, `message`, `request_id`, `route`, `status`, `duration_ms`, `queries`), so a log system can filter and aggregate. A **request id** (taken from an incoming header or generated) travels in a `contextvars` variable and appears on every line, including the lines from libraries, which makes one request traceable.
- **A request-scoped query counter** built on `connection.execute_wrapper`, with a **budget**: when a request exceeds it, log a warning with the route. This turns hidden N+1 queries into alerts.
- **Metrics** on the RED method: request **R**ate, **E**rrors and **D**uration, labeled by route name (not by raw URL, to keep label values few), exposed in the Prometheus text format or sent to your metrics service.
- **Health endpoints**: *liveness* ("the process answers", used to restart it) and *readiness* ("it can serve now, the database is reachable", used to route traffic). Keep them separate, so a database outage makes the instance unready and does not trigger a restart storm.
- **Connection management.** By default Django opens a connection per request and closes it at the end, which costs a connection handshake on every request. `CONN_MAX_AGE` keeps connections open for a number of seconds, `CONN_HEALTH_CHECKS` tests a reused connection before use, and with PostgreSQL and psycopg 3 the `pool` option in `OPTIONS` uses a real connection pool. Total connections are `processes × threads × pool size`, which must stay under the database's `max_connections`.

```mermaid
flowchart LR
  R["Request"] --> M["Observe middleware: request id, query counter, timer"]
  M --> V["View"]
  M --> L["JSON log line: route, status, duration, queries"]
  M --> C["Metrics: rate, errors, duration by route"]
  M -->|"queries > budget"| W["Warning log"]
  H["/healthz, /readyz"] --> O["Orchestrator"]
```

{{< part "code" "Instrumenting a Django app" >}}

### Structured logs with a request id

The `LOGGING` setting writes JSON lines to a stream (here a string buffer, standing in for stdout). A formatter adds the request id stored in a context variable, and the same formatter handles the logger that Django itself uses for server errors.

```python {output=auto}
import contextvars
import io
import json
import logging

import django
from django.conf import settings

request_id = contextvars.ContextVar("request_id", default="-")
log_stream = io.StringIO()

class JsonFormatter(logging.Formatter):
    def format(self, record):
        data = {"level": record.levelname, "logger": record.name, "message": record.getMessage(), "request_id": request_id.get()}
        data.update(getattr(record, "fields", {}))
        return json.dumps(data, sort_keys=True)

settings.configure(
    SECRET_KEY="demo", ALLOWED_HOSTS=["testserver"], ROOT_URLCONF=__name__, USE_TZ=True,
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    MIDDLEWARE=["__main__.Observe"],
    LOGGING={"version": 1, "disable_existing_loggers": False,
             "formatters": {"json": {"()": JsonFormatter}},
             "handlers": {"stream": {"class": "logging.StreamHandler", "stream": log_stream, "formatter": "json"}},
             "loggers": {"app": {"handlers": ["stream"], "level": "INFO", "propagate": False},
                         "django.request": {"handlers": ["stream"], "level": "WARNING", "propagate": False}}},
)
django.setup()

logger = logging.getLogger("app")
request_id.set("demo-1")
logger.info("service starting", extra={"fields": {"version": "1.4.2"}})
print(log_stream.getvalue().strip())
request_id.set("-")
```

### Middleware: request id, query counter, timing and budget

The middleware sets the request id, wraps the database connection to count queries and measure their time, and then writes one summary line per request. A request over the query budget gets a warning. The metrics are plain counters keyed by route name and status.

```python {cont=true}
import time
import uuid
from collections import defaultdict

from django.db import connection

QUERY_BUDGET = 5
requests_total = defaultdict(int)
duration_sum = defaultdict(float)

class QueryCounter:
    def __init__(self):
        self.count, self.seconds = 0, 0.0

    def __call__(self, execute, sql, params, many, context):
        started = time.perf_counter()
        try:
            return execute(sql, params, many, context)
        finally:
            self.count += 1
            self.seconds += time.perf_counter() - started

class Observe:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = request_id.set(request.headers.get("X-Request-ID") or uuid.uuid4().hex[:8])
        counter, started = QueryCounter(), time.perf_counter()
        status = 500
        try:
            with connection.execute_wrapper(counter):
                response = self.get_response(request)
            status = response.status_code
            response["X-Request-ID"] = request_id.get()
            return response
        finally:
            elapsed = time.perf_counter() - started
            match = request.resolver_match
            route = match.route if match else "unmatched"
            requests_total[(request.method, route, str(status))] += 1
            duration_sum[(request.method, route)] += elapsed
            fields = {"method": request.method, "route": route, "status": status,
                      "duration_ms": round(elapsed * 1000, 1), "queries": counter.count, "db_ms": round(counter.seconds * 1000, 1)}
            logger.info("request", extra={"fields": fields})
            if counter.count > QUERY_BUDGET:
                logger.warning("query budget exceeded", extra={"fields": {"route": route, "queries": counter.count, "budget": QUERY_BUDGET}})
            request_id.reset(token)
```

### Views: an N+1 endpoint, a fixed one, and a crash

Eight books and eight authors make the naive view run nine queries. The fixed view joins them. The `boom` view fails, and Django's own `django.request` logger records the error with the same request id.

```python {cont=true}
from django.db import models
from django.http import HttpResponse, JsonResponse
from django.test import Client
from django.urls import path

class Author(models.Model):
    name = models.CharField(max_length=40)

    class Meta:
        app_label = "library"

class Book(models.Model):
    author = models.ForeignKey(Author, on_delete=models.CASCADE)
    title = models.CharField(max_length=60)

    class Meta:
        app_label = "library"

with connection.schema_editor() as editor:
    editor.create_model(Author)
    editor.create_model(Book)
for i in range(8):
    Book.objects.create(author=Author.objects.create(name=f"Author {i}"), title=f"Book {i}")

def slow_list(request):
    return JsonResponse({"rows": [f"{b.title} by {b.author.name}" for b in Book.objects.all()]})       # N+1

def fast_list(request):
    return JsonResponse({"rows": [f"{b.title} by {b.author.name}" for b in Book.objects.select_related("author")]})

def boom(request):
    raise RuntimeError("unexpected failure")

urlpatterns = [path("slow/", slow_list), path("fast/", fast_list), path("boom/", boom)]

def lines():
    entries = [json.loads(line) for line in log_stream.getvalue().splitlines()]
    log_stream.seek(0)
    log_stream.truncate()
    return entries

client = Client(raise_request_exception=False)
client.get("/slow/", headers={"X-Request-ID": "req-slow"})
client.get("/fast/", headers={"X-Request-ID": "req-fast"})
for entry in lines():
    keep = {k: entry[k] for k in ("message", "request_id", "route", "status", "queries", "budget") if k in entry}
    print(keep)
```

### The same request id on library logs

An unexpected exception is logged by Django with the traceback hidden from clients. Because the formatter reads the context variable, that line carries the request id, so it can be matched with the access line.

```python {cont=true}
response = client.get("/boom/", headers={"X-Request-ID": "req-boom"})
print(response.status_code, response["X-Request-ID"])
for entry in lines():
    print({k: entry[k] for k in ("level", "logger", "message", "request_id", "status") if k in entry})
```

### Metrics in the Prometheus text format

Counters per route pattern (not per URL) and status, plus the duration totals, are enough to compute the rate, the error rate and the mean latency. The durations vary on each run, so the output shows a placeholder where the number would be.

```python {cont=true}
def metrics_text():
    rows = ["# TYPE http_requests_total counter"]
    for (method, route, status), count in sorted(requests_total.items()):
        rows.append(f'http_requests_total{{method="{method}",route="{route}",status="{status}"}} {count}')
    rows.append("# TYPE http_request_duration_seconds_sum counter")
    for (method, route), total in sorted(duration_sum.items()):
        rows.append(f'http_request_duration_seconds_sum{{method="{method}",route="{route}"}} {"<seconds>" if total > 0 else 0}')
    return "\n".join(rows)

print(metrics_text())
```

### Liveness and readiness

Liveness only says that the process answers. Readiness checks the database, and answers 503 when it cannot be reached, so the load balancer stops sending requests while the process stays alive.

```python {cont=true}
from unittest import mock
from django.db import OperationalError

def livez(request):
    return JsonResponse({"status": "alive"})

def readyz(request):
    try:
        connection.ensure_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except OperationalError:
        return JsonResponse({"status": "database unavailable"}, status=503)
    return JsonResponse({"status": "ready"})

urlpatterns.extend([path("livez/", livez), path("readyz/", readyz)])
from django.urls import clear_url_caches
clear_url_caches()

print(client.get("/livez/").status_code, client.get("/readyz/").status_code)
with mock.patch.object(connection, "ensure_connection", side_effect=OperationalError("connection refused")):
    print(client.get("/livez/").status_code, client.get("/readyz/").status_code)
lines()
```

### Profile the Python part

When the queries are fine and the request is still slow, a profiler shows where the time goes. `cProfile` ranks functions by cumulative time. Here a function that burns time stands out immediately.

```python {cont=true}
import cProfile
import pstats

def quick_part():
    return sum(range(1000))

def slow_part():
    time.sleep(0.05)
    return quick_part()

def handler():
    return [slow_part() for _ in range(3)] + [quick_part()]

profiler = cProfile.Profile()
profiler.runcall(handler)
stats = pstats.Stats(profiler)
mine = [(entry[3], name) for name, entry in ((key[2], value) for key, value in stats.stats.items()) if name in ("slow_part", "quick_part", "handler")]
print([name for _, name in sorted(mine, reverse=True)][:2], "| slow_part calls:", stats.stats[next(k for k in stats.stats if k[2] == "slow_part")][0])
```

```text {filename="Output"}
{"level": "INFO", "logger": "app", "message": "service starting", "request_id": "demo-1", "version": "1.4.2"}
{'message': 'service starting', 'request_id': 'demo-1'}
{'message': 'request', 'request_id': 'req-slow', 'route': 'slow/', 'status': 200, 'queries': 9}
{'message': 'query budget exceeded', 'request_id': 'req-slow', 'route': 'slow/', 'queries': 9, 'budget': 5}
{'message': 'request', 'request_id': 'req-fast', 'route': 'fast/', 'status': 200, 'queries': 1}
500 req-boom
{'level': 'ERROR', 'logger': 'django.request', 'message': 'Internal Server Error: /boom/', 'request_id': 'req-boom'}
{'level': 'INFO', 'logger': 'app', 'message': 'request', 'request_id': 'req-boom', 'status': 500}
# TYPE http_requests_total counter
http_requests_total{method="GET",route="boom/",status="500"} 1
http_requests_total{method="GET",route="fast/",status="200"} 1
http_requests_total{method="GET",route="slow/",status="200"} 1
# TYPE http_request_duration_seconds_sum counter
http_request_duration_seconds_sum{method="GET",route="boom/"} <seconds>
http_request_duration_seconds_sum{method="GET",route="fast/"} <seconds>
http_request_duration_seconds_sum{method="GET",route="slow/"} <seconds>
200 200
200 503
['handler', 'slow_part'] | slow_part calls: 3
```

### Connection settings for production

These settings are not run here, because they need PostgreSQL and psycopg 3. They keep connections open instead of reconnecting per request, check reused connections, or use a real pool.

```python {norun=true}
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "shop",
        "CONN_MAX_AGE": 60,              # keep a connection for up to 60 seconds (None = unlimited; 0 = close after each request)
        "CONN_HEALTH_CHECKS": True,      # test a reused connection before using it
        "OPTIONS": {
            # With psycopg 3, use a pool instead of CONN_MAX_AGE (do not combine them):
            # "pool": {"min_size": 2, "max_size": 10, "timeout": 5},
            "options": "-c statement_timeout=5000",     # cancel any query that runs longer than 5 seconds
        },
    }
}
```

### Read the results

- The startup line is JSON with a stable shape, the request id and the extra field. The second line is the same entry read back from the buffer, to show the fields as a dictionary.
- The naive view ran 9 queries (one for the books and one per author) and the fixed view ran 1. The first request also produced a `query budget exceeded` warning that names the route and the numbers, and the second did not.
- The crashed request returned 500 and still carried the `X-Request-ID` header, because Django turns the exception into a response before it reaches the outer middleware. Django's own `django.request` log line carried the same id `req-boom`, next to the access line, so a user who quotes the header lets you find every line of that request.
- The metrics grouped requests by route pattern and status code, so the 500 is visible as a separate series.
- Liveness stayed 200 when the database was unreachable, and readiness turned 503.
- The profile ranked `handler` and `slow_part` on top, called three times, and `quick_part` far below.

{{< part "ops" "Performance operations" >}}

- **Log in JSON to stdout** and let the platform collect it. Include `request_id`, `route`, `status`, `duration_ms`, `queries` and the user id (not the email). Never log passwords, tokens or full request bodies, and filter sensitive fields in `django.request` reports (`@sensitive_variables`, `@sensitive_post_parameters`).
- **Propagate the request id.** Accept it from the proxy (`X-Request-ID`), return it in a response header, and send it in outgoing calls and background tasks, so one id ties a user report to logs across services. OpenTelemetry does this for traces with the W3C `traceparent` header.
- **Use route patterns as metric labels.** Raw URLs with ids create an unbounded number of series, which overloads the metrics system. Alert on symptoms (error rate, p95 and p99 latency against an SLO), not on every cause.
- **Budget your queries.** Enforce `assertNumQueries` in tests for the important views, and keep a runtime warning like the one above. Add `django-debug-toolbar` in development, and a tool such as `django-silk` or an APM in staging to see the slow ones.
- **Find slow queries in the database too.** Enable the slow query log or `pg_stat_statements`, review the top statements weekly, and set `statement_timeout` for the application role so that one bad query cannot hold the database.
- **Size connections on purpose.** `workers × threads × pool size` must be below `max_connections`, with room for migrations and admin sessions. Put PgBouncer in front when you have many processes. Persistent connections need `CONN_HEALTH_CHECKS` or short lifetimes, so that a restarted database does not leave dead connections in the workers.
- **Profile with production-like data.** A profile on an empty database misleads. Use a sampling profiler (`py-spy`) on a running process when you cannot reproduce locally.
- **Watch capacity signals.** CPU, memory, queue depth of workers and the number of busy gunicorn workers show saturation before users feel it. Add load tests (Locust, k6) before major launches.
- **Deploy markers and error tracking.** Send the release version with every log line and error report (Sentry or similar), so you can tell whether a regression began with a deploy.

| Symptom | Likely cause | First action |
|---|---|---|
| One endpoint is slow while others are fine | N+1 queries or a missing index on that path | Read `queries` and `db_ms` in the log line, then `select_related`, indexes, `explain()` |
| Latency spikes under load, CPU is idle | Waiting for database connections or an external call without a timeout | Check pool and connection limits, add timeouts |
| Instances restart during a database outage | Liveness depends on the database | Move the check to readiness |
| "too many connections" errors | Workers times connections exceed `max_connections` | Pool or lower `CONN_MAX_AGE`, add PgBouncer, reduce workers |

{{< part "impact" "What you can do now" >}}

- Emit structured, correlated logs and per-request query counts and timings.
- Set query budgets, expose RED metrics with route labels, and write liveness and readiness checks.
- Configure persistent connections or pools sensibly.
- Profile a slow request and move from a symptom to a cause.

{{< callout type="exercise" title="Exercise: A slow-query logger" >}}
Write a `connection.execute_wrapper` callable `SlowQueryLogger(threshold_seconds, sink)` that appends a message `"slow query (N ms): <first 40 characters of the SQL>"` to the list `sink` for any query that takes longer than the threshold. Use a threshold of 0 to flag every query, then 10 seconds to flag none, on a small in-memory model, and check that the wrapper does not change the query results and that the SQL text is truncated to 40 characters.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import time

import django
from django.conf import settings

settings.configure(DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}, INSTALLED_APPS=[])
django.setup()

from django.db import connection, models

class Note(models.Model):
    text = models.CharField(max_length=20)

    class Meta:
        app_label = "notes"

with connection.schema_editor() as editor:
    editor.create_model(Note)

class SlowQueryLogger:
    def __init__(self, threshold_seconds, sink):
        self.threshold, self.sink = threshold_seconds, sink

    def __call__(self, execute, sql, params, many, context):
        started = time.perf_counter()
        try:
            return execute(sql, params, many, context)
        finally:
            elapsed = time.perf_counter() - started
            if elapsed > self.threshold:
                self.sink.append(f"slow query ({elapsed * 1000:.1f} ms): {sql[:40]}")

flagged = []
with connection.execute_wrapper(SlowQueryLogger(0, flagged)):
    Note.objects.create(text="hello")
    count = Note.objects.filter(text="hello").count()
assert count == 1 and len(flagged) >= 2
assert all(message.startswith("slow query (") and len(message.split("): ", 1)[1]) <= 40 for message in flagged)

quiet = []
with connection.execute_wrapper(SlowQueryLogger(10, quiet)):
    Note.objects.count()
assert quiet == []
```

</details>

{{< quiz id="dj63a" q="Why use the route pattern and not the raw URL as a metrics label?" options="Raw URLs with ids create an unbounded number of time series|Route patterns are shorter|Prometheus rejects slashes" answer="0" explain="Every distinct label value is a separate series. Ids in labels grow without limit and overload the metrics system." >}}

{{< quiz id="dj63b" q="Why separate liveness from readiness?" options="A database outage should stop traffic, not restart healthy processes|They check different ports|Readiness is only for development" answer="0" explain="Liveness decides restarts and readiness decides routing. Restarting every instance during a database outage only adds load and delays recovery." >}}

**Further reading**

- [Django documentation: Logging](https://docs.djangoproject.com/en/stable/topics/logging/) and [Database access: connection management and pooling](https://docs.djangoproject.com/en/stable/ref/databases/#connection-pool)
- [Django documentation: Performance and optimization](https://docs.djangoproject.com/en/stable/topics/performance/)
- [OpenTelemetry Python: Django instrumentation](https://opentelemetry-python-contrib.readthedocs.io/en/latest/instrumentation/django/django.html)
- [Prometheus: Exposition formats](https://prometheus.io/docs/instrumenting/exposition_formats/)
- Betsy Beyer et al., eds., *Site Reliability Engineering* (O'Reilly, 2016), the chapter on monitoring distributed systems. Free at [sre.google](https://sre.google/sre-book/monitoring-distributed-systems/).
- Charity Majors, Liz Fong-Jones and George Miranda, *Observability Engineering* (O'Reilly, 2022).
