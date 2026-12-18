---
title: "Async SQLAlchemy and Sessions"
linkTitle: "Async SQLAlchemy and Sessions"
description: "Connect FastAPI to a database with async SQLAlchemy 2: engine in the lifespan, a session per request, typed models, eager loading and counting queries."
weight: 1
---

{{< part "concept" "One engine per process, one session per request" >}}

SQLAlchemy has two layers that you should keep apart:

- The **engine** owns a **connection pool**. It is expensive, thread-safe and meant to live as long as the process. Create it once, in the `lifespan`.
- A **session** is a short-lived **unit of work**. It tracks the objects you load or add, sends changes to the database when you flush or commit, and holds one connection while a transaction is open. It is cheap, and it must **not** be shared between requests or tasks.

In FastAPI the pairing is natural: the lifespan creates the engine and a `async_sessionmaker`, and a **yield dependency** gives each request its own `AsyncSession` and closes it afterwards.

Async SQLAlchemy needs an **async driver**: `asyncpg` for PostgreSQL, `aiosqlite` for SQLite, `aiomysql` for MySQL. In an async session, every database operation is awaited: `await session.execute(...)`, `await session.commit()`.

One trap catches almost everyone. In synchronous SQLAlchemy, touching `author.books` quietly runs a **lazy load** query. In async code a lazy load cannot happen, because it would need to await inside an attribute access, and you get `MissingGreenlet`. The fix is to **load relationships explicitly** with `selectinload` or `joinedload`. This forces you to see your queries, which is a good thing, because the same habit prevents the **N+1 query problem**: one query for the list plus one per row.

```mermaid
flowchart LR
  L["lifespan: engine + sessionmaker"] --> D["dependency: AsyncSession per request"]
  D --> E["endpoint: await session.execute(...)"]
  E --> C["commit or rollback, then close"]
```

{{< part "code" "Models, sessions and queries" >}}

### Models and an engine

Declare typed models with `Mapped` and `mapped_column`. The engine uses a file database so the example runs anywhere. In production you would pass a PostgreSQL URL from your settings.

```python {output=auto}
import asyncio
import tempfile
from pathlib import Path
from sqlalchemy import ForeignKey, String, event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, selectinload

class Base(DeclarativeBase):
    pass

class Author(Base):
    __tablename__ = "authors"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    books: Mapped[list["Book"]] = relationship(back_populates="author")

class Book(Base):
    __tablename__ = "books"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    author_id: Mapped[int] = mapped_column(ForeignKey("authors.id"))
    author: Mapped[Author] = relationship(back_populates="books")

folder = tempfile.mkdtemp()
engine = create_async_engine(f"sqlite+aiosqlite:///{Path(folder) / 'library.db'}")
Session = async_sessionmaker(engine, expire_on_commit=False)

queries: list[str] = []

@event.listens_for(engine.sync_engine, "before_cursor_execute")
def count_queries(conn, cursor, statement, parameters, context, executemany):
    queries.append(statement.split()[0])

async def create_schema():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

asyncio.run(create_schema())
print(sorted(Base.metadata.tables))
```

### Query with a session

`select()` builds the statement, `session.execute` runs it, and `scalars()` unwraps the objects. Commit when the unit of work is complete.

```python {cont=true}
async def seed():
    async with Session() as session:
        ada = Author(name="Ada", books=[Book(title="Notes"), Book(title="Engines")])
        bo = Author(name="Bo", books=[Book(title="Rust")])
        session.add_all([ada, bo])
        await session.commit()

async def titles():
    async with Session() as session:
        result = await session.execute(select(Book.title).order_by(Book.title))
        return result.scalars().all()

queries.clear()
asyncio.run(seed())
print(asyncio.run(titles()))
```

### Lazy loading fails, and N+1 is visible

Reading `author.books` without loading it raises an error in async code. Loading each author's books one by one is the N+1 pattern. `selectinload` fetches all of them with one extra query.

