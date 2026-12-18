---
title: "Async Views and the ORM"
linkTitle: "Async Views and the ORM"
description: "Know when async Django helps: write async views, use the async ORM methods, bridge sync and async code safely, run transactions from async, and stream."
weight: 1
---

{{< part "concept" "Async is for waiting, not for computing" >}}

Django has supported **async views** since version 3.1 and has been extending the async ORM interface since 4.1. The promise is not that a request becomes faster. It is that a worker can **serve other requests while one request waits** for something slow: an HTTP call to a payment provider, a call to a model API, a chat message from a WebSocket. A request that is mostly CPU work or one fast database query gains nothing from `async def`, and gets some overhead.

How it fits together:

- **ASGI.** Async views need an ASGI server (Uvicorn, Daphne, Hypercorn) and the `asgi.py` entry point. Under WSGI an async view still works, but Django runs it in a fresh event loop per request, so you lose the benefit.
- **Views can be mixed.** A sync view served by ASGI runs in a **thread pool** (via `sync_to_async`), and an async view runs in the event loop. Django adapts both ways, and every adaptation costs a thread hop, so choose one style per path and avoid ping-ponging inside a request.
- **The async ORM interface.** Querysets support `async for`, and the model API has async variants prefixed with `a`: `aget`, `afirst`, `acount`, `aexists`, `acreate`, `aupdate_or_create`, `abulk_create`, `aiterator`, `arefresh_from_db`, `asave`, `adelete`. Calling the sync version (`count()`, `get()`) from async code raises `SynchronousOnlyOperation`, which is a safety net against blocking the event loop. Check the release notes of your Django version for what runs natively and what still uses a thread pool underneath. The interface is async, but each connection still belongs to one thread.
- **Transactions are synchronous.** `transaction.atomic()` cannot span `await` points. Put the transactional work in a plain function and call it with `sync_to_async`.
- **Bridges.** `sync_to_async(fn)` runs sync code from async code, in a thread. By default (`thread_sensitive=True`) all such calls share one thread so that thread-bound things like database connections behave. `async_to_sync(fn)` runs an async function from sync code, such as a management command.

The rule of thumb: use `async def` when the view **awaits several independent I/O calls** (fan-out with `asyncio.gather`), streams data, or holds long connections. Keep ordinary CRUD views synchronous. And never call blocking code (`requests.get`, `time.sleep`, a sync SDK) inside an async view, because it stops the whole event loop for every request in that process.

```mermaid
flowchart LR
  U["Uvicorn (ASGI)"] --> L["Event loop"]
  L --> A["async view: await I/O, gather"]
  L -->|"sync_to_async: thread pool"| S["sync view or ORM transaction"]
  A -->|"async ORM: aget, async for"| DB[("Database")]
```

{{< part "code" "Async views in practice" >}}

### Set up a file database and async views

SQLite in memory is private to one connection, and async code touches the database from another thread, so the example uses a database file. The async views use the async ORM methods, and the test `AsyncClient` calls them without a server.

```python {output=auto}
import asyncio
import tempfile
import time
from pathlib import Path

import django
from django.conf import settings

settings.configure(
    SECRET_KEY="demo", ALLOWED_HOSTS=["testserver"], ROOT_URLCONF=__name__, USE_TZ=True,
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": str(Path(tempfile.mkdtemp()) / "async.sqlite3")}},
)
django.setup()

from django.db import connection, models
from django.http import JsonResponse
from django.test import AsyncClient
from django.urls import path

class Book(models.Model):
    title = models.CharField(max_length=60)
    year = models.PositiveSmallIntegerField()

    class Meta:
        app_label = "library"

with connection.schema_editor() as editor:
    editor.create_model(Book)
Book.objects.bulk_create([Book(title=f"Book {i}", year=2000 + i) for i in range(5)])

async def book_detail(request, pk):
    try:
        book = await Book.objects.aget(pk=pk)                       # async ORM method
    except Book.DoesNotExist:
        return JsonResponse({"error": "not found"}, status=404)
    return JsonResponse({"title": book.title, "year": book.year})

async def recent_titles(request):
    titles = [book.title async for book in Book.objects.filter(year__gte=2003).order_by("year")]     # async for
    return JsonResponse({"titles": titles, "count": await Book.objects.acount()})

urlpatterns = [path("books/<int:pk>/", book_detail), path("recent/", recent_titles)]

async def demo():
    client = AsyncClient()
    first = await client.get("/books/1/")
    print(first.status_code, first.json(), (await client.get("/books/99/")).status_code)
    print((await client.get("/recent/")).json())

asyncio.run(demo())
```

### The safety net: sync ORM calls are refused

Calling a blocking ORM method inside a coroutine raises an error, instead of silently freezing the event loop.

