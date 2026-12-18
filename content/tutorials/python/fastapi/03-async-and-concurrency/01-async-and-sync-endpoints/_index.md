---
title: "Async and Sync Endpoints"
linkTitle: "Async and Sync Endpoints"
description: "Know where def and async def endpoints run, how blocking calls freeze the event loop, and how to run blocking and CPU-bound work safely."
weight: 1
---

{{< part "concept" "Two kinds of endpoint, two places to run" >}}

FastAPI lets you write an endpoint as `async def` or as plain `def`. This is not a style choice. It decides **where your code runs**:

- **`async def`** runs **on the event loop**, in the same thread that serves every other request. While your code runs, nothing else on that loop can run. It must `await` often and never block.
- **`def`** runs in a **thread pool** (by default up to 40 threads from AnyIO). The event loop stays free while the thread works, so blocking calls are safe here.

The one rule that matters:

> **Never call blocking code inside `async def`.**

A blocking call (`time.sleep`, `requests.get`, a synchronous database driver, reading a large file, hashing a password) inside an `async def` endpoint freezes the **entire worker**. All other requests wait. Under load this looks like random timeouts.

Choose by what the endpoint calls:

| The endpoint calls | Use |
|---|---|
| Only async libraries (`httpx.AsyncClient`, `asyncpg`, async SQLAlchemy) | `async def` |
| Blocking libraries (`requests`, sync DB driver, file I/O) | `def` |
| CPU-heavy code (image processing, hashing, parsing big data) | `def` plus a process pool, or a separate worker |

When you must call blocking code from `async def`, push it to a thread with `anyio.to_thread.run_sync` (or `fastapi.concurrency.run_in_threadpool`). Threads help with **waiting** (I/O). They do not help with **computing** in pure Python, because of the GIL, so CPU-bound work needs processes.

```mermaid
flowchart LR
  R["Request"] --> D{"async def or def?"}
  D -- "async def" --> L["Event loop thread: must not block"]
  D -- "def" --> T["Thread pool: blocking is fine"]
```

{{< part "code" "Seeing where code runs" >}}

### Which thread runs each endpoint

Print the thread name from each kind of endpoint. The `async def` endpoint shares the loop's thread, and the `def` endpoint runs elsewhere.

```python {output=auto}
import asyncio
import threading
import time
import httpx
from fastapi import FastAPI

app = FastAPI()

@app.get("/async-thread")
async def async_thread():
    return {"thread": threading.current_thread().name}

@app.get("/sync-thread")
def sync_thread():
    return {"thread": threading.current_thread().name}

async def get_many(paths):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        started = time.perf_counter()
        responses = await asyncio.gather(*(client.get(path) for path in paths))
        return [r.json() for r in responses], time.perf_counter() - started

loop_thread = threading.current_thread().name
(a, b), _ = asyncio.run(get_many(["/async-thread", "/sync-thread"]))
print("async def on the loop thread:", a["thread"] == loop_thread)
print("def on a worker thread:", b["thread"] != loop_thread)
```

### Waiting properly and waiting badly

Both endpoints wait 0.2 seconds. `asyncio.sleep` gives the loop back, so three requests overlap. `time.sleep` inside `async def` blocks the loop, so they run one after another.

```python {cont=true}
@app.get("/good-async")
async def good_async():
    await asyncio.sleep(0.2)
    return {"ok": True}

@app.get("/bad-async")
async def bad_async():
    time.sleep(0.2)          # blocks the whole event loop
    return {"ok": True}

@app.get("/blocking-but-sync")
def blocking_but_sync():
    time.sleep(0.2)          # fine: runs in a worker thread
    return {"ok": True}

for path in ["/good-async", "/bad-async", "/blocking-but-sync"]:
    _, elapsed = asyncio.run(get_many([path] * 3))
    print(f"{path}: three requests took about 0.2s" if elapsed < 0.45 else f"{path}: three requests took about 0.6s")
```

### Run blocking code from an async endpoint

When a library only has a blocking API, move the call to a thread so the loop stays free.

```python {cont=true}
import anyio.to_thread

def legacy_blocking_call() -> str:
    time.sleep(0.2)
    return "done"

@app.get("/wrapped")
async def wrapped():
    result = await anyio.to_thread.run_sync(legacy_blocking_call)
    return {"result": result}

_, elapsed = asyncio.run(get_many(["/wrapped"] * 3))
print("wrapped, three requests overlap:", elapsed < 0.45)
```

### CPU-bound work needs processes

A thread does not speed up pure Python computation. A process pool runs it on another core. Keep the function at module level so it can be pickled.

```python {cont=true}
from concurrent.futures import ProcessPoolExecutor

def heavy(n: int) -> int:
    return sum(i * i for i in range(n))

if __name__ == "__main__":
    pool = ProcessPoolExecutor(max_workers=2)

    @app.get("/heavy/{n}")
    async def heavy_endpoint(n: int):
        loop = asyncio.get_running_loop()
        value = await loop.run_in_executor(pool, heavy, n)
        return {"value": value}

    (result,), _ = asyncio.run(get_many(["/heavy/1000"]))
    print(result)
    pool.shutdown()
```

```text {filename="Output"}
async def on the loop thread: True
def on a worker thread: True
/good-async: three requests took about 0.2s
/bad-async: three requests took about 0.6s
/blocking-but-sync: three requests took about 0.2s
wrapped, three requests overlap: True
{'value': 332833500}
```

