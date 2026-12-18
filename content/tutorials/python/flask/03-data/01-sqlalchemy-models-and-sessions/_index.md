---
title: "SQLAlchemy Models and Sessions"
linkTitle: "SQLAlchemy Models and Sessions"
description: "Use Flask-SQLAlchemy with SQLAlchemy 2.x: typed models, constraints, the session as a unit of work, object states, flush versus commit and request scope."
weight: 1
---

{{< part "concept" "The session is a unit of work, not a connection" >}}

Flask does not include a database layer. The most common choice is **SQLAlchemy** through the **Flask-SQLAlchemy** extension, which wires one SQLAlchemy **engine** (a connection pool, created once per app in `init_app`) and a **scoped session** (one per application context) into Flask. If you followed the previous lesson, this is the extension pattern applied to a real library.

Most SQLAlchemy confusion disappears once you separate its objects:

- **Engine**: owns the connection pool and the database dialect. One per process.
- **Session**: a **unit of work**. It tracks the objects you load or add, remembers what changed, and writes the changes in a transaction when you commit. It also keeps an **identity map**: within one session, loading the same row twice gives you the same Python object.
- **Mapped class**: a Python class mapped to a table. In SQLAlchemy 2.x you declare columns with type annotations: `name: Mapped[str] = mapped_column(String(80))`. `Mapped[str | None]` means nullable.

An object moves through **states**: *transient* (created, not in a session), *pending* (added, not yet written), *persistent* (has a row and an identity in the session), *detached* (its session is gone) and *deleted*. Two operations cause most surprises:

- **`flush()`** sends pending SQL to the database inside the current transaction, which assigns primary keys and fires constraint errors, but nothing is permanent. **`commit()`** flushes and then ends the transaction. A query autoflushes first, so you see your own pending changes.
- After `commit()`, SQLAlchemy **expires** every loaded object (`expire_on_commit=True`), so the next attribute access reloads it from the database. That keeps data fresh, but touching an expired object after the session is closed raises **`DetachedInstanceError`**.

Flask-SQLAlchemy removes the session at the end of every application context (`teardown_appcontext`). So the rule for views is: do your database work inside the request, convert results to plain data (a dict or a schema) before returning, and never keep model instances in globals or caches between requests.

```mermaid
stateDiagram-v2
  [*] --> Transient: Model()
  Transient --> Pending: session.add()
  Pending --> Persistent: flush / commit
  Persistent --> Persistent: modify, flush
  Persistent --> Deleted: session.delete(), flush
  Persistent --> Detached: session closed / expunge
  Deleted --> [*]: commit
```

{{< part "code" "Models, states and queries" >}}

### Typed models with constraints

The models use `Mapped` annotations, a unique constraint, a check constraint and an index that you would otherwise find out about only when bad data arrived. The database enforces rules that application code can forget.

```python {output=auto}
from datetime import datetime, timezone

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, ForeignKey, Index, String, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

def utcnow():
    return datetime.now(timezone.utc)

class Customer(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

class Invoice(db.Model):
    __table_args__ = (CheckConstraint("amount_cents > 0", name="ck_invoice_amount_positive"), Index("ix_invoice_customer_status", "customer_id", "status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customer.id"))
    amount_cents: Mapped[int]
    status: Mapped[str] = mapped_column(String(10), default="open")
    note: Mapped[str | None]

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
db.init_app(app)

statements = []

with app.app_context():
    event.listen(db.engine, "before_cursor_execute", lambda conn, cursor, statement, *a: statements.append(statement.split()[0]))
    db.create_all()
    print(sorted(db.metadata.tables))
```

### The life of an object

`inspect` reports the state of an instance. Nothing reaches the database until `flush`, and nothing is permanent until `commit`. A rollback undoes the flush.

```python {cont=true}
from sqlalchemy import inspect

def state(obj):
    s = inspect(obj)
    return next(name for name in ("transient", "pending", "persistent", "detached", "deleted") if getattr(s, name))

with app.app_context():
    ada = Customer(email="ada@example.com", name="Ada")
    print("1", state(ada), ada.id)
    db.session.add(ada)
    print("2", state(ada), ada.id)
    db.session.flush()
    print("3", state(ada), ada.id)
    db.session.rollback()
    print("4", state(ada), db.session.scalar(select(db.func.count()).select_from(Customer)))

    ada = Customer(email="ada@example.com", name="Ada")
    db.session.add(ada)
    db.session.commit()
    print("5", state(ada), "expired:", "name" in inspect(ada).unloaded, "| reload:", ada.name)
    same = db.session.get(Customer, ada.id)
    print("6 identity map:", same is ada)
```

### Queries in the 2.x style

`select()` builds a statement, and `session.scalars()` or `session.scalar()` runs it. Bulk `update` and `delete` statements run in one round trip. The database rejects what the constraints forbid, and the session must be rolled back after an error.