```python {cont=true}
from django.core.exceptions import SynchronousOnlyOperation

async def mistake():
    try:
        return Book.objects.count()                  # sync method in async code
    except SynchronousOnlyOperation as error:
        return str(error)

print(asyncio.run(mistake()))
```

### Where async pays: independent waits

A view that calls two slow services one after another waits for the sum. With `asyncio.gather` it waits for the slowest one. The `sleep` stands for a network call.

```python {cont=true}
async def fake_service(name, delay):
    await asyncio.sleep(delay)
    return f"{name} done"

async def sequential(request):
    return JsonResponse({"results": [await fake_service("billing", 0.2), await fake_service("shipping", 0.2)]})

async def concurrent(request):
    results = await asyncio.gather(fake_service("billing", 0.2), fake_service("shipping", 0.2))
    return JsonResponse({"results": results})

urlpatterns.extend([path("sequential/", sequential), path("concurrent/", concurrent)])
from django.urls import clear_url_caches
clear_url_caches()

async def timing():
    client = AsyncClient()
    timings = {}
    for name in ("sequential", "concurrent"):
        started = time.perf_counter()
        await client.get(f"/{name}/")
        timings[name] = time.perf_counter() - started
    return timings

timings = asyncio.run(timing())
print({name: round(seconds, 1) for name, seconds in timings.items()})
print("gather is about twice as fast:", timings["concurrent"] < timings["sequential"] * 0.75)
```

### Transactions and sync-only code behind sync_to_async

`atomic()` does not work across `await`. The transactional work is a plain function, and the async view runs it in the thread that owns the connection.

```python {cont=true}
from asgiref.sync import async_to_sync, sync_to_async
from django.db import transaction

def rename_all(prefix):
    with transaction.atomic():
        for book in Book.objects.all():
            book.title = f"{prefix} {book.pk}"
            book.save(update_fields=["title"])
        return Book.objects.count()

async def rename_view(request):
    count = await sync_to_async(rename_all)("Renamed")             # runs in a thread, transaction intact
    return JsonResponse({"renamed": count})

async def broken():
    with transaction.atomic():
        await Book.objects.acount()

urlpatterns.append(path("rename/", rename_view))
clear_url_caches()

async def run_rename():
    print((await AsyncClient().get("/rename/")).json(), await Book.objects.values_list("title", flat=True).afirst())
    try:
        await broken()
    except SynchronousOnlyOperation:
        print("atomic() inside a coroutine is refused")

asyncio.run(run_rename())
print(async_to_sync(fake_service)("called from sync code", 0))
```

### Stream a response with an async generator

An async view can return a `StreamingHttpResponse` whose body is an async generator, such as server-sent events. The worker is free between events.

```python {cont=true}
from django.http import StreamingHttpResponse

async def events(request):
    async def stream():
        for number in range(3):
            await asyncio.sleep(0)                                     # waiting for the next event
            yield f"data: tick {number}\n\n"
    return StreamingHttpResponse(stream(), content_type="text/event-stream")

urlpatterns.append(path("events/", events))
clear_url_caches()

async def read_stream():
    response = await AsyncClient().get("/events/")
    return [chunk.decode().strip() async for chunk in response.streaming_content], response["Content-Type"]

print(asyncio.run(read_stream()))
```

```text {filename="Output"}
200 {'title': 'Book 0', 'year': 2000} 404
{'titles': ['Book 3', 'Book 4'], 'count': 5}
You cannot call this from an async context - use a thread or sync_to_async.
{'sequential': 0.4, 'concurrent': 0.2}
gather is about twice as fast: True
{'renamed': 5} Renamed 1
atomic() inside a coroutine is refused
called from sync code done
(['data: tick 0', 'data: tick 1', 'data: tick 2'], 'text/event-stream')
```

### Read the results

- The async views fetched one row with `aget`, iterated a queryset with `async for` and counted with `acount`. A missing row gave 404.
- The sync `count()` raised `SynchronousOnlyOperation` with an explanation.
- The two simulated 0.2 second calls took about 0.4 seconds one after another and about 0.2 seconds with `gather`.
- The transaction ran in a worker thread and renamed every row, and an `atomic()` inside a coroutine was refused. `async_to_sync` ran a coroutine from synchronous code.
- The stream delivered three events as separate chunks with the `text/event-stream` content type.

{{< part "ops" "Running async Django" >}}

