---
title: "Transactions and Concurrency"
linkTitle: "Transactions and Concurrency"
description: "Keep data correct under concurrency: atomic blocks, savepoints, on_commit, lost updates, F expressions, optimistic and pessimistic locking, and constraints."
weight: 4
---

{{< part "concept" "Correct on one request is not correct on two" >}}

A web application serves many requests at once. Two requests can read the same row, compute a new value in Python and write it back, and one of the writes is lost. Nothing raises an error, and the data is simply wrong. Concurrency bugs like this are invisible in tests and show up under load, which is why the tools in this lesson matter.

Start with what a **transaction** gives you: a group of statements that either all take effect (commit) or none do (rollback), and that does not expose half-finished state to others (isolation, whose strength depends on the **isolation level** of the database). Django runs in **autocommit** mode by default, where every statement is its own transaction. `transaction.atomic()` groups statements: it opens a transaction (or a **savepoint** when nested), commits on a normal exit, and rolls back if an exception leaves the block. `ATOMIC_REQUESTS = True` wraps each view in an atomic block, which is simple but holds a transaction (and its locks) for the whole request, including slow external calls.

Four techniques prevent lost updates and broken invariants, from simplest to most involved:

1. **Let the database compute the change.** `update(balance=F("balance") + 10)` is one atomic statement, so there is nothing to lose.
2. **Optimistic locking.** Store a `version`. Update with `WHERE id = ? AND version = ?` and increment the version. If zero rows changed, someone else wrote first, and you reload, retry or report a conflict. It costs nothing when conflicts are rare.
3. **Pessimistic locking.** `select_for_update()` inside `atomic()` locks the selected rows until the transaction ends (PostgreSQL and MySQL; SQLite ignores it). Use it when conflicts are common or the update logic is too complex for a single statement. Always lock rows in a consistent order, to avoid deadlocks.
4. **Constraints as guards.** A `CheckConstraint(balance >= 0)` or `UniqueConstraint` rejects invalid states for every writer, whatever the race. Handle the resulting `IntegrityError` as a business outcome (insufficient funds, already exists).

A last tool deals with **side effects**. Sending an email or queueing a job inside a transaction is risky: the transaction may roll back after the message went out, or the worker may run before the commit and not find the row. `transaction.on_commit(callback)` runs the callback only after a successful commit, and never if it rolls back.

```mermaid
sequenceDiagram
  participant A as Request A
  participant DB as Database
  participant B as Request B
  A->>DB: read balance = 100
  B->>DB: read balance = 100
  A->>DB: write 110
  B->>DB: write 110 (A's update is lost)
  Note over A,B: Fix: UPDATE ... SET balance = balance + 10
```

{{< part "code" "Breaking and fixing a bank account" >}}

### A file database and an account model

Threads need a real database file, because each thread has its own connection (and an in-memory SQLite database is private to a connection). The account has a version for optimistic locking and a check constraint that forbids a negative balance.

```python {output=auto}
import sys
import tempfile
import threading
from pathlib import Path

import django
from django.conf import settings

sys.modules["bank"] = sys.modules[__name__]
settings.configure(
    SECRET_KEY="demo", USE_TZ=True, INSTALLED_APPS=["django.contrib.contenttypes", "bank"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": str(Path(tempfile.mkdtemp()) / "bank.sqlite3")}},
)
django.setup()

from django.db import IntegrityError, connection, models, transaction
from django.db.models import F

class Account(models.Model):
    owner = models.CharField(max_length=30)
    balance = models.IntegerField(default=0)
    version = models.PositiveIntegerField(default=0)

    class Meta:
        app_label = "bank"
        constraints = [models.CheckConstraint(condition=models.Q(balance__gte=0), name="balance_not_negative")]

with connection.schema_editor() as editor:
    editor.create_model(Account)
ada = Account.objects.create(owner="ada", balance=100)
bob = Account.objects.create(owner="bob", balance=50)

def balance(pk):
    return Account.objects.get(pk=pk).balance

print(balance(ada.pk), balance(bob.pk))
```

