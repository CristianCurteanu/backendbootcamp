---
title: "Transactions and Unit of Work"
linkTitle: "Transactions and Unit of Work"
description: "Define transaction boundaries with a Unit of Work, prevent lost updates with atomic statements, use savepoints, and map failures to correct HTTP responses."
weight: 2
---

{{< part "concept" "Where a transaction starts and ends" >}}

A **transaction** groups several database changes so that they succeed or fail together (the *A* and *D* in **ACID**: atomic and durable). The classic example is a transfer: subtracting from one account and adding to another must both happen, or neither.

The important design question is **where the boundary is**. The answer for a service is: **one transaction per use case**. The use case "transfer money" is one unit. It is not one transaction per repository call, and not one per HTTP request by accident.

The **Unit of Work** pattern makes this explicit. A small object opens a session, hands out repositories that share it, and offers `commit()` and `rollback()`. The service decides when to commit, and leaving the block without a commit rolls back. Business code then reads like the business: "do these steps, commit if all went well".

Transactions alone do not solve concurrency. Two requests can **read the same balance, compute a new one and write**, and the second write silently wipes out the first. This is the **lost update** anomaly, and it happens under the default isolation level of most databases. There are three standard remedies:

1. An **atomic statement**: `UPDATE accounts SET balance = balance - 30 WHERE id = 1 AND balance >= 30`. The database does the read and the write as one step.
2. A **row lock**: `SELECT ... FOR UPDATE` blocks other writers until you commit (PostgreSQL, MySQL).
3. **Optimistic locking** with a version column, covered in the next lesson.

```mermaid
flowchart LR
  S["Service use case"] --> U["Unit of Work (one session)"]
  U --> R1["Repository A"]
  U --> R2["Repository B"]
  U -- "all steps ok" --> C["commit"]
  U -- "error" --> B["rollback"]
```

{{< part "code" "A unit of work, then the concurrency traps" >}}

### Models and a Unit of Work

The Unit of Work owns the session. Leaving the `async with` block without calling `commit()` rolls the transaction back.

```python {output=auto}
import asyncio
import tempfile
from pathlib import Path
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str]
    balance: Mapped[int] = mapped_column(default=0)

engine = create_async_engine(f"sqlite+aiosqlite:///{Path(tempfile.mkdtemp()) / 'bank.db'}")
Session = async_sessionmaker(engine, expire_on_commit=False)

class UnitOfWork:
    async def __aenter__(self):
        self.session = Session()
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.session.rollback()        # no-op after a commit; undoes everything otherwise
        await self.session.close()

    async def commit(self):
        await self.session.commit()

async def reset(balances: dict[str, int]):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with Session() as session:
        session.add_all([Account(owner=name, balance=amount) for name, amount in balances.items()])
        await session.commit()

async def balances() -> dict[str, int]:
    async with Session() as session:
        rows = (await session.execute(select(Account).order_by(Account.id))).scalars()
        return {a.owner: a.balance for a in rows}

asyncio.run(reset({"ada": 100, "bo": 20}))
print(asyncio.run(balances()))
```

### An atomic transfer

Both updates share one transaction. When a rule fails halfway, the exception leaves the block, and nothing is stored.

```python {cont=true}
class InsufficientFunds(Exception):
    pass

async def transfer(source: str, target: str, amount: int):
    async with UnitOfWork() as uow:
        accounts = {
            a.owner: a
            for a in (await uow.session.execute(select(Account).where(Account.owner.in_([source, target])))).scalars()
        }
        accounts[target].balance += amount           # the credit is applied first
        if accounts[source].balance < amount:
            raise InsufficientFunds(source)          # ... so this failure must undo it
        accounts[source].balance -= amount
        await uow.commit()

asyncio.run(transfer("ada", "bo", 30))
print(asyncio.run(balances()))
try:
    asyncio.run(transfer("ada", "bo", 500))
except InsufficientFunds as error:
    print("failed:", error)
print(asyncio.run(balances()))
```

### The lost update

