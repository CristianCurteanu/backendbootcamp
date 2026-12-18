---
title: "Tasks and Background Work"
linkTitle: "Tasks and Background Work"
description: "Move slow, unreliable work out of the request: Django's task API, queue semantics, retries with backoff, dead letters, visibility timeouts and idempotency."
weight: 4
---

{{< part "concept" "A request should do the minimum and promise the rest" >}}

Some work does not belong in a web request: sending email, generating a PDF, resizing images, calling a slow partner API, recomputing a report. If the view does it inline, the user waits, a slow dependency ties up a worker, and a failure becomes a 500 for something the user did not need an answer for. The usual design is: the view **records the intent and returns quickly** (often with `202 Accepted`), and a **worker process** picks up the job later.

Django 6.0 added a built-in **tasks framework** (`django.tasks`). It standardizes the *API*: you decorate a function with `@task`, call `.enqueue(...)` with serializable arguments, and get a `TaskResult` with an id, a status (`READY`, `RUNNING`, `FAILED`, `SUCCESSFUL`), the attempts, the errors and the return value. The framework ships with two backends for development and tests (`ImmediateBackend`, which runs the task right away in the current process, and `DummyBackend`, which only stores the result). Running tasks in the background in production needs a **backend** that talks to a queue and a worker that executes it. That backend can be one of the established systems (Celery, RQ, Huey) behind the same API, or a database queue, and the choice is a deployment decision, not an application one.

Whatever the system, the same **queue semantics** apply, and they are what you must design for:

- **At-least-once delivery.** A job is retried if the worker dies, times out or raises. That means **a job can run more than once**, so handlers must be **idempotent**: running twice has the same effect as once (use a unique key such as the order id, a processed-ids table, or a natural upsert).
- **Retries with backoff.** Transient failures (a timeout, a 503) deserve another try, after a growing delay (exponential backoff, with jitter), up to a limit. Permanent failures (a validation error) should not be retried at all.
- **Dead letters.** After the last attempt the job moves to a dead state that people can inspect and replay, and that triggers an alert.
- **A visibility timeout** (a lease). A worker claims a job for a limited time. If it crashes, the lease expires and another worker takes the job, so nothing is stuck forever.
- **Enqueue after the commit.** Enqueue inside `transaction.on_commit`, or use an outbox, so the worker never sees an id that is not yet committed and never runs for data that was rolled back.

Also remember what a task is **not**: a good place for work that must happen before you respond. It is not a transaction either. Between the enqueue and the execution the world changes, so the task should load fresh data by id instead of trusting serialized objects.

```mermaid
flowchart LR
  V["View: save + on_commit(enqueue)"] --> Q[("Queue: queued / running / done / dead")]
  W["Worker: claim with lease"] --> Q
  W --> H["Handler (idempotent)"]
  H -->|"success"| D["done"]
  H -->|"error, attempts left"| R["requeue with backoff"]
  H -->|"error, no attempts left"| X["dead letter + alert"]
```

{{< part "code" "The task API and a queue you can inspect" >}}

### Define and enqueue a task

A task is a module-level function. `enqueue` validates that the arguments can be serialized and returns a result. The dummy backend stores it without running, which is how you test enqueueing. Enqueue inside `on_commit`, so that the task exists only for committed data.

```python {output=auto}
import django
from django.conf import settings

settings.configure(
    SECRET_KEY="demo", USE_TZ=True, INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    TASKS={"default": {"BACKEND": "django.tasks.backends.dummy.DummyBackend"}},
)
django.setup()

from django.db import connection, models, transaction
from django.tasks import default_task_backend, task

@task()
def send_receipt(order_id):
    return f"receipt for {order_id}"

class Order(models.Model):
    customer = models.CharField(max_length=40)

    class Meta:
        app_label = "shop"

with connection.schema_editor() as editor:
    editor.create_model(Order)

def place_order(customer, fail=False):
    with transaction.atomic():
        order = Order.objects.create(customer=customer)
        transaction.on_commit(lambda: send_receipt.enqueue(order.pk))      # only for committed orders
        if fail:
            raise RuntimeError("payment failed")
    return order

place_order("ada")
try:
    place_order("grace", fail=True)
except RuntimeError:
    pass
results = default_task_backend.results
print(len(results), results[0].status.name, results[0].args, Order.objects.count())
```