### Atomic blocks, rollback and savepoints

An exception rolls back everything inside the block. An inner `atomic()` is a savepoint, so only the inner part rolls back when its exception is caught outside it.

```python {cont=true}
try:
    with transaction.atomic():
        Account.objects.filter(pk=ada.pk).update(balance=F("balance") - 30)
        print("inside:", balance(ada.pk))
        raise RuntimeError("boom")
except RuntimeError:
    pass
print("after rollback:", balance(ada.pk))

with transaction.atomic():
    Account.objects.filter(pk=ada.pk).update(balance=F("balance") + 5)
    try:
        with transaction.atomic():                       # a savepoint
            Account.objects.filter(pk=ada.pk).update(balance=F("balance") + 1000)
            raise RuntimeError("inner failure")
    except RuntimeError:
        pass
print("outer kept, inner undone:", balance(ada.pk))
Account.objects.filter(pk=ada.pk).update(balance=100)
```

### Run side effects only after the commit

`on_commit` queues a callback, which runs after the outermost transaction commits and is dropped when it rolls back.

```python {cont=true}
sent: list[str] = []

def send_receipt(message):
    sent.append(message)

try:
    with transaction.atomic():
        Account.objects.filter(pk=bob.pk).update(balance=F("balance") + 1)
        transaction.on_commit(lambda: send_receipt("rolled back deposit"))
        raise RuntimeError("fail after queueing")
except RuntimeError:
    pass
with transaction.atomic():
    Account.objects.filter(pk=bob.pk).update(balance=F("balance") + 1)
    transaction.on_commit(lambda: send_receipt("committed deposit"))
    print("inside block:", sent)
print("after commit:", sent)
Account.objects.filter(pk=bob.pk).update(balance=50)
```

### The lost update, with two real connections

Two threads read the same balance, wait for each other, and then each write `balance + 10`. The final value is 110, not 120. A barrier makes the interleaving deterministic, which is what a race looks like under load.

```python {cont=true}
def run_threads(worker, count=2):
    barrier = threading.Barrier(count)
    threads = [threading.Thread(target=worker, args=(barrier,)) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

def unsafe_deposit(barrier):
    try:
        account = Account.objects.get(pk=ada.pk)       # read
        barrier.wait()                                 # both threads have read the same value
        account.balance += 10                          # modify in Python
        account.save(update_fields=["balance"])        # write
    finally:
        connection.close()

run_threads(unsafe_deposit)
print("lost update:", balance(ada.pk), "(expected 120)")

Account.objects.filter(pk=ada.pk).update(balance=100)

def safe_deposit(barrier):
    try:
        barrier.wait()
        Account.objects.filter(pk=ada.pk).update(balance=F("balance") + 10)    # the database does the math
    finally:
        connection.close()

run_threads(safe_deposit)
print("F expression:", balance(ada.pk))
```

### Optimistic locking with a version

Two users load the same account at version 0. The first save wins, and the second sees that zero rows matched and handles the conflict.

```python {cont=true}
def save_if_unchanged(pk, expected_version, delta):
    updated = Account.objects.filter(pk=pk, version=expected_version).update(
        balance=F("balance") + delta, version=F("version") + 1)
    return updated == 1

loaded_version = Account.objects.get(pk=bob.pk).version
print(save_if_unchanged(bob.pk, loaded_version, 5), save_if_unchanged(bob.pk, loaded_version, 7))
print(Account.objects.values_list("balance", "version").get(pk=bob.pk))
```

### The database as the last guard

A transfer uses two `F` updates in one transaction. The check constraint stops an overdraft even if two transfers race, and the business code turns the `IntegrityError` into a clear error. The rolled-back transfer leaves both balances unchanged.