Two tasks read the same balance, then each writes "balance + 10". Events force this interleaving. One deposit disappears.

```python {cont=true}
async def lost_update():
    await reset({"ada": 100})
    both_read = asyncio.Event()
    readers = 0

    async def deposit(amount: int):
        nonlocal readers
        async with UnitOfWork() as uow:
            account = (await uow.session.execute(select(Account))).scalar_one()
            seen = account.balance
            readers += 1
            if readers == 2:
                both_read.set()
            await both_read.wait()                   # both have read the old value
            account.balance = seen + amount          # read-modify-write in Python
            await uow.commit()

    await asyncio.gather(deposit(10), deposit(10))
    return (await balances())["ada"]

print("expected 120, got", asyncio.run(lost_update()))
```

### Fix it with an atomic statement

Let the database compute the new value in one statement. The `WHERE` clause also enforces the rule, and `rowcount` tells you whether it applied.

```python {cont=true}
async def atomic_deposits():
    await reset({"ada": 100})

    async def deposit(amount: int):
        async with UnitOfWork() as uow:
            await uow.session.execute(
                update(Account).where(Account.owner == "ada").values(balance=Account.balance + amount))
            await uow.commit()

    await asyncio.gather(deposit(10), deposit(10))
    return (await balances())["ada"]

async def withdraw_atomically(owner: str, amount: int) -> bool:
    async with UnitOfWork() as uow:
        result = await uow.session.execute(
            update(Account).where(Account.owner == owner, Account.balance >= amount)
            .values(balance=Account.balance - amount))
        await uow.commit()
        return result.rowcount == 1

print("atomic result:", asyncio.run(atomic_deposits()))
print(asyncio.run(withdraw_atomically("ada", 50)), asyncio.run(withdraw_atomically("ada", 500)), asyncio.run(balances()))
```

### Savepoints for partial failure

`begin_nested()` creates a savepoint, so one bad row in a batch can be undone without losing the whole transaction.

```python {cont=true}
from sqlalchemy.exc import IntegrityError

class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)

async def import_tags(names: list[str]):
    async with engine.begin() as conn:
        await conn.run_sync(Tag.__table__.create, checkfirst=True)
    created, skipped = [], []
    async with UnitOfWork() as uow:
        for name in names:
            try:
                async with uow.session.begin_nested():       # savepoint
                    uow.session.add(Tag(name=name))
                created.append(name)
            except IntegrityError:
                skipped.append(name)
        await uow.commit()
    return created, skipped

print(asyncio.run(import_tags(["red", "blue", "red", "green", "blue"])))
asyncio.run(engine.dispose())
```

```text {filename="Output"}
{'ada': 100, 'bo': 20}
{'ada': 70, 'bo': 50}
failed: ada
{'ada': 70, 'bo': 50}
expected 120, got 110
atomic result: 120
True False {'ada': 70}
(['red', 'blue', 'green'], ['red', 'blue'])
```

### Read the results

- The failed transfer printed the failure, and the balances stayed the same, although the credit had already been applied in memory. The rollback undid it.
- The lost update returned `110`, not `120`. Both tasks read `100`, so both wrote `110`.
- The atomic statement returned `120` for the same concurrent run, and the guarded `UPDATE` allowed the first withdrawal and refused the second, with no balance check in Python.
- Duplicates in the import were skipped one by one, and the rest were saved in one commit.

{{< part "ops" "Transactions under real load" >}}

