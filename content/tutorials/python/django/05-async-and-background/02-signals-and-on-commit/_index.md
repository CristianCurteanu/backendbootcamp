---
title: "Signals and on_commit"
linkTitle: "Signals and on_commit"
description: "Use signals sparingly, run side effects only after a commit, isolate failing receivers, and build a transactional outbox for reliable at-least-once events."
weight: 2
---

{{< part "concept" "A side effect must follow the data, not precede it" >}}

When an order is saved, something else usually has to happen: send a confirmation email, update a search index, tell another service. Two design questions follow. **Where does the trigger live?** And **what happens if the data change fails or is rolled back, or if the side effect fails?**

**Signals** are Django's publish and subscribe mechanism. A model emits `pre_save`, `post_save`, `pre_delete`, `post_delete` and `m2m_changed`, you can define your own `Signal`, and any number of **receivers** react. They decouple the sender from the receivers, which is useful for reusable apps that must react to events in models they do not own (the `auth` app creating a profile for a user, for example). In application code they have a cost: the behavior is **invisible at the call site**. Someone reading `order.save()` cannot see that an email and three cache invalidations follow. Receivers also run synchronously inside the request, in no guaranteed order, and **bulk operations** (`bulk_create`, `queryset.update()`, `delete()` on a queryset with fast paths) skip some or all signals. For logic that belongs to your own domain, an explicit function call (`orders.place(order)`) is easier to read, test and debug. Reserve signals for decoupling across app boundaries.

The second question is more important. **A transaction can roll back.** If the receiver sends the email inside the transaction and the commit later fails, the customer has a confirmation for an order that does not exist. The cure is `transaction.on_commit(callback)`, which runs the callback only after a successful commit. It is not magic: the process can die between the commit and the callback, and the side effect is then lost, and a callback that raises after the commit cannot undo the data.

When an event must **not be lost**, use the **transactional outbox** pattern. In the same transaction as the change, insert a row into an `Outbox` table that describes the event. A separate relay process reads unpublished rows, publishes them to the broker or calls the other service, and marks them as published. Either both the order and the event exist, or neither does. Delivery is **at-least-once**: if the relay crashes after publishing and before marking, the event is published again, so consumers must be **idempotent** (deduplicate by event id).

```mermaid
sequenceDiagram
  participant V as View
  participant DB as Database
  participant R as Relay worker
  participant B as Broker / other service
  V->>DB: BEGIN: insert order + insert outbox row: COMMIT
  R->>DB: SELECT unpublished outbox rows
  R->>B: publish event (with event id)
  R->>DB: mark published
  Note over R,B: crash before "mark" means the event is published again
```

{{< part "code" "From receivers to an outbox" >}}

### A receiver and what it does not see

The receiver records an email in a list that stands for a mail server. It runs on `save()`, but not for `bulk_create` or `update()`.

```python {output=auto}
import django
from django.conf import settings

settings.configure(
    SECRET_KEY="demo", USE_TZ=True, INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import connection, models, transaction
from django.db.models.signals import post_save
from django.dispatch import Signal, receiver

class Order(models.Model):
    customer = models.CharField(max_length=40)
    status = models.CharField(max_length=10, default="new")

    class Meta:
        app_label = "shop"

class Outbox(models.Model):
    topic = models.CharField(max_length=40)
    payload = models.JSONField()
    published_at = models.DateTimeField(null=True)

    class Meta:
        app_label = "shop"

with connection.schema_editor() as editor:
    editor.create_model(Order)
    editor.create_model(Outbox)

mailbox: list[str] = []

@receiver(post_save, sender=Order, dispatch_uid="order_confirmation_email")     # dispatch_uid prevents double registration
def send_confirmation(sender, instance, created, **kwargs):
    if created:
        mailbox.append(f"confirmation for order {instance.pk} to {instance.customer}")

Order.objects.create(customer="ada")
Order.objects.bulk_create([Order(customer="grace")])
Order.objects.filter(customer="ada").update(status="paid")
print(mailbox, Order.objects.count())
```

### The rollback problem

The email is sent inside the transaction. The transaction then rolls back, so the order does not exist, but the customer already has a confirmation.

```python {cont=true}
mailbox.clear()
try:
    with transaction.atomic():
        Order.objects.create(customer="linus")
        raise RuntimeError("payment failed, the transaction rolls back")
except RuntimeError:
    pass
print("orders named linus:", Order.objects.filter(customer="linus").count(), "| emails sent:", mailbox)
```

### Run side effects after the commit

Moving the side effect to `on_commit` fixes the ordering: after a rollback nothing is sent. This receiver replaces the first one.

```python {cont=true}
post_save.disconnect(dispatch_uid="order_confirmation_email", sender=Order)

@receiver(post_save, sender=Order, dispatch_uid="order_confirmation_after_commit")
def send_after_commit(sender, instance, created, **kwargs):
    if created:
        transaction.on_commit(lambda: mailbox.append(f"confirmation for order {instance.pk}"))

mailbox.clear()
try:
    with transaction.atomic():
        Order.objects.create(customer="rolled back")
        raise RuntimeError("fails")
except RuntimeError:
    pass
with transaction.atomic():
    kept = Order.objects.create(customer="committed")
print(mailbox, "| order", kept.pk, "saved")
```