```python {cont=true}
class InsufficientFunds(Exception):
    pass

def transfer(source, target, amount):
    first, second = sorted([source, target])                  # a stable lock order avoids deadlocks
    try:
        with transaction.atomic():
            for pk in (first, second):
                Account.objects.filter(pk=pk).update(balance=F("balance") + (amount if pk == target else -amount))
    except IntegrityError as error:
        raise InsufficientFunds(f"cannot move {amount} from {source}") from error

before = (balance(ada.pk), balance(bob.pk))
transfer(ada.pk, bob.pk, 40)
print(before, "->", (balance(ada.pk), balance(bob.pk)))
try:
    transfer(ada.pk, bob.pk, 500)
except InsufficientFunds as error:
    print("refused:", error, (balance(ada.pk), balance(bob.pk)))
```

```text {filename="Output"}
100 50
inside: 70
after rollback: 100
outer kept, inner undone: 105
inside block: []
after commit: ['committed deposit']
lost update: 110 (expected 120)
F expression: 120
True False
(55, 1)
(120, 55) -> (80, 95)
refused: cannot move 500 from 1 (80, 95)
```

### Pessimistic locking on PostgreSQL

On a database with row locks, `select_for_update()` inside `atomic()` blocks other writers of those rows until the commit. SQLite has no row locks, so this block is not run here.

```python {norun=true}
from django.db import transaction

def withdraw(account_id, amount):
    with transaction.atomic():
        account = Account.objects.select_for_update().get(pk=account_id)   # SELECT ... FOR UPDATE
        if account.balance < amount:
            raise InsufficientFunds()
        account.balance -= amount
        account.save(update_fields=["balance"])

# Options: select_for_update(nowait=True) fails at once if locked,
# select_for_update(skip_locked=True) skips locked rows (job queues), of=("self",) locks only the main table.
```

### Read the results

- The rollback restored `100` after the exception, and the savepoint undid only the inner `+1000` while keeping the outer `+5`.
- The callback of the rolled-back block never ran. The committed one was empty inside the block and filled after the commit.
- The two threads produced 110 with read, add and save, and 120 with the `F` expression: the lost update was real and the fix was one statement.
- Optimistic locking let the first writer win and told the second one that the version had changed.
- The transfer of 40 moved the money, and the transfer of 500 was refused by the check constraint, with both balances unchanged.

{{< part "ops" "Concurrency in production" >}}

- **Know your isolation level.** PostgreSQL defaults to `READ COMMITTED`, MySQL InnoDB to `REPEATABLE READ`, and SQLite serializes writers. Higher levels (`SERIALIZABLE`) prevent more anomalies but raise serialization failures that the application must retry. Set the level in `OPTIONS` only if you understand the trade-off.
- **Keep transactions short.** Do not call external APIs, send emails or wait for users inside `atomic()`. Locks are held until the end, and long transactions block others and bloat the database. With `ATOMIC_REQUESTS`, move slow calls out of the view or opt out with `@transaction.non_atomic_requests`.
- **Handle errors in the right place.** In PostgreSQL, after a database error inside a transaction, every statement fails until a rollback. If you catch the error inside an `atomic()` block, wrap the risky statement in its own inner `atomic()`, so only the savepoint is rolled back.
- **Retry on conflicts.** Deadlocks and serialization failures are normal in busy systems. Catch `OperationalError` for the known cases, retry the whole transaction a limited number of times with a small random delay, and make the operation idempotent.
- **Lock in a consistent order.** If transaction A locks row 1 then 2, and B locks 2 then 1, they deadlock. Sort the ids before locking, as the transfer did.
- **Use `get_or_create`, `update_or_create` and `bulk_create(ignore_conflicts=True)` with unique constraints.** They depend on the constraint to resolve races. In PostgreSQL, `ON CONFLICT` upserts are available through `bulk_create(update_conflicts=True, unique_fields=..., update_fields=...)`.
- **Use `on_commit` for side effects,** including enqueueing background jobs, cache invalidation and notifications. In tests, `TestCase` wraps tests in a transaction that never commits, so use `captureOnCommitCallbacks(execute=True)` or `TransactionTestCase`.
- **Test concurrency for real.** Threads with a barrier, as above, reproduce a race deterministically. Use a PostgreSQL database in CI for tests that involve locks, because SQLite behaves differently.
- **Watch the database.** Alert on long-running transactions, lock waits and deadlock counts (`pg_stat_activity`, `pg_locks`, the deadlock log).