```python {cont=true}
from sqlalchemy.exc import StatementError

async def lazy_access():
    async with Session() as session:
        author = (await session.execute(select(Author).where(Author.name == "Ada"))).scalar_one()
        try:
            return len(author.books)
        except StatementError as error:        # SQLAlchemy wraps the original error
            return type(error.orig).__name__

async def n_plus_one():
    async with Session() as session:
        authors = (await session.execute(select(Author))).scalars().all()
        total = 0
        for author in authors:
            rows = await session.execute(select(Book).where(Book.author_id == author.id))   # one query per author
            total += len(rows.scalars().all())
        return total

async def eager():
    async with Session() as session:
        authors = (await session.execute(select(Author).options(selectinload(Author.books)))).scalars().all()
        return sum(len(a.books) for a in authors)

print(asyncio.run(lazy_access()))
queries.clear()
print(asyncio.run(n_plus_one()), "queries:", len(queries))
queries.clear()
print(asyncio.run(eager()), "queries:", len(queries))
```

### The session in FastAPI

The lifespan owns the engine. A yield dependency gives every request its own session, and Pydantic models read ORM objects with `from_attributes`.

```python {cont=true}
from contextlib import asynccontextmanager
from typing import Annotated, AsyncIterator
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield                       # the engine already exists in this example; close it at shutdown
    await engine.dispose()

app = FastAPI(lifespan=lifespan)

async def get_session() -> AsyncIterator[AsyncSession]:
    async with Session() as session:
        yield session

DbSession = Annotated[AsyncSession, Depends(get_session)]

class BookRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str

class AuthorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    books: list[BookRead]

class AuthorCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)

@app.get("/authors", response_model=list[AuthorRead])
async def list_authors(session: DbSession):
    result = await session.execute(select(Author).options(selectinload(Author.books)).order_by(Author.id))
    return result.scalars().all()

@app.post("/authors", response_model=AuthorRead, status_code=201)
async def create_author(body: AuthorCreate, session: DbSession):
    author = Author(name=body.name)
    session.add(author)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "author name already exists")
    await session.refresh(author, ["books"])
    return author

with TestClient(app) as client:
    print([(a["name"], len(a["books"])) for a in client.get("/authors").json()])
    print(client.post("/authors", json={"name": "Cy"}).json())
    print(client.post("/authors", json={"name": "Cy"}).status_code)
```

```text {filename="Output"}
['authors', 'books']
['Engines', 'Notes', 'Rust']
MissingGreenlet
3 queries: 3
3 queries: 2
[('Ada', 2), ('Bo', 1)]
{'id': 3, 'name': 'Cy', 'books': []}
409
```

### Read the results

- Reading `author.books` without loading it raised `MissingGreenlet` (wrapped in a `StatementError`). Async SQLAlchemy refuses to hide a query.
- The N+1 version issued one query for the list plus one per author, while `selectinload` issued two queries in total, whatever the number of authors.
- The endpoint returned authors with their books through the response model, and a duplicate name produced a 409, with the session rolled back, instead of a 500.

{{< part "ops" "Running sessions in production" >}}

- **Size the pool.** The default is 5 connections plus 10 overflow per process. With 4 workers that is up to 60 connections, which can exceed a PostgreSQL limit of 100 when you deploy twice at once. Set `pool_size`, `max_overflow` and `pool_timeout` deliberately, and consider PgBouncer.
- **Use `pool_pre_ping=True`.** It tests a connection before use, so a connection dropped by a firewall or a database restart does not produce an error on a real request. Set `pool_recycle` below your network's idle timeout.
- **`expire_on_commit=False` for APIs.** By default a commit expires all loaded attributes, and reading them triggers a refresh, which fails in async code. Turning expiry off lets you serialize objects after the commit, but remember that the data may be stale.
- **Do not hold a connection while waiting.** A session checks out a connection when it starts a transaction. Do slow external calls before opening the session or after closing it.
- **Count queries in tests.** The `before_cursor_execute` listener above lets a test assert "this endpoint runs at most 3 queries", which catches N+1 regressions early.
- **Migrations are not `create_all`.** `create_all` is for tests. Use Alembic for real schema changes, reviewed like code, and applied before the new version starts.
- **Log slow queries.** Enable the database's slow query log, and add SQLAlchemy `echo` only in development.