### Run a task immediately, and capture its failure

The immediate backend executes the function in place. It stores the return value, and an exception becomes a `FAILED` result with the error recorded instead of propagating into the caller. Use it in tests, where you want deterministic runs.

```python {cont=true}
from django.test import override_settings

@task()
def divide(a, b):
    return a / b

with override_settings(TASKS={"default": {"BACKEND": "django.tasks.backends.immediate.ImmediateBackend"}}):
    ok = divide.enqueue(10, 4)
    broken = divide.enqueue(1, 0)
print(ok.status.name, ok.return_value, "|", broken.status.name, broken.errors[0].exception_class_path)
```

### A database queue with leases, retries and dead letters

To see the semantics, the example builds a small queue in one table. A worker claims a job with a lease, runs it, and either completes it, requeues it with exponential backoff, or marks it dead. The clock is a parameter, so the example runs without waiting.

```python {cont=true}
from datetime import datetime, timedelta, timezone as tz
from django.db.models import Q

class Job(models.Model):
    name = models.CharField(max_length=40)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=10, default="queued")          # queued, running, done, dead
    run_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    locked_until = models.DateTimeField(null=True)
    last_error = models.TextField(blank=True)

    class Meta:
        app_label = "shop"

with connection.schema_editor() as editor:
    editor.create_model(Job)

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=tz.utc)
HANDLERS: dict = {}
LEASE, BACKOFF = timedelta(seconds=30), timedelta(seconds=10)

def enqueue(name, payload, now, max_attempts=3):
    return Job.objects.create(name=name, payload=payload, run_at=now, max_attempts=max_attempts)

def claim(now):
    with transaction.atomic():
        job = (Job.objects.select_for_update()                          # PostgreSQL: add skip_locked=True for many workers
               .filter(Q(status="queued", run_at__lte=now) | Q(status="running", locked_until__lt=now))
               .order_by("run_at", "id").first())
        if job is None:
            return None
        job.status, job.attempts, job.locked_until = "running", job.attempts + 1, now + LEASE
        job.save()
        return job

def run_one(now):
    job = claim(now)
    if job is None:
        return "idle"
    try:
        HANDLERS[job.name](job.payload)
    except Exception as error:
        job.last_error = f"{type(error).__name__}: {error}"
        if job.attempts >= job.max_attempts:
            job.status = "dead"
        else:
            job.status, job.run_at = "queued", now + BACKOFF * 2 ** (job.attempts - 1)       # 10s, 20s, 40s ...
        job.save()
        return f"{job.name}: {job.status}"
    job.status = "done"
    job.save()
    return f"{job.name}: done"

flaky_calls = []

def flaky(payload):
    flaky_calls.append(1)
    if len(flaky_calls) < 3:
        raise TimeoutError("partner API timed out")

HANDLERS["flaky"] = flaky
job = enqueue("flaky", {}, T0)
for seconds in (0, 5, 10, 30, 31):
    print(f"t+{seconds:>2}s", run_one(T0 + timedelta(seconds=seconds)), "| attempts", Job.objects.get(pk=job.pk).attempts)
```

### Permanent failures end in the dead-letter state

A handler that always fails is retried up to the limit, and then it is marked dead, with the last error kept for people to read.

```python {cont=true}
def always_fails(payload):
    raise ValueError("bad payload: missing address")

HANDLERS["always_fails"] = always_fails
doomed = enqueue("always_fails", {}, T0, max_attempts=2)
now = T0 + timedelta(minutes=5)
print(run_one(now), run_one(now + timedelta(seconds=10)), run_one(now + timedelta(minutes=10)))
doomed.refresh_from_db()
print(doomed.status, doomed.attempts, doomed.last_error)
```

### A crashed worker does not lose the job

