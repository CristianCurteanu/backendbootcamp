---
title: "Async Views and Background Jobs"
linkTitle: "Async Views and Background Jobs"
description: "Know what async views do in Flask, then move slow work to a reliable job queue: outbox, atomic claims, retries, dead letters and crash recovery."
weight: 3
---

{{< part "concept" "Flask is synchronous at heart" >}}

Flask is a **WSGI** framework, and WSGI is synchronous: a worker (a process or a thread) handles one request at a time, from the first byte to the last. Two consequences shape every design decision in this lesson.

**Async views.** Since Flask 2.0 you can write `async def` views (install `flask[async]`, which brings `asgiref`). Flask runs each call in an event loop **inside the worker thread** that handles the request, and waits for it to finish. Async therefore does **not** let one worker serve more requests at the same time. What it gives you is **concurrency inside one request**: `asyncio.gather` can call three downstream services in parallel, so the request takes as long as the slowest call and not the sum of all of them. If most of your work is waiting on many requests at once (websockets, long polling, thousands of idle connections), an ASGI framework (Quart, FastAPI) on an ASGI server is the right tool, because a threaded WSGI worker is occupied for the whole wait.

**Background work.** Anything slow, unreliable or not needed for the response should leave the request: sending e-mail, generating a PDF, calling a flaky partner API, resizing images. The tempting shortcut is `threading.Thread(target=...).start()` in the view. It loses the job when the process restarts or is killed at deploy time, it cannot be retried or observed, and it runs in a worker that the server may recycle. For anything that matters, use a **durable queue**: the job is written to storage before you answer, a **separate worker process** takes it, runs it, and records the outcome.

The design questions for a queue are the same whatever the tool (Celery with Redis or RabbitMQ, RQ, Dramatiq, a cloud queue, or a database table):

- **Atomic enqueue (the outbox pattern).** If the order is saved and then the process dies before the "send receipt" job is enqueued, the receipt is lost. If the job is enqueued and then the order insert fails, you send a receipt for nothing. Writing the job into a table **in the same database transaction** as the business change makes both happen or neither happen. A relay or worker then delivers it.
- **At-least-once delivery.** Workers crash, so a job may run twice. Handlers must be **idempotent** (safe to repeat), usually by checking a unique key or the current state.
- **Atomic claim.** Several workers must not take the same job. One statement that selects and marks a job (`UPDATE ... WHERE id = (SELECT ... LIMIT 1) RETURNING`, or `SELECT ... FOR UPDATE SKIP LOCKED` on PostgreSQL) does this.
- **Retries with backoff, then a dead-letter state.** Transient errors (a timeout) are retried with growing delays and jitter, and jobs that keep failing stop retrying and wait for a human, so a poison message cannot loop forever.
- **A visibility timeout.** A job claimed by a worker that then crashes would stay "running" forever. A deadline (`locked_until`) lets another worker reclaim it after a while.

```mermaid
flowchart LR
  V["view: one transaction"] --> O["order row + job row (outbox)"]
  O --> Q[("job table")]
  W1["worker 1"] -->|"atomic claim"| Q
  W2["worker 2"] -->|"atomic claim"| Q
  W1 --> R{"result"}
  R -->|"ok"| D["done"]
  R -->|"error, attempts left"| B["queued again, run_at = now + backoff"]
  R -->|"error, no attempts left"| X["dead letter"]
  Q -->|"locked_until passed"| W2
```

{{< part "code" "Concurrency inside a request, then a durable queue" >}}

### Async views run concurrent calls inside one request

Three simulated downstream calls take 0.2 seconds each. The async view gathers them and takes about 0.2 seconds in total, and the sync version takes about 0.6.

```python {output=auto}
import asyncio
import time

from flask import Flask

app = Flask(__name__)

async def downstream(name, delay=0.2):
    await asyncio.sleep(delay)
    return name

@app.get("/dashboard-async")
async def dashboard_async():
    parts = await asyncio.gather(downstream("profile"), downstream("orders"), downstream("recommendations"))
    return {"parts": parts}

@app.get("/dashboard-sync")
def dashboard_sync():
    parts = []
    for name in ("profile", "orders", "recommendations"):
        time.sleep(0.2)
        parts.append(name)
    return {"parts": parts}

client = app.test_client()
for path in ("/dashboard-async", "/dashboard-sync"):
    started = time.perf_counter()
    response = client.get(path)
    elapsed = time.perf_counter() - started
    print(path, response.get_json(), "| about 0.2s:" , elapsed < 0.4, "| about 0.6s:", elapsed >= 0.55)
```

