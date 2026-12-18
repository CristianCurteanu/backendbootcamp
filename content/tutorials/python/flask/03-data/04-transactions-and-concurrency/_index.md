---
title: "Transactions and Concurrency"
linkTitle: "Transactions and Concurrency"
description: "Keep data correct under concurrent requests: lost updates, atomic UPDATE statements, optimistic version columns, row locks, savepoints and idempotent inserts."
weight: 4
---

{{< part "concept" "Read, change, write is a race" >}}

A web server handles many requests at once, so the same row is often touched by two of them at the same moment. The most common bug is the **lost update**: both requests read `stock = 10`, both compute `9` in Python, and both write `9`. Two customers bought an item, and the stock fell by one. Tests do not catch this because they run one request at a time, and in production it appears only under load, and only occasionally.

A **transaction** gives you the ACID properties for a group of statements, but its **isolation level** decides what concurrent transactions can see. With PostgreSQL's default, *read committed*, a transaction sees every change that has committed, even between its own statements, so read-then-write races are possible. Higher levels (*repeatable read*, *serializable*) prevent more anomalies and may abort transactions with serialization errors that the application must retry. You rarely need to raise the isolation level if you use the right **concurrency control** for each case:

| Technique | How it works | Use when |
|---|---|---|
| **Atomic update** | `UPDATE t SET stock = stock - 1 WHERE id = ? AND stock >= 1`, then check `rowcount` | Counters, balances, stock. The database does read-modify-write in one step |
| **Optimistic locking** | A `version` column is part of every update's `WHERE`. A mismatch means someone else changed the row, so you reload and retry | Editing forms, low conflict rates, no long locks |
| **Pessimistic locking** | `SELECT ... FOR UPDATE` locks the row until the transaction ends | High conflict, short transactions, queues (`SKIP LOCKED`) |
| **Constraints** | `UNIQUE`, `CHECK` and foreign keys reject invalid states whatever the application does | Always, as the last line of defence |
| **Idempotency keys** | A unique key per logical operation turns a retry into a no-op | Payments, webhooks, any operation that clients may retry |

Two more tools complete the picture. **Savepoints** (`session.begin_nested()`) let part of a transaction fail and roll back without losing the rest. And **retries with backoff** on serialization failures, deadlocks and optimistic conflicts turn rare collisions into invisible hiccups, as long as the operation is idempotent.

```mermaid
sequenceDiagram
  participant A as Request A
  participant D as Database
  participant B as Request B
  A->>D: SELECT stock (10)
  B->>D: SELECT stock (10)
  A->>D: UPDATE stock = 9
  B->>D: UPDATE stock = 9
  Note over D: one purchase is lost
  A->>D: UPDATE stock = stock - 1 WHERE stock >= 1
  B->>D: UPDATE stock = stock - 1 WHERE stock >= 1
  Note over D: stock = 8, nothing lost
```

{{< part "code" "Provoke the race, then close it" >}}

### A shared product and a thread helper

The database is a SQLite **file**, because threads need a shared database. `run_threads` starts N workers and waits for them. A barrier makes them all read before anyone writes, which makes the race happen every time.

```python {output=auto}
import tempfile
import threading
from pathlib import Path

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.orm.exc import StaleDataError

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

class Product(db.Model):
    __table_args__ = (CheckConstraint("stock >= 0", name="ck_product_stock"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    stock: Mapped[int]

class Account(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    balance: Mapped[int]
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}

class Payment(db.Model):
    key: Mapped[str] = mapped_column(primary_key=True)
    amount: Mapped[int]

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + str(Path(tempfile.mkdtemp()) / "shop.db")
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"connect_args": {"timeout": 20}}
db.init_app(app)

def run_threads(count, work):
    results = [None] * count
    def target(index):
        with app.app_context():
            results[index] = work(index)
    threads = [threading.Thread(target=target, args=(i,)) for i in range(count)]
    for t in threads: t.start()
    for t in threads: t.join()
    return results

def reset(stock=10):
    with app.app_context():
        db.session.execute(update(Product).values(stock=stock))
        db.session.commit()

def stock():
    with app.app_context():
        return db.session.scalar(select(Product.stock))

with app.app_context():
    db.create_all()
    db.session.add_all([Product(id=1, stock=10), Account(id=1, balance=100)])
    db.session.commit()
print("stock:", stock())
```

### The lost update

Five threads each buy one item with read, modify, write in Python. The barrier forces all of them to read `10` first.

```python {cont=true}
barrier = threading.Barrier(5)

def buy_unsafe(_):
    product = db.session.get(Product, 1)
    barrier.wait()
    product.stock = product.stock - 1
    db.session.commit()

run_threads(5, buy_unsafe)
print("after 5 unsafe purchases from 10:", stock(), "(expected 5)")
```

### The atomic update