The first worker claims the job and dies before finishing. While its lease is valid nobody else takes the job, and after the lease expires another worker reclaims it.

```python {cont=true}
HANDLERS["report"] = lambda payload: None
lost = enqueue("report", {}, T0 + timedelta(hours=1))
crashed_claim = claim(T0 + timedelta(hours=1))                     # a worker claims it, then the process dies
print("claimed by the first worker, attempt", crashed_claim.attempts)
print("during the lease:", run_one(T0 + timedelta(hours=1, seconds=10)))
print("after the lease:", run_one(T0 + timedelta(hours=1, seconds=31)), "| attempts", Job.objects.get(pk=lost.pk).attempts)
```

### Idempotent handlers

Because a job can run twice, the handler records what it already did. Here a unique key (the order id) decides whether the effect is applied again.

```python {cont=true}
sent_receipts: list[int] = []
already_sent: set[int] = set()

def send_receipt_once(payload):
    order_id = payload["order_id"]
    if order_id in already_sent:
        return                                   # the duplicate delivery does nothing
    already_sent.add(order_id)                   # in a database this is a unique constraint
    sent_receipts.append(order_id)

HANDLERS["receipt"] = send_receipt_once
for _ in range(2):                               # the same job delivered twice
    enqueue("receipt", {"order_id": 42}, T0 + timedelta(hours=2))
print([run_one(T0 + timedelta(hours=2)) for _ in range(3)], sent_receipts)
```

```text {filename="Output"}
1 READY [1] 1
SUCCESSFUL 2.5 | FAILED builtins.ZeroDivisionError
t+ 0s flaky: queued | attempts 1
t+ 5s idle | attempts 1
t+10s flaky: queued | attempts 2
t+30s flaky: done | attempts 3
t+31s idle | attempts 3
always_fails: queued always_fails: dead idle
dead 2 ValueError: bad payload: missing address
claimed by the first worker, attempt 1
during the lease: idle
after the lease: report: done | attempts 2
['receipt: done', 'receipt: done', 'idle'] [42]
```

### Read the results

- Only the committed order produced a task: one stored result with the status `READY` and the order id as the argument. The order that rolled back enqueued nothing.
- The immediate backend ran `divide` and returned `2.5`, and it captured the `ZeroDivisionError` as a `FAILED` result.
- The flaky job failed twice with growing delays (a retry at 10 seconds and then at 30), and the third attempt succeeded. Polling before the backoff expired returned `idle`.
- The permanent failure was tried twice and then marked `dead`, with the error text saved.
- During the lease the second worker saw nothing to do, and after the lease it took the job as attempt 2.
- Two deliveries of the same receipt job produced one receipt.

{{< part "ops" "Operating background work" >}}

- **Pick a production backend deliberately.** Celery (with Redis or RabbitMQ), RQ, Huey or a database-backed queue all work. Consider what you already operate, the volume, the need for scheduling and priorities, and visibility into failures. Wrap the choice behind Django's task API so that application code stays the same.
- **Pass ids, not objects.** Serialize small, stable arguments. The task loads the row, checks that it is still relevant (it may be cancelled, already processed or deleted) and acts on current data.
- **Make every handler idempotent.** Use unique keys, upserts or a processed table. Assume retries, duplicates and out-of-order execution.
- **Separate retryable from permanent errors.** Retry timeouts, 429s and 5xx with exponential backoff and jitter. Fail fast on 4xx validation errors. Cap attempts, and respect `Retry-After`.
- **Set timeouts everywhere.** A worker needs a hard time limit per task and timeouts on every outgoing call. The lease must be longer than the longest normal run, or the job runs twice at the same time.
- **Watch the queues.** Alert on the age of the oldest job, queue depth, failure rate and the dead-letter count. A growing queue with idle workers means a stuck lease or a broken scheduler. A growing queue with busy workers means you need more capacity.
- **Isolate queues by class of work.** Put slow bulk jobs (exports) and urgent small jobs (password reset emails) in separate queues with separate workers, so one cannot starve the other.
- **Deploy workers like the web app.** Same code and settings, graceful shutdown on `SIGTERM` (finish or release the current job), and a release process that handles old jobs with a new code version (keep task signatures compatible, as with APIs).
- **Schedule with care.** Periodic jobs (nightly reports) need a single scheduler, or a lock, so that two schedulers do not enqueue the same job twice. Make them idempotent for the same period.
- **Never put secrets or personal data in payloads** unless the queue is secured and retention is controlled. Payloads end up in logs and dashboards.

