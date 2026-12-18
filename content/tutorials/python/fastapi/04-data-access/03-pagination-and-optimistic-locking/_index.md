---
title: "Pagination and Optimistic Locking"
linkTitle: "Pagination and Optimistic Locking"
description: "Paginate large collections with stable keyset cursors, whitelist sorting, and protect concurrent edits with version columns, ETag and If-Match."
weight: 3
---

{{< part "concept" "Two problems every list-and-edit API has" >}}

**Problem 1: returning big lists.** A collection with millions of rows cannot be returned at once. The client needs it in pages. There are two ways to page:

- **Offset pagination** (`?page=3&size=20`, SQL `LIMIT 20 OFFSET 40`). It is easy and lets users jump to page 50, but it has two costs. The database must **skip** all earlier rows, so deep pages get slower. And if rows are inserted or deleted between requests, items are **repeated or skipped**.
- **Keyset (cursor) pagination** (`?after=<cursor>&limit=20`, SQL `WHERE id < :last_id ORDER BY id DESC LIMIT 20`). The cursor remembers the last row seen. It uses an index, so every page costs the same, and results are **stable** under inserts. The price: no jumping to an arbitrary page.

**Problem 2: two people edit the same record.** A reads a document, B reads the same document, A saves, B saves, and A's change is silently lost. **Optimistic locking** solves this without holding database locks while users think. Each row has a **version**. A write says "update this row **only if the version is still 3**". If someone else changed it, the update matches zero rows, and the server answers with an error so the client can reload and retry.

HTTP has standard headers for this. The server sends an **`ETag`** (the version) on reads. The client sends **`If-Match: "3"`** on updates. A mismatch gives **412 Precondition Failed**, and a missing header on an API that requires it gives **428 Precondition Required**.

```mermaid
sequenceDiagram
  participant A as Client A
  participant B as Client B
  participant S as Server
  A->>S: GET note (ETag 1)
  B->>S: GET note (ETag 1)
  A->>S: PUT If-Match 1
  S-->>A: 200, ETag 2
  B->>S: PUT If-Match 1
  S-->>B: 412 Precondition Failed
```

{{< part "code" "Stable pages and safe edits" >}}

### A model and some data

A `Note` has an auto-incrementing id, which gives a stable order, and a `version` for optimistic locking. The mapper increments the version on every update.

```python {output=auto}
import asyncio
import tempfile
from pathlib import Path
from contextlib import asynccontextmanager
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class Note(Base):
    __tablename__ = "notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}

engine = create_async_engine(f"sqlite+aiosqlite:///{Path(tempfile.mkdtemp()) / 'notes.db'}")
Session = async_sessionmaker(engine, expire_on_commit=False)

async def setup(count: int = 12):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with Session() as session:
        session.add_all([Note(title=f"note {i}") for i in range(1, count + 1)])
        await session.commit()

asyncio.run(setup())
print("seeded")
```

### Offset pages drift when data changes

Read page 1 (newest first), insert a new note, then read page 2. One note appears on both pages.

```python {cont=true}
async def offset_page(offset: int, size: int):
    async with Session() as session:
        rows = await session.execute(select(Note.title).order_by(Note.id.desc()).offset(offset).limit(size))
        return rows.scalars().all()

async def insert(title: str):
    async with Session() as session:
        session.add(Note(title=title))
        await session.commit()

async def offset_drift():
    first = await offset_page(0, 4)
    await insert("note 13")
    second = await offset_page(4, 4)
    return first, second

first, second = asyncio.run(offset_drift())
print(first)
print(second, "repeated:", sorted(set(first) & set(second)))
```

### Keyset pagination with an opaque cursor

The cursor holds the last id seen, encoded so that clients treat it as opaque. The query uses `id < :last_id`, so an insert at the top cannot shift the following pages.

```python {cont=true}
import base64
import json
from typing import Annotated
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.testclient import TestClient

def encode_cursor(last_id: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"id": last_id}).encode()).decode()

def decode_cursor(cursor: str) -> int:
    try:
        return int(json.loads(base64.urlsafe_b64decode(cursor.encode()))["id"])
    except Exception:
        raise HTTPException(400, "invalid cursor")

async def get_session():
    async with Session() as session:
        yield session

Db = Annotated[AsyncSession, Depends(get_session)]
app = FastAPI()

@app.get("/notes")
async def list_notes(db: Db, after: str | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 5):
    query = select(Note).order_by(Note.id.desc()).limit(limit + 1)      # one extra row tells us if there is more
    if after:
        query = query.where(Note.id < decode_cursor(after))
    rows = (await db.execute(query)).scalars().all()
    page, more = rows[:limit], len(rows) > limit
    return {"items": [{"id": n.id, "title": n.title} for n in page],
            "next": encode_cursor(page[-1].id) if more and page else None}

client = TestClient(app)
page = client.get("/notes?limit=4").json()
print([n["id"] for n in page["items"]], bool(page["next"]))
asyncio.run(insert("note 14"))
page2 = client.get(f"/notes?limit=4&after={page['next']}").json()
print([n["id"] for n in page2["items"]])
print(client.get("/notes?after=garbage").status_code)
```