The decrement and the check happen in one statement, so the database serializes them. `rowcount` tells the caller whether the purchase succeeded. Twelve buyers compete for ten items, and exactly ten succeed.

```python {cont=true}
def buy_atomic(_):
    result = db.session.execute(update(Product).where(Product.id == 1, Product.stock >= 1).values(stock=Product.stock - 1))
    db.session.commit()
    return result.rowcount == 1

reset(10)
outcomes = run_threads(12, buy_atomic)
print("succeeded:", sum(outcomes), "rejected:", outcomes.count(False), "| stock:", stock())
```

### Optimistic locking with a version column

`version_id_col` adds `AND version = ?` to every update and raises `StaleDataError` when no row matched. Two sessions edit the same account. The second one fails, reloads and retries with a small helper.

```python {cont=true}
def with_retries(work, attempts=3):
    for attempt in range(1, attempts + 1):
        try:
            return work(), attempt
        except StaleDataError:
            continue
    raise RuntimeError("too many conflicts")

with app.app_context():
    first, second = Session(db.engine), Session(db.engine)
    a, b = first.get(Account, 1), second.get(Account, 1)
    a.balance += 50
    first.commit()
    b.balance += 10
    try:
        second.commit()
    except StaleDataError as error:
        second.rollback()
        print("conflict detected:", type(error).__name__)
    first.close(); second.close()

def deposit(amount):
    with Session(db.engine) as session:
        account = session.get(Account, 1)
        account.balance += amount
        session.commit()
        return account.balance

with app.app_context():
    print(with_retries(lambda: deposit(10)))
```

### Pessimistic locks and where they show up in SQL

`with_for_update` emits `FOR UPDATE`, and `skip_locked=True` is the pattern for work queues. SQLite ignores row locks, so the statement is compiled for PostgreSQL to show what a production database would receive.

```python {cont=true}
from sqlalchemy.dialects import postgresql

claim = select(Product).where(Product.stock > 0).order_by(Product.id).limit(1).with_for_update(skip_locked=True)
print(str(claim.compile(dialect=postgresql.dialect())).replace("\n", " "))
```

### Savepoints and idempotent inserts

A payment has an idempotency key as its primary key. A retried request hits the unique constraint, and the savepoint lets the code catch that and continue without losing the surrounding transaction. `ON CONFLICT DO NOTHING` does the same in one statement.

```python {cont=true}
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

def pay(key, amount):
    with db.session.begin_nested():
        try:
            db.session.add(Payment(key=key, amount=amount))
            db.session.flush()
            return "charged"
        except IntegrityError:
            return "duplicate ignored"

with app.app_context():
    print([pay("order-1", 500), pay("order-1", 500), pay("order-2", 700)])
    db.session.commit()
    stmt = sqlite_insert(Payment).values(key="order-2", amount=700).on_conflict_do_nothing(index_elements=["key"])
    print("on conflict:", db.session.execute(stmt).rowcount, "| total rows:", db.session.scalar(select(db.func.count()).select_from(Payment)))
    db.session.commit()

try:
    with app.app_context():
        db.session.execute(update(Product).values(stock=-1))
        db.session.commit()
except IntegrityError:
    print("constraint stopped a negative stock")
```

```text {filename="Output"}
stock: 10
after 5 unsafe purchases from 10: 9 (expected 5)
succeeded: 10 rejected: 2 | stock: 0
conflict detected: StaleDataError
(160, 1)
SELECT product.id, product.stock  FROM product  WHERE product.stock > %(stock_1)s::INTEGER ORDER BY product.id   LIMIT %(param_1)s::INTEGER FOR UPDATE SKIP LOCKED
['charged', 'duplicate ignored', 'charged']
on conflict: 0 | total rows: 2
constraint stopped a negative stock
```

### Read the results

- The five unsafe purchases from a stock of 10 left **9**, not 5: all five threads read `10` and wrote `9`. The bug needs concurrency to show, which is why tests alone do not find it.
- With the atomic `UPDATE ... WHERE stock >= 1`, exactly 10 of 12 buyers succeeded, 2 were rejected and the stock ended at 0, never negative.
- The version column caught the second writer with `StaleDataError`. The retry helper reloaded the row and succeeded on the first attempt of its own call, and the account kept both deposits.
- The compiled statement ends in `FOR UPDATE SKIP LOCKED`, which lets several workers claim different rows without waiting on each other.
- The second `pay("order-1")` was ignored through the savepoint, the other payments went through and the `ON CONFLICT DO NOTHING` insert affected 0 rows. The `CHECK` constraint rejected a negative stock written behind the application's back.

{{< part "ops" "Concurrency in production" >}}