| Symptom | Likely cause | First action |
|---|---|---|
| Task runs for data that was rolled back | Enqueued inside the transaction | Enqueue in `on_commit`, or use an outbox |
| The same email is sent twice | At-least-once delivery, non-idempotent handler | Add a unique key or a processed table |
| Jobs stuck in `running` | Worker crashed and there is no lease expiry | Use a visibility timeout and reclaim logic |
| Queue grows during an outage of a partner | Retries without backoff, or an unlimited retry count | Exponential backoff with jitter, caps, a dead-letter queue and alerts |

{{< part "impact" "What you can do now" >}}

- Use Django's task API and enqueue after the commit.
- Explain at-least-once delivery, leases, retries with backoff and dead letters, and implement them.
- Write idempotent handlers and test failure paths with a controlled clock.
- Choose and operate a background worker setup with the right monitoring.

{{< callout type="exercise" title="Exercise: Backoff with jitter and a cap" >}}
Write a function `retry_delay(attempt, base=10, cap=300, rng=None)` that returns the delay in seconds before the next try as `min(cap, base * 2 ** (attempt - 1))`, multiplied by a random factor between 0.5 and 1.0 (the "equal jitter" idea), using the `random.Random` instance that is passed in, so that tests can seed it. Check with `random.Random(7)` that delays for attempts 1 to 8 never exceed the cap, are never below half of the uncapped step (or half of the cap), and that two generators with the same seed give identical sequences.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import random

def retry_delay(attempt, base=10, cap=300, rng=None):
    rng = rng or random.Random()
    step = min(cap, base * 2 ** (attempt - 1))
    return step * rng.uniform(0.5, 1.0)

first = [retry_delay(n, rng=random.Random(7)) for n in range(1, 9)]
rng = random.Random(7)
delays = [retry_delay(n, rng=rng) for n in range(1, 9)]
assert all(delay <= 300 for delay in delays)
for attempt, delay in enumerate(delays, start=1):
    step = min(300, 10 * 2 ** (attempt - 1))
    assert step * 0.5 <= delay <= step
rng_a, rng_b = random.Random(7), random.Random(7)
assert [retry_delay(n, rng=rng_a) for n in range(1, 9)] == [retry_delay(n, rng=rng_b) for n in range(1, 9)]
assert delays[-1] > delays[0]
```

</details>

{{< quiz id="dj54a" q="Why must task handlers be idempotent?" options="Queues deliver at least once, so a job can run more than once|Django runs every task twice|Idempotent code runs faster" answer="0" explain="Retries after crashes, timeouts and lease expiry mean duplicates are normal. Running the handler twice must have the same effect as once." >}}

{{< quiz id="dj54b" q="What is a visibility timeout (lease) for?" options="Letting another worker reclaim a job if the first one crashed|Hiding failed jobs from the dashboard|Limiting how many jobs a user may create" answer="0" explain="A worker claims a job for a limited time. If it dies, the lease expires and the job becomes available again, so nothing is stuck." >}}

**Further reading**

- [Django documentation: Tasks](https://docs.djangoproject.com/en/stable/topics/tasks/)
- [Celery documentation: Tasks and retries](https://docs.celeryq.dev/en/stable/userguide/tasks.html) and [RQ documentation](https://python-rq.org/)
- [AWS Builders' Library: Timeouts, retries and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on stream processing and exactly-once semantics.
- Michael T. Nygard, *Release It!*, 2nd edition (Pragmatic Bookshelf, 2018), the stability patterns.
- Harry Percival and Bob Gregory, *Architecture Patterns with Python* (O'Reilly, 2020).