- **Choose the server on purpose.** Use Uvicorn (or Gunicorn with Uvicorn workers) with `asgi.py`, one worker per core, and test under the same server as in production. Async code under a WSGI server behaves differently.
- **Find blocking calls.** One `requests.get()` or `time.sleep()` in an async view blocks every request of that process. Use async libraries (`httpx.AsyncClient`, async drivers) or wrap blocking calls in `sync_to_async`. In development, `PYTHONASYNCIODEBUG=1` or the asyncio debug mode reports slow callbacks.
- **Share clients and pools.** Create one `httpx.AsyncClient` per process (in the ASGI lifespan) rather than per request, and set timeouts on every outgoing call.
- **Mind the database connections.** Each thread has its own connection, and the thread pool can grow. Size `CONN_MAX_AGE` and the pool settings (`OPTIONS["pool"]` with PostgreSQL and psycopg 3) for the number of threads and processes, and make sure the database `max_connections` is higher than the total.
- **Keep transactions short and synchronous.** Do the transaction in one sync function, as above, and do not hold it open while awaiting external calls.
- **Do not mix authentication and middleware carelessly.** A sync middleware in an async stack forces thread hops for every request. Use `@sync_and_async_middleware` for your own middleware, and check that the middleware you install supports async.
- **Cancel and time out.** A disconnecting client cancels the view's task. Use `asyncio.timeout()` around slow calls, make cleanup idempotent, and be careful with work that must complete, which belongs in a background task and not in the request.
- **Measure before moving to async.** A sync Django app with enough workers is simpler and often fast enough. Move the endpoints that fan out to slow services, long-lived connections and streaming, and leave the rest.

| Symptom | Likely cause | First action |
|---|---|---|
| `SynchronousOnlyOperation` | A sync ORM call or `atomic()` in a coroutine | Use the `a...` method, or wrap in `sync_to_async` |
| Latency grows for every request under load | A blocking call inside an async view | Replace it with an async client or move it to a thread |
| "Too many connections" on the database | Thread pool plus many workers each holding connections | Pool connections, lower workers, raise `max_connections` carefully |
| Async view is not faster | Only one fast query, or running under WSGI | Keep it sync, or switch to ASGI and use `gather` for real fan-out |

{{< part "impact" "What you can do now" >}}

- Decide where async helps in a Django application, and where it does not.
- Write async views with the async ORM methods, and bridge to sync code with `sync_to_async` and `async_to_sync`.
- Fan out independent I/O with `gather`, stream responses, and keep transactions synchronous.
- Recognize and remove blocking calls from the event loop.

{{< callout type="exercise" title="Exercise: Fan out with a timeout" >}}
Write an async view `/dashboard/` that calls three fake services (`async def` functions that sleep for 0.1, 0.1 and 2.0 seconds and return their name) at the same time with `asyncio.gather`, each wrapped in `asyncio.wait_for(..., timeout=0.5)`. Services that time out should appear in the response as `null`, with `return_exceptions=True` used in `gather`, and the response should list which services failed. Check the JSON and that the whole request takes less than one second.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import asyncio
import time

import django
from django.conf import settings

settings.configure(SECRET_KEY="demo", ALLOWED_HOSTS=["testserver"], ROOT_URLCONF=__name__)
django.setup()

from django.http import JsonResponse
from django.test import AsyncClient
from django.urls import path

async def service(name, delay):
    await asyncio.sleep(delay)
    return name

async def dashboard(request):
    calls = {"billing": 0.1, "shipping": 0.1, "analytics": 2.0}
    results = await asyncio.gather(*(asyncio.wait_for(service(n, d), timeout=0.5) for n, d in calls.items()), return_exceptions=True)
    data = {name: (None if isinstance(result, BaseException) else result) for name, result in zip(calls, results)}
    return JsonResponse({"data": data, "failed": [name for name, value in data.items() if value is None]})

urlpatterns = [path("dashboard/", dashboard)]

async def main():
    started = time.perf_counter()
    response = await AsyncClient().get("/dashboard/")
    return response.json(), time.perf_counter() - started

body, elapsed = asyncio.run(main())
assert body == {"data": {"billing": "billing", "shipping": "shipping", "analytics": None}, "failed": ["analytics"]}
assert elapsed < 1.0
```

</details>

{{< quiz id="dj51a" q="When does an async view give a real benefit?" options="When it awaits several independent slow I/O calls or streams|When it runs one fast database query|When it does heavy CPU work" answer="0" explain="Async lets one worker serve other requests while waiting. Fast queries and CPU-bound work gain nothing and pay for the extra machinery." >}}

{{< quiz id="dj51b" q="How do you run a transaction from an async view?" options="Put it in a sync function and call it with sync_to_async|Use async with transaction.atomic()|Wrap each query in await" answer="0" explain="atomic() is synchronous and cannot span await points. Run the whole transactional function in the thread that owns the connection." >}}

**Further reading**

- [Django documentation: Asynchronous support](https://docs.djangoproject.com/en/stable/topics/async/) and [Async views](https://docs.djangoproject.com/en/stable/topics/http/views/#async-views)
- [asgiref documentation: sync_to_async and async_to_sync](https://github.com/django/asgiref)
- [Python documentation: asyncio](https://docs.python.org/3/library/asyncio.html)
- Caleb Hattingh, *Using Asyncio in Python* (O'Reilly, 2020).
- Matthew Fowler, *Python Concurrency with asyncio* (Manning, 2022).