### The queue tables and an atomic enqueue

`Job` is the outbox. `place_order` writes the order and the job in **one transaction**, so a failure rolls both back. The database is a SQLite file so that worker threads can share it.

```python {cont=true}
import json
import tempfile
import threading
from pathlib import Path

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

class Order(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str]

class Job(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]
    payload: Mapped[str]
    status: Mapped[str] = mapped_column(default="queued", index=True)      # queued, running, done, dead
    attempts: Mapped[int] = mapped_column(default=0)
    run_at: Mapped[float] = mapped_column(default=0.0)
    locked_until: Mapped[float] = mapped_column(default=0.0)
    last_error: Mapped[str | None]

queue_app = Flask("queue")
queue_app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + str(Path(tempfile.mkdtemp()) / "jobs.db")
queue_app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"connect_args": {"timeout": 20}}
db.init_app(queue_app)

def enqueue(kind, payload, run_at=0.0):
    db.session.add(Job(kind=kind, payload=json.dumps(payload), run_at=run_at))

def place_order(email, fail=False):
    order = Order(email=email)
    db.session.add(order)
    db.session.flush()
    enqueue("send_receipt", {"order_id": order.id, "email": email})
    if fail:
        raise RuntimeError("payment declined after the job was added")
    db.session.commit()

with queue_app.app_context():
    db.create_all()
    place_order("ada@example.com")
    try:
        place_order("grace@example.com", fail=True)
    except RuntimeError:
        db.session.rollback()
    print("orders:", db.session.scalar(select(db.func.count()).select_from(Order)), "| jobs:", db.session.scalar(select(db.func.count()).select_from(Job)))
```

### Atomic claim, retries, dead letters

`claim` is a single `UPDATE ... RETURNING`: it picks one due job (queued, or running with an expired lock) and locks it. `run_job` calls the handler and records the outcome: done, queued again with exponential backoff, or dead after `MAX_ATTEMPTS`. The clock is injected so the example controls time.

```python {cont=true}
MAX_ATTEMPTS = 3
LOCK_SECONDS = 30
clock = [1000.0]
HANDLERS = {}
processed = []

def claim(worker):
    now = clock[0]
    due = select(Job.id).where(((Job.status == "queued") & (Job.run_at <= now)) | ((Job.status == "running") & (Job.locked_until < now))).order_by(Job.id).limit(1).scalar_subquery()
    row = db.session.execute(update(Job).where(Job.id == due).values(status="running", locked_until=now + LOCK_SECONDS, attempts=Job.attempts + 1).returning(Job.id, Job.kind, Job.payload, Job.attempts)).first()
    db.session.commit()
    return row

def run_job(row, worker):
    job_id, kind, payload, attempts = row
    try:
        HANDLERS[kind](json.loads(payload), worker)
        outcome = dict(status="done", last_error=None)
    except Exception as error:
        if attempts >= MAX_ATTEMPTS:
            outcome = dict(status="dead", last_error=repr(error))
        else:
            outcome = dict(status="queued", run_at=clock[0] + 2 ** attempts, last_error=repr(error))
    db.session.execute(update(Job).where(Job.id == job_id).values(**outcome))
    db.session.commit()
    return outcome["status"]

attempts_seen = {}

def send_receipt(payload, worker):
    key = payload["order_id"]
    attempts_seen[key] = attempts_seen.get(key, 0) + 1
    if payload.get("flaky") and attempts_seen[key] < 3:
        raise TimeoutError("mail server timeout")
    if payload.get("poison"):
        raise ValueError("invalid address")
    processed.append((payload["order_id"], worker))

HANDLERS["send_receipt"] = send_receipt

with queue_app.app_context():
    enqueue("send_receipt", {"order_id": 100, "flaky": True})
    enqueue("send_receipt", {"order_id": 200, "poison": True})
    db.session.commit()
    log = []
    while db.session.scalar(select(db.func.count()).select_from(Job).where(Job.status.in_(["queued", "running"]))):
        row = claim("w1")
        if row is None:
            clock[0] += 1                                   # nothing is due yet: let time pass
            continue
        log.append((row.id, row.attempts, run_job(row, "w1")))
    print(log)
    print({j.id: (j.status, j.attempts, j.last_error) for j in db.session.scalars(select(Job).order_by(Job.id))})
```

### Several workers, no duplicates