### Custom signals and failing receivers

`send()` stops at the first exception, so one broken receiver blocks the rest. `send_robust()` calls all of them and returns the errors, so the caller can log them.

```python {cont=true}
order_shipped = Signal()
log: list[str] = []

@receiver(order_shipped)
def notify_customer(sender, order_id, **kwargs):
    log.append(f"notified about {order_id}")

@receiver(order_shipped)
def broken_index_update(sender, order_id, **kwargs):
    raise ConnectionError("search index is down")

@receiver(order_shipped)
def update_stats(sender, order_id, **kwargs):
    log.append(f"stats for {order_id}")

try:
    order_shipped.send(sender=Order, order_id=1)
except ConnectionError as error:
    print("send() raised:", error, "|", log)
log.clear()
results = order_shipped.send_robust(sender=Order, order_id=2)
print(log, [type(result).__name__ for _, result in results])
```

### A transactional outbox

The order and its event are written in one transaction. A relay publishes the pending rows and marks them. The first attempt fails after the broker accepted the message but before the row was marked, so the next run publishes it again, and the consumer drops the duplicate by event id.

```python {cont=true}
from django.utils import timezone

def place_order(customer):
    with transaction.atomic():
        order = Order.objects.create(customer=customer)
        Outbox.objects.create(topic="order.placed", payload={"order_id": order.pk, "customer": customer})
    return order

broker: list[tuple[int, dict]] = []

def publish_pending(crash_after_publish=False):
    published = 0
    for event in Outbox.objects.filter(published_at__isnull=True).order_by("pk"):    # on PostgreSQL: select_for_update(skip_locked=True)
        broker.append((event.pk, event.payload))                                    # the event id travels with the message
        if crash_after_publish:
            raise RuntimeError("relay crashed before marking the event")
        Outbox.objects.filter(pk=event.pk).update(published_at=timezone.now())
        published += 1
    return published

def failing_checkout():
    try:
        with transaction.atomic():
            Order.objects.create(customer="never saved")
            Outbox.objects.create(topic="order.placed", payload={})
            raise RuntimeError("rollback")
    except RuntimeError:
        pass

Outbox.objects.all().delete()
place_order("ada")
failing_checkout()
print("pending events:", Outbox.objects.filter(published_at__isnull=True).count())
try:
    publish_pending(crash_after_publish=True)
except RuntimeError as error:
    print(error)
print("retry published:", publish_pending(), "| broker received:", [event_id for event_id, _ in broker])

seen: set[int] = set()
handled = []
for event_id, payload in broker:
    if event_id in seen:
        continue                                     # idempotent consumer: drop the duplicate
    seen.add(event_id)
    handled.append(payload["customer"])
print("handled once:", handled)
```

### Test on_commit callbacks

Django's `TestCase` wraps each test in a transaction that is rolled back, so `on_commit` callbacks never run unless you ask for them. `captureOnCommitCallbacks(execute=True)` runs them at the end of the block.

```python {cont=true}
import unittest
from django.test import TestCase

class AfterCommitTests(TestCase):
    def test_email_is_sent_after_commit(self):
        mailbox.clear()
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            Order.objects.create(customer="tested")
        self.assertEqual(len(callbacks), 1)
        self.assertEqual(len(mailbox), 1)

result = unittest.TextTestRunner(stream=open("/dev/null", "w")).run(unittest.defaultTestLoader.loadTestsFromTestCase(AfterCommitTests))
print(result.testsRun, result.wasSuccessful())
```

```text {filename="Output"}
['confirmation for order 1 to ada'] 2
orders named linus: 0 | emails sent: ['confirmation for order 3 to linus']
['confirmation for order 3'] | order 3 saved
send() raised: search index is down | ['notified about 1']
['notified about 2', 'stats for 2'] ['NoneType', 'ConnectionError', 'NoneType']
pending events: 1
relay crashed before marking the event
retry published: 1 | broker received: [1, 1]
handled once: ['ada']
1 True
```

### Read the results

- The receiver sent one email for `create()`, and none for `bulk_create` and `update()`, although two orders were saved and one was changed.
- After the rollback no order existed, yet one email had been sent. With `on_commit` the rolled-back order sent nothing, and the committed one sent a single message after the commit.
- `send()` raised at the broken receiver and skipped the one after it, and `send_robust()` ran all of them and returned the exception for the broken one.
- The failed checkout left no outbox row. The first publish attempt crashed after the broker received the event, so the retry sent it again and the broker held two copies with the same id. The consumer handled the customer once.
- The test captured the callback, ran it, and saw the email.

{{< part "ops" "Reliable events in production" >}}