| Symptom | Likely cause | First action |
|---|---|---|
| Counters or balances drift under load | Read-modify-write in Python | `F` expressions, or a lock, or a version check |
| `TransactionManagementError` or "current transaction is aborted" | A database error was caught inside `atomic()` without a savepoint | Wrap the failing statement in its own `atomic()` |
| Deadlock detected | Inconsistent lock order | Sort ids, shorten transactions, retry |
| A job cannot find the row it was queued for | The job was queued before the commit | Enqueue in `transaction.on_commit()` |

{{< part "impact" "What you can do now" >}}

- Use `atomic()`, savepoints and `on_commit` correctly, and explain `ATOMIC_REQUESTS` trade-offs.
- Reproduce and fix a lost update with `F` expressions, versions or row locks.
- Use constraints as the final guard and turn `IntegrityError` into domain errors.
- Avoid deadlocks with a stable lock order, and retry safely.

{{< callout type="exercise" title="Exercise: A one-time coupon" >}}
Create a model `Coupon(code unique, redeemed_by nullable CharField)` on a temporary file database. Write `redeem(code, user)` that marks the coupon as redeemed only if it has not been redeemed yet, using a single conditional `UPDATE` (`filter(code=code, redeemed_by__isnull=True).update(redeemed_by=user)`), and returns `True` when this call redeemed it and `False` otherwise. Start 5 threads that all try to redeem the same code with different user names at the same time (use a barrier), and check that exactly one call returns `True` and the coupon belongs to that user.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import sys
import tempfile
import threading
from pathlib import Path

import django
from django.conf import settings

sys.modules["promo"] = sys.modules[__name__]
settings.configure(SECRET_KEY="demo", INSTALLED_APPS=["django.contrib.contenttypes", "promo"],
                   DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3",
                                          "NAME": str(Path(tempfile.mkdtemp()) / "promo.sqlite3")}})
django.setup()

from django.db import connection, models

class Coupon(models.Model):
    code = models.CharField(max_length=20, unique=True)
    redeemed_by = models.CharField(max_length=30, null=True)

    class Meta:
        app_label = "promo"

with connection.schema_editor() as editor:
    editor.create_model(Coupon)
Coupon.objects.create(code="SAVE10")

def redeem(code, user):
    return Coupon.objects.filter(code=code, redeemed_by__isnull=True).update(redeemed_by=user) == 1

results = {}
barrier = threading.Barrier(5)

def worker(user):
    try:
        barrier.wait()
        results[user] = redeem("SAVE10", user)
    finally:
        connection.close()

threads = [threading.Thread(target=worker, args=(f"user{i}",)) for i in range(5)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()

winners = [user for user, won in results.items() if won]
assert len(winners) == 1 and len(results) == 5
assert Coupon.objects.get(code="SAVE10").redeemed_by == winners[0]
```

</details>

{{< quiz id="dj24a" q="When does a transaction.on_commit callback run?" options="After the outermost transaction commits, and never if it rolls back|Immediately when registered|Before the first query of the block" answer="0" explain="on_commit defers the callback until the data is durable, which is why it is the right place to enqueue jobs and send notifications." >}}

{{< quiz id="dj24b" q="Which fix removes the lost update in read, add 10, save?" options="UPDATE with F('balance') + 10 in one statement|Wrapping the code in try/except|Calling save() twice" answer="0" explain="The database applies the increment atomically to the current value. The Python version writes a stale value computed from an earlier read." >}}

**Further reading**

- [Django documentation: Database transactions](https://docs.djangoproject.com/en/stable/topics/db/transactions/) and [select_for_update](https://docs.djangoproject.com/en/stable/ref/models/querysets/#select-for-update)
- [PostgreSQL documentation: Transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html) and [Explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html)
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on transactions.
- Markus Winand, *SQL Performance Explained* (self-published, 2012).
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021).