### Sorting that cannot be abused

Never put a client-supplied column name straight into a query. Map allowed names to real columns.

```python {cont=true}
SORTABLE = {"id": Note.id, "title": Note.title}

@app.get("/notes-sorted")
async def sorted_notes(db: Db, sort: str = "id", order: str = "asc", limit: int = 3):
    column = SORTABLE.get(sort)
    if column is None or order not in {"asc", "desc"}:
        raise HTTPException(422, f"sort must be one of {sorted(SORTABLE)} and order asc or desc")
    clause = column.asc() if order == "asc" else column.desc()
    rows = (await db.execute(select(Note.id, Note.title).order_by(clause, Note.id).limit(limit))).all()
    return [{"id": r.id, "title": r.title} for r in rows]

print([n["id"] for n in client.get("/notes-sorted?sort=title&order=desc").json()])
print(client.get("/notes-sorted?sort=password").status_code)
```

### Optimistic locking in the ORM

With `version_id_col`, SQLAlchemy adds `AND version = :old` to every update. If another session changed the row, the update matches nothing and raises `StaleDataError`.

```python {cont=true}
from sqlalchemy.orm.exc import StaleDataError

async def concurrent_edits():
    async with Session() as a, Session() as b:
        note_a = await a.get(Note, 1)
        note_b = await b.get(Note, 1)           # both see version 1
        note_a.title = "edited by A"
        await a.commit()
        note_b.title = "edited by B"
        try:
            await b.commit()
        except StaleDataError:
            await b.rollback()
            return "B was rejected, A's change is kept"

print(asyncio.run(concurrent_edits()))
```

### ETag and If-Match over HTTP

A read returns the version as an `ETag`. An update must send `If-Match`. The `UPDATE` itself checks the version, so the check and the write are one atomic step.

```python {cont=true}
from fastapi import Header, Response
from pydantic import BaseModel

class NoteUpdate(BaseModel):
    title: str

@app.get("/notes/{note_id}")
async def get_note(note_id: int, db: Db, response: Response):
    note = await db.get(Note, note_id)
    if note is None:
        raise HTTPException(404, "note not found")
    response.headers["ETag"] = f'"{note.version}"'
    return {"id": note.id, "title": note.title}

@app.put("/notes/{note_id}")
async def put_note(note_id: int, body: NoteUpdate, db: Db, response: Response,
                   if_match: Annotated[str | None, Header()] = None):
    if if_match is None:
        raise HTTPException(428, "If-Match header is required")
    expected = if_match.strip('"')
    result = await db.execute(
        update(Note).where(Note.id == note_id, Note.version == int(expected) if expected.isdigit() else False)
        .values(title=body.title, version=Note.version + 1))
    await db.commit()
    if result.rowcount == 0:
        exists = await db.get(Note, note_id)
        raise HTTPException(412 if exists else 404, "version mismatch" if exists else "note not found")
    response.headers["ETag"] = f'"{int(expected) + 1}"'
    return {"id": note_id, "title": body.title}

read = client.get("/notes/2")
etag = read.headers["etag"]
print(read.json(), etag)
print(client.put("/notes/2", json={"title": "mine"}).status_code)
ok = client.put("/notes/2", json={"title": "mine"}, headers={"If-Match": etag})
print(ok.status_code, ok.headers["etag"])
print(client.put("/notes/2", json={"title": "stale"}, headers={"If-Match": etag}).status_code)
asyncio.run(engine.dispose())
```

```text {filename="Output"}
seeded
['note 12', 'note 11', 'note 10', 'note 9']
['note 9', 'note 8', 'note 7', 'note 6'] repeated: ['note 9']
[13, 12, 11, 10] True
[9, 8, 7, 6]
400
[9, 8, 7]
422
B was rejected, A's change is kept
{'id': 2, 'title': 'note 2'} "1"
428
200 "2"
412
```

### Read the results

- Offset paging repeated `note 9`: after an insert at the top, every item moved down by one position, so page 2 started with the last item of page 1.
- The cursor pages followed on from the last id, with no repeat, although a new note was inserted between the two requests.
- The ORM rejected the second concurrent edit with `StaleDataError`, so the first change survived.
- Over HTTP, no header gave `428`, a correct `If-Match` gave `200` with a new `ETag`, and the old tag gave `412`.

{{< part "ops" "Pagination and locking in production" >}}