| Symptom | Likely cause | First action |
|---|---|---|
| `MissingGreenlet` | Lazy load in async code | `selectinload` or `joinedload` |
| `QueuePool limit ... reached` | Sessions held too long or pool too small | Shorten sessions, tune the pool |
| `too many connections` on deploy | Pool size times workers times instances | Reduce the pool, add a pooler |
| Random "connection closed" errors | Stale pooled connections | `pool_pre_ping`, `pool_recycle` |

{{< part "impact" "What you can do now" >}}

- Set up async SQLAlchemy with an engine in the lifespan and a session per request.
- Recognize and fix lazy loading errors and the N+1 pattern, and count queries in tests.
- Map ORM objects to response models, and turn integrity errors into HTTP conflicts.
- Size pools and plan migrations for production.

{{< callout type="exercise" title="Exercise: A tags endpoint with a query budget" >}}
Add a `Tag` model (`id`, `name` unique) and a many-to-many link to `Book` through an association table `book_tags`. Seed two books with tags. Write `GET /books-with-tags` that returns each book with its tag names, using `selectinload`. Count the queries issued during the request and check that there are **at most 3** whatever the number of books (one for books, one for the link and tags). Verify by running it with 2 books and again with 20.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import asyncio
import tempfile
from pathlib import Path
from sqlalchemy import Column, ForeignKey, String, Table, event, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, selectinload

class Base(DeclarativeBase):
    pass

book_tags = Table("book_tags", Base.metadata,
    Column("book_id", ForeignKey("books.id"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id"), primary_key=True))

class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(30), unique=True)

class Book(Base):
    __tablename__ = "books"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    tags: Mapped[list[Tag]] = relationship(secondary=book_tags)

engine = create_async_engine(f"sqlite+aiosqlite:///{Path(tempfile.mkdtemp()) / 't.db'}")
Session = async_sessionmaker(engine, expire_on_commit=False)
statements: list[str] = []

@event.listens_for(engine.sync_engine, "before_cursor_execute")
def record(conn, cursor, statement, parameters, context, executemany):
    statements.append(statement)

async def setup(count: int):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with Session() as session:
        red, blue = Tag(name="red"), Tag(name="blue")
        session.add_all([Book(title=f"b{i}", tags=[red, blue] if i % 2 else [red]) for i in range(count)])
        await session.commit()

async def books_with_tags():
    async with Session() as session:
        result = await session.execute(select(Book).options(selectinload(Book.tags)).order_by(Book.id))
        return [(b.title, sorted(t.name for t in b.tags)) for b in result.scalars()]

for count in (2, 20):
    asyncio.run(setup(count))
    statements.clear()
    rows = asyncio.run(books_with_tags())
    assert len(rows) == count and rows[0][1] == ["red"] and rows[1][1] == ["blue", "red"]
    assert len(statements) <= 3, (count, len(statements))
asyncio.run(engine.dispose())
```

</details>

{{< quiz id="fa13a" q="Why does reading an unloaded relationship raise MissingGreenlet in async SQLAlchemy?" options="A lazy load would need to run a query inside a plain attribute access|The relationship does not exist|Async sessions cannot read relationships" answer="0" explain="A lazy load needs I/O during attribute access, which cannot be awaited. Load relationships explicitly with selectinload or joinedload." >}}

{{< quiz id="fa13b" q="How many sessions should be shared between concurrent requests?" options="None, each request gets its own|One per process|One per worker thread pool" answer="0" explain="A session is a short-lived unit of work and is not safe to share between tasks. Share the engine and its pool instead." >}}

**Further reading**

- [SQLAlchemy 2: Asynchronous I/O (asyncio)](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html)
- [SQLAlchemy: Relationship loading techniques](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html)
- [SQLAlchemy: Connection pooling](https://docs.sqlalchemy.org/en/20/core/pooling.html)
- [FastAPI: SQL databases](https://fastapi.tiangolo.com/tutorial/sql-databases/)
- Mike Bayer, ed., *The Architecture of Open Source Applications*, volume 2, chapter on SQLAlchemy (free at [aosabook.org](https://aosabook.org/en/v2/sqlalchemy.html)).
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapters on storage and transactions.