- **Prefer explicit calls for your own logic.** Use signals when the sender must not know the receiver. Register receivers in `AppConfig.ready()`, use `dispatch_uid`, and document them where the sender is defined.
- **Remember what skips signals.** `bulk_create`, `bulk_update`, `QuerySet.update()`, raw SQL, fixtures loaded with `loaddata --ignorenonexistent` and migrations do not call `post_save` as `save()` does. If a rule must hold for all writes, use a database constraint or trigger, or route all writes through one function.
- **Do not call `save()` inside `post_save` of the same model** without a guard, because it recurses. Use `update_fields` or `QuerySet.update()`.
- **Use `on_commit` for every external side effect.** Emails, cache invalidation, search indexing and enqueueing background tasks belong after the commit. Remember that `on_commit` callbacks that raise do not roll anything back, and they run in registration order.
- **Use an outbox when losing an event is not acceptable.** Index `published_at`, relay in small batches, use `select_for_update(skip_locked=True)` on PostgreSQL so several relays can run, delete or archive old rows, and alert on the age of the oldest unpublished event.
- **Make consumers idempotent.** At-least-once delivery means duplicates. Deduplicate by event id (a unique constraint on a processed-events table), or make the operation naturally repeatable (set a status, not "add one").
- **Keep payloads small and versioned.** Send ids and the facts that the consumer needs, include a schema version and an event timestamp, and treat the payload shape as a public contract.
- **Watch the queue depth and lag.** Metrics: unpublished count, oldest age, publish failures, consumer lag and the dead-letter count.
- **Test the failure paths.** Roll back, crash the relay between steps, and deliver duplicates in tests, as the example did.

| Symptom | Likely cause | First action |
|---|---|---|
| Emails for records that do not exist | Side effect inside the transaction | Move it to `on_commit` |
| A side effect is missing after `queryset.update()` | The path skips signals | Call the logic explicitly, or move it to a service |
| Events lost after a crash | `on_commit` only, no durable record | Use a transactional outbox |
| Duplicate side effects | At-least-once delivery without idempotence | Deduplicate by event id |

{{< part "impact" "What you can do now" >}}

- Decide between signals and explicit calls, and register receivers safely.
- Run side effects after the commit, and test `on_commit` callbacks.
- Isolate failing receivers with `send_robust`.
- Implement a transactional outbox with an idempotent consumer, and explain at-least-once delivery.

{{< callout type="exercise" title="Exercise: Idempotent consumer with a unique constraint" >}}
Using models `ProcessedEvent(event_id unique)` and `Balance(total)`, write `handle(event_id, amount)` that adds `amount` to the single `Balance` row exactly once per `event_id`, in one transaction, by first inserting the `ProcessedEvent` and treating an `IntegrityError` as "already handled" (inside its own `atomic()` block). Deliver events 1, 2, 2, 3, 1 with amounts 10, 20, 20, 30, 10 and check that the final total is 60 and that the duplicates were reported as skipped.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import django
from django.conf import settings

settings.configure(SECRET_KEY="demo", INSTALLED_APPS=["django.contrib.contenttypes"],
                   DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}})
django.setup()

from django.db import IntegrityError, connection, models, transaction
from django.db.models import F

class ProcessedEvent(models.Model):
    event_id = models.IntegerField(unique=True)

    class Meta:
        app_label = "ledger"

class Balance(models.Model):
    total = models.IntegerField(default=0)

    class Meta:
        app_label = "ledger"

with connection.schema_editor() as editor:
    editor.create_model(ProcessedEvent)
    editor.create_model(Balance)
balance = Balance.objects.create()

def handle(event_id, amount):
    try:
        with transaction.atomic():
            ProcessedEvent.objects.create(event_id=event_id)               # the unique constraint is the dedupe guard
            Balance.objects.filter(pk=balance.pk).update(total=F("total") + amount)
        return "applied"
    except IntegrityError:
        return "skipped"

results = [handle(i, a) for i, a in [(1, 10), (2, 20), (2, 20), (3, 30), (1, 10)]]
assert results == ["applied", "applied", "skipped", "applied", "skipped"]
assert Balance.objects.get(pk=balance.pk).total == 60
```

</details>

{{< quiz id="dj52a" q="Why use transaction.on_commit for sending an email after saving an order?" options="The callback runs only if the transaction commits|It makes the email faster|It guarantees the email is delivered" answer="0" explain="After a rollback the callback is dropped, so no email is sent for data that does not exist. It does not guarantee delivery, because the process can still fail after the commit." >}}

{{< quiz id="dj52b" q="What does an outbox plus a relay guarantee?" options="At-least-once delivery, so consumers must tolerate duplicates|Exactly-once delivery without any consumer logic|That the broker never fails" answer="0" explain="The event is stored with the data, so it is not lost. A relay crash between publish and mark causes a repeat, which idempotent consumers absorb." >}}

**Further reading**

- [Django documentation: Signals](https://docs.djangoproject.com/en/stable/topics/signals/) and [Performing actions after commit](https://docs.djangoproject.com/en/stable/topics/db/transactions/#performing-actions-after-commit)
- [microservices.io: Transactional outbox pattern](https://microservices.io/patterns/data/transactional-outbox.html) by Chris Richardson.
- Chris Richardson, *Microservices Patterns* (Manning, 2018), the chapters on transactional messaging and sagas.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapters on stream processing and exactly-once semantics.
- Harry Percival and Bob Gregory, *Architecture Patterns with Python* (O'Reilly, 2020), the chapters on events and the message bus.