```python {cont=true}
from sqlalchemy import delete, update

with app.app_context():
    db.session.add_all([Customer(email="grace@example.com", name="Grace"), Customer(email="linus@example.com", name="Linus")])
    db.session.commit()
    grace = db.session.scalar(select(Customer).where(Customer.email == "grace@example.com"))
    db.session.add_all([Invoice(customer_id=grace.id, amount_cents=1500), Invoice(customer_id=grace.id, amount_cents=900, status="paid")])
    db.session.commit()

    names = db.session.scalars(select(Customer.name).order_by(Customer.name)).all()
    open_total = db.session.scalar(select(db.func.sum(Invoice.amount_cents)).where(Invoice.status == "open"))
    print(names, open_total)

    changed = db.session.execute(update(Invoice).where(Invoice.status == "open").values(status="overdue")).rowcount
    print("bulk update rows:", changed, "| statuses:", db.session.scalars(select(Invoice.status).order_by(Invoice.id)).all())

    for bad in (Customer(email="grace@example.com", name="Duplicate"), Invoice(customer_id=grace.id, amount_cents=-5)):
        db.session.add(bad)
        try:
            db.session.commit()
        except IntegrityError as error:
            db.session.rollback()
            print("rejected:", str(error.orig).split(": ", 1)[1])
    print(db.session.execute(delete(Invoice).where(Invoice.status == "paid")).rowcount, "deleted")
```

### Sessions per request

Each request gets a fresh session, removed at teardown. Returning plain data is safe, and keeping a model instance after the request ends is not: touching an expired attribute raises `DetachedInstanceError`.

```python {cont=true}
from sqlalchemy.orm.exc import DetachedInstanceError

kept = []
sessions = []

@app.get("/customers/<int:customer_id>")
def customer(customer_id):
    obj = db.get_or_404(Customer, customer_id)
    kept.append(obj)                                     # a mistake: keeps the instance
    sessions.append(db.session())
    return {"id": obj.id, "name": obj.name}

@app.post("/customers")
def add_customer():
    from flask import request
    body = request.get_json()
    db.session.add(Customer(email=body["email"], name=body["name"]))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {"error": "email already registered"}, 409
    return {"ok": True}, 201

client = app.test_client()
a, b = client.get("/customers/1").get_json(), client.get("/customers/1").get_json()
print(a["name"], "| different sessions:", sessions[0] is not sessions[1])
print(client.get("/customers/99").status_code, client.post("/customers", json={"email": "ada@example.com", "name": "x"}).status_code, client.post("/customers", json={"email": "new@example.com", "name": "New"}).status_code)
try:
    kept[0].name
except DetachedInstanceError:
    print("detached instance access failed")
print("statements:", {name: statements.count(name) for name in sorted(set(statements))})
```

```text {filename="Output"}
['customer', 'invoice']
1 transient None
2 pending None
3 persistent 1
4 transient 0
5 persistent expired: True | reload: Ada
6 identity map: True
['Ada', 'Grace', 'Linus'] 1500
bulk update rows: 1 | statuses: ['overdue', 'paid']
rejected: customer.email
rejected: ck_invoice_amount_positive
1 deleted
Ada | different sessions: True
404 409 201
statements: {'CREATE': 3, 'DELETE': 1, 'INSERT': 10, 'PRAGMA': 4, 'SELECT': 10, 'UPDATE': 1}
```

### Read the results

- The object went from transient (no id) to pending after `add`, then to persistent after `flush` (id assigned, still not permanent). The rollback removed it, and the table was empty. After `commit` the attributes were expired and reloaded on access, and `session.get` returned the very same Python object (identity map).
- The aggregate and the bulk update ran in the database (one statement each). The duplicate email and the negative amount were rejected by the unique and check constraints, and each failed commit needed a `rollback()` before the session was usable again.
- A request got its own session, so two requests never shared one. The view returned a plain dictionary, which is safe. The instance kept in a global lost its session, and reading an expired attribute raised `DetachedInstanceError`.
- The statement counts show what really reached the database, which is useful when you check how many queries a request makes.

{{< part "ops" "Sessions and the database in production" >}}