Four threads drain 40 more jobs concurrently. Each job is processed exactly once, because the claim is one atomic statement. Each thread uses its own app context and therefore its own session.

```python {cont=true}
with queue_app.app_context():
    for n in range(300, 340):
        enqueue("send_receipt", {"order_id": n})
    db.session.commit()
processed.clear()

def worker_loop(name):
    with queue_app.app_context():
        while (row := claim(name)) is not None:
            run_job(row, name)

threads = [threading.Thread(target=worker_loop, args=(f"w{i}",)) for i in range(4)]
for t in threads: t.start()
for t in threads: t.join()
ids = [order_id for order_id, _ in processed]
print("processed:", len(ids), "| unique:", len(set(ids)), "| workers used:", len({w for _, w in processed}) > 1)
```

### A worker that crashes

A job is claimed and its worker disappears, so the job stays `running`. After the visibility timeout another worker reclaims it, and the attempt counter shows it ran again. The handler is idempotent, so a repeated run is harmless.

```python {cont=true}
with queue_app.app_context():
    enqueue("send_receipt", {"order_id": 500})
    db.session.commit()
    crashed = claim("crashing-worker")                      # claimed, then the process dies: nothing is recorded
    print("nobody can claim it yet:", claim("w2") is None)
    clock[0] += LOCK_SECONDS + 1
    again = claim("w2")
    print("reclaimed after the timeout:", again.id == crashed.id, "| attempts:", again.attempts, "|", run_job(again, "w2"))
    print("job statuses:", {s: n for s, n in db.session.execute(select(Job.status, db.func.count()).group_by(Job.status)).all()})
```

```text {filename="Output"}
/dashboard-async {'parts': ['profile', 'orders', 'recommendations']} | about 0.2s: True | about 0.6s: False
/dashboard-sync {'parts': ['profile', 'orders', 'recommendations']} | about 0.2s: False | about 0.6s: True
orders: 1 | jobs: 1
[(1, 1, 'done'), (2, 1, 'queued'), (3, 1, 'queued'), (2, 2, 'queued'), (3, 2, 'queued'), (2, 3, 'done'), (3, 3, 'dead')]
{1: ('done', 1, None), 2: ('done', 3, None), 3: ('dead', 3, "ValueError('invalid address')")}
processed: 40 | unique: 40 | workers used: False
nobody can claim it yet: True
reclaimed after the timeout: True | attempts: 2 | done
job statuses: {'dead': 1, 'done': 43}
```

### Read the results

- The async view took roughly 0.2 seconds for three 0.2-second calls, because `gather` ran them concurrently, and the sync version took about 0.6. The speed-up is **inside** one request. The worker thread was still occupied for the whole request, so async did not increase how many requests it could handle at once.
- The failed order left **no order and no job**: the outbox write was part of the transaction that rolled back. The successful order left exactly one job.
- The flaky job failed twice with a backoff of 2 and 4 seconds and succeeded on the third attempt. The poison job retried the same number of times and was marked `dead` with its last error kept for a human. The log shows each attempt and its outcome.
- Four threads processed 40 jobs with no duplicate and no loss, and more than one worker took part.
- The crashed job was invisible to others until its lock expired, and was then reclaimed with `attempts` increased. After that the queue was empty, with every job done or dead.

{{< part "ops" "Running background work" >}}

- **Use a proven queue for real workloads.** Celery, RQ, Dramatiq or a managed queue add scheduling, rate limits, priorities, result storage and monitoring. A database queue like the one above is a good fit for modest volume, and the outbox idea applies to all of them.
- **Run workers as separate processes** with their own scaling, memory limits and graceful shutdown (finish the current job on `SIGTERM`, then exit). Deploy them from the same image as the web app, with the same configuration and migrations.
- **Make every handler idempotent.** Use the job id or a business key as an idempotency key when calling partners, check state before acting ("receipt already sent?"), and keep side effects after the commit that they depend on.
- **Bound retries and alert.** Cap attempts, use exponential backoff with jitter, move poison messages to a dead-letter state, and alert on queue depth, oldest job age and the dead-letter count. A growing oldest-age metric is the earliest sign that workers are stuck.
- **Set timeouts everywhere.** A job without a timeout can hold a worker forever. Set client timeouts for outbound calls, a hard time limit per job, and a visibility timeout longer than the longest legitimate run.
- **Keep payloads small and versioned.** Store ids, not whole objects, so the worker reads the current state, and keep the payload format backward compatible while old jobs may still be in the queue.
- **Prefer async inside a request only for parallel I/O.** Do not use async views as a way to serve more users: scale workers or move to ASGI. Never block the event loop inside an `async def` view with `time.sleep` or a synchronous HTTP client, and do not share an event loop between requests.
- **Clean up.** Delete or archive finished jobs after a retention period, and index the columns the claim query uses (`status`, `run_at`).