### Read the results

- The `async def` endpoint ran on the event-loop thread, and the `def` endpoint ran on a different thread from the pool.
- Three overlapping waits finished in about 0.2 s for the well-behaved async endpoint and the sync endpoint, but took about 0.6 s with `time.sleep` inside `async def`. That is the cost of blocking the loop, three times here and hundreds of times under real load.
- Wrapping the blocking call with `anyio.to_thread.run_sync` fixed it without rewriting the library.
- The process pool kept the heavy loop off the request thread. In production size it to the CPU cores, or move such work to a queue and worker.

{{< part "ops" "Keeping the loop healthy" >}}

- **Thread pool size is a limit.** The default is 40 threads per worker. More concurrent blocking requests than that queue up. Raise it with `anyio.to_thread.current_default_thread_limiter().total_tokens = 100` in the lifespan only if the work is I/O waiting and you have the memory.
- **Find loop blocking in production.** Run with `PYTHONASYNCIODEBUG=1` or `asyncio` debug mode in staging: the loop logs "Executing ... took 0.5 seconds" for slow callbacks. Track the p99 latency of a trivial `/health` endpoint, because it rises when something blocks the loop.
- **Choose async libraries on purpose.** Use `httpx.AsyncClient` instead of `requests`, an async driver instead of a sync one, `aiofiles` or `anyio.Path` for big files. Mixed use gives the worst of both worlds.
- **Do not mix `def` and `async def` casually in dependencies.** A `def` dependency inside an `async def` endpoint costs a thread hop. A fast, pure function can be `async def` with no await, which runs inline and avoids the hop.
- **CPU work has no free lunch.** Multiple Uvicorn workers give parallelism across requests. For long computations use a job queue (Celery, ARQ, RQ) and return `202 Accepted` with a status URL.
- **Do not share state between threads without care.** A `def` endpoint may run in many threads at once. Mutating a shared list or dict needs a lock, or use thread-safe structures.
- **Hashing passwords is CPU work.** Do it in `def` endpoints or in `run_sync`, not inline in `async def`.

| Symptom | Likely cause | First action |
|---|---|---|
| All requests stall when one is slow | Blocking call in `async def` | Use `def`, or `run_sync` |
| Latency rises at about 40 concurrent requests | Thread pool exhausted | Reduce blocking time, or raise the limiter |
| `/health` slow while CPU is low | Loop blocked by sync I/O | Enable asyncio debug, find the callback |
| CPU at 100% on one core, others idle | CPU-bound code in one process | Add workers or a process pool |

{{< part "impact" "What you can do now" >}}

- Decide between `def` and `async def` from what an endpoint calls.
- Prove with a small test that a call blocks the loop.
- Run blocking code in threads and CPU code in processes without freezing other requests.
- Spot loop blocking in production from symptoms.

{{< callout type="exercise" title="Exercise: Fix the blocking endpoint" >}}
The endpoint below is wrong: `legacy_lookup` blocks for 0.2 seconds, and the endpoint is `async def`. Write a corrected version `GET /fixed` that returns the same result without blocking the loop, and a check that three concurrent requests to `/fixed` finish in less than 0.45 seconds while three to `/broken` take at least 0.55 seconds.

```python
def legacy_lookup() -> str:
    time.sleep(0.2)
    return "value"

@app.get("/broken")
async def broken():
    return {"value": legacy_lookup()}
```
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import asyncio
import time
import anyio.to_thread
import httpx
from fastapi import FastAPI

def legacy_lookup() -> str:
    time.sleep(0.2)
    return "value"

app = FastAPI()

@app.get("/broken")
async def broken():
    return {"value": legacy_lookup()}

@app.get("/fixed")
async def fixed():
    return {"value": await anyio.to_thread.run_sync(legacy_lookup)}

async def elapsed_for(path, count=3):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        started = time.perf_counter()
        responses = await asyncio.gather(*(client.get(path) for _ in range(count)))
        assert all(r.json() == {"value": "value"} for r in responses)
        return time.perf_counter() - started

assert asyncio.run(elapsed_for("/fixed")) < 0.45
assert asyncio.run(elapsed_for("/broken")) >= 0.55
```

</details>

{{< quiz id="fa9a" q="Where does a plain def endpoint run in FastAPI?" options="In a thread pool|On the event loop thread|In a new process" answer="0" explain="def endpoints run in a worker thread from a pool, so blocking calls do not freeze the event loop." >}}

{{< quiz id="fa9b" q="Which call inside an async def endpoint freezes the whole worker?" options="time.sleep(1)|await asyncio.sleep(1)|await client.get(url) with httpx.AsyncClient" answer="0" explain="time.sleep blocks the thread that runs the event loop. The awaited calls give the loop back while they wait." >}}

**Further reading**

- [FastAPI: Concurrency and async / await](https://fastapi.tiangolo.com/async/)
- [AnyIO: Working with threads](https://anyio.readthedocs.io/en/stable/threads.html)
- [Python: Developing with asyncio (debug mode)](https://docs.python.org/3/library/asyncio-dev.html)
- Matthew Fowler, *Python Concurrency with asyncio* (Manning, 2022).
- Luciano Ramalho, *Fluent Python*, 2nd edition (O'Reilly, 2022), the chapters on concurrency models and asyncio.
- David Beazley, "Understanding the Python GIL" (PyCon 2010 talk and slides).