- **One session per request, closed always.** Flask-SQLAlchemy handles this, but background threads, CLI scripts and tests must use `app.app_context()`, so they get and clean up their own session. Never share a session between threads.
- **Commit once, at the edge.** Commit in the view or a service function that owns the transaction, not inside helpers. Roll back on any exception, as the example did. A session left in a failed state raises `PendingRollbackError` on the next use.
- **Size the pool deliberately.** `SQLALCHEMY_ENGINE_OPTIONS = {"pool_size": 5, "max_overflow": 5, "pool_pre_ping": True, "pool_recycle": 1800}` gives a bounded pool, tests connections before use and recycles old ones. `workers × threads × (pool_size + max_overflow)` must stay below the database's `max_connections`.
- **Set timeouts.** Use `statement_timeout` and `lock_timeout` (PostgreSQL) at connect time, and a pool `pool_timeout`, so a slow query cannot hold a worker forever.
- **Keep constraints in the database.** Unique, foreign key, check and `NOT NULL` constraints are the only rules that survive concurrent requests, other services and manual fixes. Application validation is for friendly messages.
- **Use UTC timestamps** (`DateTime(timezone=True)`) and convert at the edges. SQLite does not store time zones, so test on the production database engine for anything time related.
- **Test against the real engine.** SQLite does not enforce some constraints the same way, ignores `SELECT ... FOR UPDATE` and has different type rules. Run the integration tests on PostgreSQL in CI.

| Symptom | Likely cause | First action |
|---|---|---|
| `DetachedInstanceError` | An instance was used after its session closed | Return plain data, or load what you need before the request ends |
| `PendingRollbackError` | A flush failed and the session was not rolled back | Catch the error, call `db.session.rollback()` |
| `QueuePool limit of size N overflow M reached` | Connections are not returned, or the pool is too small for the load | Find leaked sessions (threads, scripts), size the pool, add `pool_timeout` |
| Stale data in a long script | The identity map returns old objects inside one transaction | Commit or `expire_all()`, or use a fresh session per unit of work |

{{< part "impact" "What you can do now" >}}

- Declare typed models with database-level constraints.
- Explain object states, flush versus commit, expiry and the identity map.
- Query with `select`, bulk-update with `update`, and handle constraint errors correctly.
- Keep sessions scoped to the request and return plain data from views.

{{< callout type="exercise" title="Exercise: A tag model with constraints" >}}
Create a Flask-SQLAlchemy app with an in-memory database and a model `Tag` with an `id`, a unique `slug` (at most 40 characters) and `uses: Mapped[int]` (default 0) with a check constraint that `uses >= 0`. Add two tags in one commit, then check that adding a duplicate slug raises `IntegrityError` and that after a rollback the session still works and shows two rows. Then run a bulk `update` that adds 1 to `uses` for every tag, and check that a statement setting `uses` to -1 is rejected by the database.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, String, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

class Tag(db.Model):
    __table_args__ = (CheckConstraint("uses >= 0", name="ck_tag_uses"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    uses: Mapped[int] = mapped_column(default=0)

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
db.init_app(app)

with app.app_context():
    db.create_all()
    db.session.add_all([Tag(slug="python"), Tag(slug="flask")])
    db.session.commit()
    db.session.add(Tag(slug="python"))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
    else:
        raise AssertionError("duplicate accepted")
    assert db.session.scalar(select(db.func.count()).select_from(Tag)) == 2
    db.session.execute(update(Tag).values(uses=Tag.uses + 1))
    db.session.commit()
    assert db.session.scalars(select(Tag.uses)).all() == [1, 1]
    try:
        db.session.execute(update(Tag).values(uses=-1))
    except IntegrityError:
        db.session.rollback()
    else:
        raise AssertionError("negative uses accepted")
```

</details>

{{< quiz id="fl31a" q="What is the difference between flush() and commit()?" options="flush sends SQL inside the transaction, commit also ends the transaction and makes it permanent|They are the same|flush saves to disk, commit only closes the session" answer="0" explain="After a flush the transaction is still open and can be rolled back. commit flushes and then makes the changes durable." >}}

{{< quiz id="fl31b" q="Why can an instance stored in a global cause DetachedInstanceError?" options="Its session is removed at the end of the request, and expired attributes cannot reload|SQLAlchemy forbids globals|Instances expire after one second" answer="0" explain="Attributes expire on commit and the request's session is gone, so reloading has nowhere to run. Cache plain data instead." >}}

**Further reading**

- [Flask-SQLAlchemy documentation](https://flask-sqlalchemy.palletsprojects.com/) and [SQLAlchemy 2.0 documentation: Session basics](https://docs.sqlalchemy.org/en/20/orm/session_basics.html)
- [SQLAlchemy documentation: Constraints and indexes](https://docs.sqlalchemy.org/en/20/core/constraints.html) and [Connection pooling](https://docs.sqlalchemy.org/en/20/core/pooling.html)
- Mike Bayer, "SQLAlchemy" in *The Architecture of Open Source Applications, Volume II* (2012), [aosabook.org](https://aosabook.org/en/v2/sqlalchemy.html).
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on transactions.
- Martin Fowler, *Patterns of Enterprise Application Architecture* (Addison-Wesley, 2002), on Unit of Work and Identity Map.
- Markus Winand, *SQL Performance Explained* (2012), [use-the-index-luke.com](https://use-the-index-luke.com/).