| Symptom | Likely cause | First action |
|---|---|---|
| Jobs vanish after a deploy | Work ran in threads of the web process | Move to a durable queue and a separate worker |
| Duplicate side effects | At-least-once delivery with a non-idempotent handler | Add idempotency keys and state checks |
| Queue grows and nothing runs | Workers crashed, or a long job holds locks | Check worker logs, the oldest job age, and the visibility timeout |
| One bad message blocks progress | Infinite retries on a poison job | Limit attempts, add a dead-letter state |
| Async view does not increase throughput | Async runs in a WSGI worker thread | Scale workers, or move to an ASGI framework |

{{< part "impact" "What you can do now" >}}

- Use async views for parallel I/O inside a request, and know why they do not raise worker capacity.
- Enqueue work atomically with the business change, and process it with at-least-once, idempotent workers.
- Design retries, dead letters and crash recovery, and monitor queue health.

{{< callout type="exercise" title="Exercise: A retrying task runner" >}}
Write a function `run_with_retries(task, max_attempts, sleep)` that calls `task(attempt)` (attempt starts at 1) and returns `(result, attempts_used)`. When the task raises `TimeoutError`, it must call `sleep(delay)` with the delays `1, 2, 4, ...` (doubling) and try again, up to `max_attempts` attempts, and then re-raise the last error. Other exceptions must not be retried. Check with a task that fails twice and then succeeds (delays `[1, 2]`, three attempts), a task that always times out with `max_attempts=3` (the error is raised and the delays are `[1, 2]`), and a task that raises `ValueError` (no sleep, one attempt).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def run_with_retries(task, max_attempts, sleep):
    delay = 1
    for attempt in range(1, max_attempts + 1):
        try:
            return task(attempt), attempt
        except TimeoutError:
            if attempt == max_attempts:
                raise
            sleep(delay)
            delay *= 2

delays = []
assert run_with_retries(lambda a: "ok" if a == 3 else (_ for _ in ()).throw(TimeoutError()), 5, delays.append) == ("ok", 3)
assert delays == [1, 2]

delays = []
try:
    run_with_retries(lambda a: (_ for _ in ()).throw(TimeoutError()), 3, delays.append)
except TimeoutError:
    assert delays == [1, 2]
else:
    raise AssertionError("expected TimeoutError")

delays, calls = [], []
def bad(attempt):
    calls.append(attempt)
    raise ValueError("not retried")
try:
    run_with_retries(bad, 3, delays.append)
except ValueError:
    assert delays == [] and calls == [1]
else:
    raise AssertionError("expected ValueError")
```

</details>

{{< quiz id="fl63a" q="What does an async view buy you in a Flask app on a WSGI server?" options="Parallel I/O inside one request, not more simultaneous requests per worker|Twice the requests per worker|Nothing, async views are not allowed" answer="0" explain="Flask runs the coroutine in the worker thread and waits for it, so the worker is still busy for the whole request. gather can still shorten that request." >}}

{{< quiz id="fl63b" q="Why write the job row in the same transaction as the business change?" options="So both happen or neither happens|It makes jobs run faster|Queues require a database" answer="0" explain="Otherwise a crash between the two writes loses the job, or creates a job for a change that never committed." >}}

**Further reading**

- [Flask documentation: Using async and await](https://flask.palletsprojects.com/en/stable/async-await/)
- [Celery documentation: Tasks and best practices](https://docs.celeryq.dev/en/stable/userguide/tasks.html) and [RQ documentation](https://python-rq.org/)
- [PostgreSQL documentation: SELECT FOR UPDATE SKIP LOCKED](https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE)
- [Microservices.io: Transactional outbox](https://microservices.io/patterns/data/transactional-outbox.html) by Chris Richardson.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapters on stream processing and the trouble with distributed systems.
- Gregor Hohpe and Bobby Woolf, *Enterprise Integration Patterns* (Addison-Wesley, 2003), on guaranteed delivery and idempotent receiver.
- Marc Brooker, ["Timeouts, retries, and backoff with jitter"](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/), Amazon Builders' Library.