- **Index the sort key.** Keyset pagination is fast only if `ORDER BY` columns are covered by an index. For sorting on a non-unique column (such as `created_at`), include a unique tie-breaker (`id`) in both the `ORDER BY` and the cursor condition: `WHERE (created_at, id) < (:t, :id)`.
- **Cap page size.** Always enforce a maximum `limit`. Otherwise `limit=1000000` is a denial-of-service request.
- **Counting is expensive.** `COUNT(*)` on a large table can be slow. Return a `next` cursor instead of totals, or an approximate count, unless the product really needs the exact total.
- **Sign or validate cursors.** Cursors are client input. Decode them defensively, return 400 for bad ones, and if a cursor encodes filters, sign it with an HMAC so it cannot be altered.
- **Whitelist sort and filter fields.** Map public names to columns. Never use `getattr(Model, user_input)` or string-built SQL.
- **Version in the response too.** Clients that cannot read headers easily (some frontends) benefit from a `version` field in the body, and an `If-Match` that accepts it.
- **Handle `412` in clients.** The client should reload, show the conflict, and retry. Do not auto-retry a write with the old version.
- **Choose the right lock.** Use optimistic locking when conflicts are rare and users edit slowly. Use `SELECT ... FOR UPDATE` or an atomic update when conflicts are frequent and edits are short.

| Symptom | Likely cause | First action |
|---|---|---|
| Duplicate or missing items between pages | Offset paging on changing data | Keyset pagination |
| Deep pages get slower and slower | Large `OFFSET` | Keyset pagination with an index |
| Users overwrite each other's edits | No version check | `version_id_col` and `If-Match` |
| Cursor returns the same page forever | Cursor not advancing past ties | Add a unique tie-breaker |

{{< part "impact" "What you can do now" >}}

- Choose between offset and keyset pagination, and build opaque cursors with a tie-breaker.
- Whitelist sorting fields so clients cannot reach arbitrary columns.
- Prevent lost edits with versions, `ETag`, `If-Match`, 412 and 428.
- Decide between optimistic locking, atomic updates and row locks.

{{< callout type="exercise" title="Exercise: Cursor over two sort keys" >}}
Create a `Post` model with `id`, `score` (integer) and `title`. Seed posts so that several share the same `score`. Write `GET /posts?after=...&limit=...` that orders by `score` descending and then `id` descending, and pages with a cursor holding `(score, id)`. The page condition is `(score < s) OR (score = s AND id < i)`. Check that walking all pages with `limit=3` returns every post exactly once, in the expected order.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import asyncio
import base64
import json
import tempfile
from pathlib import Path
from typing import Annotated
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    score: Mapped[int]
    title: Mapped[str]

engine = create_async_engine(f"sqlite+aiosqlite:///{Path(tempfile.mkdtemp()) / 'p.db'}")
Session = async_sessionmaker(engine, expire_on_commit=False)

async def setup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with Session() as session:
        session.add_all([Post(score=s, title=f"p{i}") for i, s in enumerate([5, 3, 5, 1, 3, 5, 2, 3], 1)])
        await session.commit()

asyncio.run(setup())

async def get_session():
    async with Session() as session:
        yield session

app = FastAPI()

def enc(score, post_id):
    return base64.urlsafe_b64encode(json.dumps([score, post_id]).encode()).decode()

@app.get("/posts")
async def posts(db: Annotated[AsyncSession, Depends(get_session)], after: str | None = None, limit: int = 3):
    query = select(Post).order_by(Post.score.desc(), Post.id.desc()).limit(limit + 1)
    if after:
        score, post_id = json.loads(base64.urlsafe_b64decode(after.encode()))
        query = query.where(or_(Post.score < score, and_(Post.score == score, Post.id < post_id)))
    rows = (await db.execute(query)).scalars().all()
    page, more = rows[:limit], len(rows) > limit
    return {"items": [p.id for p in page], "next": enc(page[-1].score, page[-1].id) if more else None}

client = TestClient(app)
seen, cursor = [], None
while True:
    url = "/posts?limit=3" + (f"&after={cursor}" if cursor else "")
    body = client.get(url).json()
    seen += body["items"]
    cursor = body["next"]
    if not cursor:
        break
assert seen == [6, 3, 1, 8, 5, 2, 7, 4], seen
assert sorted(seen) == list(range(1, 9))
asyncio.run(engine.dispose())
```

</details>

{{< quiz id="fa15a" q="Why can offset pagination repeat items?" options="Rows inserted before the current position shift later rows|The database caches pages|LIMIT is not exact" answer="0" explain="OFFSET counts rows from the start of the current result. If rows are added at the front, positions move, so an item can show up again on the next page." >}}

{{< quiz id="fa15b" q="Which status code means the If-Match version no longer matches?" options="412 Precondition Failed|404 Not Found|301 Moved Permanently" answer="0" explain="412 tells the client that a precondition in its request headers was not met, so the resource was changed by someone else." >}}

**Further reading**

- [RFC 9110: Conditional requests, ETag and If-Match](https://www.rfc-editor.org/rfc/rfc9110.html#name-conditional-requests)
- [RFC 6585: 428 Precondition Required](https://www.rfc-editor.org/rfc/rfc6585.html#section-3)
- [SQLAlchemy: Configuring a version counter](https://docs.sqlalchemy.org/en/20/orm/versioning.html)
- [Use The Index, Luke: Paging through results](https://use-the-index-luke.com/sql/partial-results/fetch-next-page)
- Markus Winand, *SQL Performance Explained* (self-published, 2012), the chapter on partial results.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), on write skew, lost updates and compare-and-set.