- **Prefer atomic statements** for counters, balances and stock. They need no locks held in Python, no retries and no extra round trips.
- **Keep transactions short.** Never call an external API, send an email or wait for user input while a transaction holds locks. Do the slow work before or after, and use `on_commit`-style hooks (or a task queue) for side effects.
- **Lock in a consistent order.** Two transactions that lock rows A then B and B then A deadlock. Sort the ids before locking, and handle `deadlock detected` errors with a retry.
- **Retry the right errors.** Retry `StaleDataError`, serialization failures (`40001`) and deadlocks (`40P01`), with exponential backoff and jitter and a small cap, and only when the operation is idempotent.
- **Use idempotency keys** for every operation a client or webhook can repeat, store them with a unique constraint, and keep them long enough to cover retries.
- **Choose the isolation level deliberately.** Read committed with atomic updates and constraints covers most applications. Use `SERIALIZABLE` for complex invariants and be ready for retries. Set `statement_timeout`, `lock_timeout` and `idle_in_transaction_session_timeout` so that a stuck request cannot hold locks forever.
- **Watch the lock graph.** Alert on long-running transactions, `idle in transaction` sessions and lock waits (`pg_stat_activity`, `pg_locks`). They are the early sign of an incident.
- **Test with real concurrency.** A threaded test like the one above, run against PostgreSQL in CI, catches races that single-threaded tests cannot.

| Symptom | Likely cause | First action |
|---|---|---|
| Stock or balances drift under load | Read-modify-write in Python | Use an atomic `UPDATE` or lock the row |
| `StaleDataError` in user flows | Optimistic conflict | Reload, merge or ask the user, with a retry limit |
| `deadlock detected` | Different lock orders | Lock in a fixed order, retry |
| Requests hang, many `idle in transaction` | A transaction was left open across a slow call | Shorten transactions, set the idle timeout |
| Duplicate orders after client retries | No idempotency key | Add a unique key and `ON CONFLICT` handling |

{{< part "impact" "What you can do now" >}}

- Recognise and reproduce a lost update, and fix it with an atomic statement, a version column or a lock.
- Use savepoints, constraints and idempotency keys to make operations safe to retry.
- Set timeouts and retries so that rare collisions do not become incidents.

{{< callout type="exercise" title="Exercise: A safe seat booking" >}}
Create an app with a file SQLite database and a model `Seat(id, taken: bool)` with one seat. Write `book(index)` that books the seat with a single atomic `UPDATE ... WHERE id = 1 AND taken = false` and returns whether it succeeded. Run 8 threads at once. Assert that exactly one succeeds and seven are rejected, and that the seat is taken afterwards.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import tempfile
import threading
from pathlib import Path

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

class Seat(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    taken: Mapped[bool] = mapped_column(default=False)

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + str(Path(tempfile.mkdtemp()) / "seats.db")
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"connect_args": {"timeout": 20}}
db.init_app(app)

with app.app_context():
    db.create_all()
    db.session.add(Seat(id=1))
    db.session.commit()

results = [None] * 8

def book(index):
    with app.app_context():
        outcome = db.session.execute(update(Seat).where(Seat.id == 1, Seat.taken.is_(False)).values(taken=True))
        db.session.commit()
        results[index] = outcome.rowcount == 1

threads = [threading.Thread(target=book, args=(i,)) for i in range(8)]
for t in threads: t.start()
for t in threads: t.join()
assert results.count(True) == 1 and results.count(False) == 7
with app.app_context():
    assert db.session.scalar(select(Seat.taken)) is True
```

</details>

{{< quiz id="fl34a" q="Why does UPDATE t SET stock = stock - 1 WHERE stock >= 1 avoid the lost update?" options="The database performs the read, change and check in one atomic step|It uses a faster index|Python locks the row" answer="0" explain="No value travels through application memory between the read and the write, so concurrent requests cannot overwrite each other with stale data." >}}

{{< quiz id="fl34b" q="When is optimistic locking a good fit?" options="Conflicts are rare and you do not want to hold locks while a user edits|Many workers fight for the same row all the time|You need to avoid every retry" answer="0" explain="Optimistic locking costs nothing when there is no conflict and detects the conflict when there is one. Under heavy contention it causes repeated retries, and pessimistic locks or atomic updates fit better." >}}

**Further reading**

- [SQLAlchemy documentation: Configuring a Version Counter](https://docs.sqlalchemy.org/en/20/orm/versioning.html) and [Using SELECT FOR UPDATE](https://docs.sqlalchemy.org/en/20/orm/queryguide/select.html#for-update-clause)
- [PostgreSQL documentation: Transaction Isolation](https://www.postgresql.org/docs/current/transaction-iso.html) and [Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html)
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on transactions (weak isolation, lost updates, write skew).
- Alex Petrov, *Database Internals* (O'Reilly, 2019), the chapters on transaction processing and concurrency control.
- Pat Helland, "Life beyond Distributed Transactions: an Apostate's Opinion" (CIDR, 2007), on idempotence.
- Michael T. Nygard, *Release It!*, 2nd edition (Pragmatic Bookshelf, 2018), on timeouts and retries.