- **Keep transactions short.** A transaction holds locks and a connection. Do not call external services, send emails or wait on a user inside one. Gather inputs first, then open the transaction, write and commit.
- **Know your isolation level.** PostgreSQL defaults to `READ COMMITTED`, which allows lost updates in read-modify-write code. Use atomic statements, `FOR UPDATE` (`select(...).with_for_update()`), or `SERIALIZABLE` with retries for the critical paths.
- **Retry serialization failures.** At `REPEATABLE READ` or `SERIALIZABLE`, the database may abort a transaction with a serialization error (SQLSTATE `40001`) or a deadlock (`40P01`). The correct response is to retry the whole transaction a few times, with backoff.
- **Order locks consistently.** Two transfers that lock accounts in opposite order can deadlock. Always lock rows in the same order, for example by id.
- **Side effects need an outbox.** If a use case must also publish an event or call an API, writing to the database and then publishing can lose the event on a crash. Write the event into an **outbox** table in the same transaction, and let a worker publish it. This is the **transactional outbox** pattern.
- **SQLite is not PostgreSQL.** The examples use SQLite so they run anywhere. Locking, isolation and `FOR UPDATE` differ. Test concurrency features on the database you deploy.
- **Map failures to status codes.** A rule violation is 409 or 422. A serialization failure after retries is 503 with `Retry-After`. Do not leak SQL errors.

| Symptom | Likely cause | First action |
|---|---|---|
| Totals drift under load | Lost updates from read-modify-write | Atomic update or row lock |
| Requests hang, then deadlock errors | Inconsistent lock order | Lock rows in one fixed order |
| Pool exhausted at peak | Long transactions | Move slow calls out of the transaction |
| Events missing after a crash | Publish after commit | Transactional outbox |

{{< part "impact" "What you can do now" >}}

- Define one transaction per use case with a Unit of Work, and roll back by default.
- Demonstrate and fix lost updates with atomic statements, locks or versions.
- Use savepoints for partial failure, and know when to retry whole transactions.
- Avoid external calls in transactions, and use an outbox for reliable events.

{{< callout type="exercise" title="Exercise: A reservation that cannot oversell" >}}
Create a `Seat` table with `id` and `taken` (boolean). Write `reserve(seat_id)` that marks a seat taken **atomically** and returns `True` only if it was free: use a single `UPDATE ... WHERE id = :id AND taken = false` and check `rowcount`. Seed 1 seat, then run 10 concurrent `reserve(1)` calls with `asyncio.gather`. Check that exactly one returns `True`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import asyncio
import tempfile
from pathlib import Path
from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class Seat(Base):
    __tablename__ = "seats"
    id: Mapped[int] = mapped_column(primary_key=True)
    taken: Mapped[bool] = mapped_column(default=False)

engine = create_async_engine(f"sqlite+aiosqlite:///{Path(tempfile.mkdtemp()) / 's.db'}")
Session = async_sessionmaker(engine, expire_on_commit=False)

async def reserve(seat_id: int) -> bool:
    async with Session() as session:
        result = await session.execute(
            update(Seat).where(Seat.id == seat_id, Seat.taken.is_(False)).values(taken=True))
        await session.commit()
        return result.rowcount == 1

async def main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with Session() as session:
        session.add(Seat(id=1))
        await session.commit()
    results = await asyncio.gather(*(reserve(1) for _ in range(10)))
    await engine.dispose()
    return results

results = asyncio.run(main())
assert results.count(True) == 1 and results.count(False) == 9, results
```

</details>

{{< quiz id="fa14a" q="What is the best fix for lost updates on a counter column?" options="An atomic UPDATE that computes the new value in the database|Reading the value in Python and writing it back|Using a bigger connection pool" answer="0" explain="UPDATE ... SET n = n + 1 does the read and write as one statement, so concurrent updates cannot overwrite each other." >}}

{{< quiz id="fa14b" q="Why use a transactional outbox?" options="So that a database change and its event cannot be lost separately|To make queries faster|To avoid using transactions" answer="0" explain="The event is stored in the same transaction as the data. A worker publishes it later, so a crash cannot leave the data saved and the event lost." >}}

**Further reading**

- [SQLAlchemy: Transactions and connection management](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html)
- [PostgreSQL: Transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html)
- [Microservices.io: Transactional outbox](https://microservices.io/patterns/data/transactional-outbox.html)
- Harry Percival and Bob Gregory, *Architecture Patterns with Python* (O'Reilly, 2020), the chapter on the Unit of Work pattern. Free at [cosmicpython.com](https://www.cosmicpython.com/).
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on transactions, including lost updates and isolation levels.
