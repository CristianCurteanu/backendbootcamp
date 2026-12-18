---
title: "Pagination, Filtering and Conditional Requests"
linkTitle: "Pagination, Filtering and ETags"
description: "Design list endpoints that stay correct and fast: offset versus keyset cursors, allow-listed filters, Link headers, ETags, 304 responses and If-Match."
weight: 2
---

{{< part "concept" "A list endpoint is a contract about stability" >}}

Returning "all rows" works on a developer laptop and fails in production, either by timing out or by exhausting memory. Every list endpoint needs **pagination**, **filtering** and **sorting**, and each has a design choice that affects correctness and performance.

**Offset pagination** (`?page=3&size=20`, `LIMIT 20 OFFSET 40`) is simple and lets users jump to a page. It has two flaws. The database must **read and discard** all skipped rows, so deep pages get slower (`OFFSET 1000000` scans a million rows). And the result is **unstable** when data changes between requests: if a row is inserted while the client reads page 1, the last row of page 1 reappears at the top of page 2 (a duplicate), and a deletion makes a row vanish (a skip).

**Keyset (cursor) pagination** (`?after=<cursor>`) remembers the sort key of the last row seen and asks for rows **after** it: `WHERE (created_at, id) < (:ts, :id) ORDER BY created_at DESC, id DESC LIMIT 20`. With an index on the sort columns the cost is the same for every page, and inserts or deletes elsewhere do not cause duplicates or skips. The price is that you cannot jump to page 50, and the sort must be **total** (a unique tie-breaker such as `id`). Cursors should be **opaque** (base64 of a small JSON or a signed token), so clients cannot depend on their structure.

**Filtering and sorting** accept user input that ends up in SQL, so use an **allow-list**: a dictionary of permitted filter names mapped to columns, and a set of sortable columns. Never interpolate a user-provided column name. Validate values with types, and cap the page size.

**Conditional requests** save bandwidth and prevent lost updates, using HTTP semantics rather than custom fields:

- The server sends an **`ETag`** (a validator for the current representation). The client repeats it as **`If-None-Match`**, and the server answers **`304 Not Modified`** with no body when nothing changed.
- For writes, the client sends **`If-Match`** with the ETag it read. If the resource changed since, the server answers **`412 Precondition Failed`**, which is optimistic concurrency without a custom version field. `428 Precondition Required` demands that clients send it.
- **`Cache-Control`** (`private`, `max-age`, `no-store`) and **`Vary`** tell browsers and proxies what may be cached and for whom.

```mermaid
flowchart LR
  C["client: GET /items?after=cursor"] --> S["server: WHERE (ts, id) < cursor ORDER BY ts DESC, id DESC LIMIT n+1"]
  S --> P["page + next cursor + Link header"]
  P --> E["ETag of the page"]
  E -->|"If-None-Match matches"| N["304, no body"]
```

{{< part "code" "A paged, filtered, cacheable list" >}}

### Data and an opaque cursor

A table of 500 items with timestamps (many sharing the same second, which is why a tie-breaker matters). The cursor is a URL-safe base64 JSON of the last row's sort key.

```python {output=auto}
import base64
import json
from datetime import datetime, timedelta, timezone

from flask import Flask, abort, jsonify, request, url_for
from werkzeug.datastructures import MultiDict
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import DateTime, Index, String, and_, or_, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

class Item(db.Model):
    __table_args__ = (Index("ix_item_created_id", "created_at", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(20))
    price_cents: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime)

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
db.init_app(app)

def encode_cursor(created_at, item_id):
    raw = json.dumps([created_at.isoformat(), item_id]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")

def decode_cursor(cursor):
    try:
        created, item_id = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        return datetime.fromisoformat(created), int(item_id)
    except (ValueError, TypeError, json.JSONDecodeError):
        abort(400, description="invalid cursor")

with app.app_context():
    db.create_all()
    start = datetime(2026, 1, 1)
    db.session.add_all([Item(name=f"item-{n:03}", category=("tools", "toys", "books")[n % 3], price_cents=100 + n * 7, created_at=start + timedelta(seconds=n // 5)) for n in range(500)])
    db.session.commit()
    print(db.session.scalar(select(db.func.count()).select_from(Item)), encode_cursor(start, 7))
```

### Keyset query with allow-listed filters

`page()` builds the query: allow-listed filters, a total order `(created_at DESC, id DESC)` and the keyset condition. It fetches `size + 1` rows to know whether another page exists without a `COUNT`.

```python {cont=true}
FILTERS = {"category": lambda v: Item.category == v, "max_price": lambda v: Item.price_cents <= int(v), "q": lambda v: Item.name.like(f"%{v}%")}
MAX_SIZE = 50

def page(args):
    args = MultiDict(args)
    size = min(max(args.get("size", 20, type=int), 1), MAX_SIZE)
    stmt = select(Item)
    for name, build in FILTERS.items():
        if name in args:
            try:
                stmt = stmt.where(build(args[name]))
            except ValueError:
                abort(400, description=f"invalid value for {name}")
    if "after" in args:
        created, item_id = decode_cursor(args["after"])
        stmt = stmt.where(or_(Item.created_at < created, and_(Item.created_at == created, Item.id < item_id)))
    rows = db.session.scalars(stmt.order_by(Item.created_at.desc(), Item.id.desc()).limit(size + 1)).all()
    has_more, rows = len(rows) > size, rows[:size]
    return rows, (encode_cursor(rows[-1].created_at, rows[-1].id) if has_more else None)

def as_dict(item):
    return {"id": item.id, "name": item.name, "category": item.category, "price_cents": item.price_cents}

with app.app_context():
    seen, cursor, pages = [], None, 0
    while True:
        rows, cursor = page({"size": 120} if cursor is None else {"size": 120, "after": cursor})
        seen += [r.id for r in rows]; pages += 1
        if cursor is None:
            break
    print("pages:", pages, "| rows:", len(seen), "| unique:", len(set(seen)), "| newest first:", seen[:3])
```

### Stability when data changes

While a client walks the pages, new items arrive. Keyset pagination continues from its cursor without duplicates. The same walk with offsets repeats rows, because the new rows shift everything down.

```python {cont=true}
def walk_offset(size, insert_after_first_page):
    ids, offset = [], 0
    while True:
        rows = db.session.scalars(select(Item).order_by(Item.created_at.desc(), Item.id.desc()).limit(size).offset(offset)).all()
        if not rows:
            return ids
        ids += [r.id for r in rows]
        offset += size
        if insert_after_first_page and offset == size:
            db.session.add_all([Item(name=f"new-{n}", category="tools", price_cents=1, created_at=datetime(2030, 1, 1, 0, 0, n)) for n in range(10)])
            db.session.commit()

def walk_keyset(size):
    ids, cursor, inserted = [], None, False
    while True:
        rows, cursor = page({"size": size, **({"after": cursor} if cursor else {})})
        ids += [r.id for r in rows]
        if not inserted:
            db.session.add_all([Item(name=f"late-{n}", category="tools", price_cents=1, created_at=datetime(2031, 1, 1, 0, 0, n)) for n in range(10)])
            db.session.commit(); inserted = True
        if cursor is None:
            return ids

with app.app_context():
    offset_ids = walk_offset(100, True)
    keyset_ids = walk_keyset(100)
    print("offset: rows", len(offset_ids), "unique", len(set(offset_ids)), "| duplicates:", len(offset_ids) - len(set(offset_ids)))
    print("keyset: rows", len(keyset_ids), "unique", len(set(keyset_ids)), "| duplicates:", len(keyset_ids) - len(set(keyset_ids)))
```

### The HTTP layer: Link header and filters

The route returns the page, a `Link: <...>; rel="next"` header and the next cursor in the body. The same step registers a small `/doc` resource for the `If-Match` example below, because all routes must exist before the first request. Unknown filters are ignored, and invalid values and cursors give `400`.

```python {cont=true}
@app.get("/items")
def list_items():
    rows, cursor = page(request.args)
    body = {"items": [as_dict(r) for r in rows], "next_cursor": cursor}
    response = jsonify(body)
    if cursor:
        next_args = {**request.args.to_dict(), "after": cursor}
        response.headers["Link"] = f'<{url_for("list_items", **next_args)}>; rel="next"'
    response.add_etag()
    response.cache_control.private = True
    response.cache_control.max_age = 30
    return response.make_conditional(request)

import hashlib

DOC = {"title": "draft", "rev": 1}

def doc_etag():
    return '"' + hashlib.sha256(json.dumps(DOC, sort_keys=True).encode()).hexdigest()[:12] + '"'

@app.put("/doc")
def put_doc():
    if "If-Match" not in request.headers:
        return jsonify(error="send If-Match"), 428
    if request.headers["If-Match"] != doc_etag():
        return jsonify(error="the document changed"), 412
    DOC.update(request.get_json(), rev=DOC["rev"] + 1)
    response = jsonify(DOC)
    response.headers["ETag"] = doc_etag()
    return response

c = app.test_client()
first = c.get("/items?category=books&max_price=300&size=3")
print(first.status_code, [i["name"] for i in first.get_json()["items"]], "|", first.headers["Link"][:70] + "...")
second = c.get(first.headers["Link"].split("<")[1].split(">")[0])
print([i["name"] for i in second.get_json()["items"]], "| size capped at:", len(c.get("/items?size=9999").get_json()["items"]))
print(c.get("/items?after=garbage").status_code, c.get("/items?max_price=abc").status_code, c.get("/items?sort=password").status_code)
```

### ETags: 304 and If-Match

A repeated request with `If-None-Match` returns `304` with an empty body. For updates, `If-Match` protects against lost updates: the second writer sends a stale tag and receives `412`.

```python {cont=true}
tag = first.headers["ETag"]
cached = c.get("/items?category=books&max_price=300&size=3", headers={"If-None-Match": tag})
print(tag != "", cached.status_code, len(cached.get_data()))

mine = doc_etag()
print(c.put("/doc", json={"title": "x"}).status_code, c.put("/doc", json={"title": "mine"}, headers={"If-Match": mine}).status_code, c.put("/doc", json={"title": "theirs"}, headers={"If-Match": mine}).status_code)
```

```text {filename="Output"}
500 WyIyMDI2LTAxLTAxVDAwOjAwOjAwIiwgN10
pages: 10 | rows: 500 | unique: 500 | newest first: [500, 499, 498]
offset: rows 510 unique 500 | duplicates: 10
keyset: rows 510 unique 510 | duplicates: 0
200 ['item-026', 'item-023', 'item-020'] | </items?category=books&max_price=300&size=3&after=WyIyMDI2LTAxLTAxVDAw...
['item-017', 'item-014', 'item-011'] | size capped at: 50
400 400 200
True 304 0
428 200 412
```

### Read the results

- Walking all pages with a cursor visited every row exactly once, newest first, and the page size was capped at 50. Rows that share a timestamp were ordered by `id`, so the order was total and nothing was skipped.
- During the walk, new rows arrived. The offset walk **repeated** ten rows, because the inserted rows pushed existing rows onto the next page, while the keyset walk had no duplicates, since each cursor said "after this row".
- The filtered request returned the matching books, with a `Link: rel="next"` header, and following it gave the next page. Invalid cursors and filter values gave `400`, and an unknown parameter such as `sort` was ignored and never reached SQL.
- The ETag round trip returned `304` with an empty body. In the `If-Match` flow, a missing header got `428`, the first writer succeeded, and the second writer with the stale tag got `412`.

{{< part "ops" "List endpoints at scale" >}}

- **Index the sort and filter columns**, as a composite index in the same order as `ORDER BY` (here `created_at, id`). Verify with `EXPLAIN` that the query uses it and does not sort in memory.
- **Avoid `COUNT(*)` on every page.** Counting millions of rows is expensive. Offer `has_more` or an approximate total, and compute exact totals only on request or in the background.
- **Cap everything**: page size, filter list length, `LIKE` patterns (leading wildcards cannot use an index; use full-text search or trigram indexes), and total request time.
- **Make cursors expire or sign them** if they carry anything sensitive, and treat them as untrusted input: validate the shape, and never put them directly into SQL.
- **Document the guarantees.** State the default and maximum page size, the sort order and whether results are stable, so that clients do not build on accidental behavior.
- **Cache with care.** `Cache-Control: private` for user-specific data, `Vary` for headers that change the response (`Accept-Language`, `Authorization`), and short `max-age` with ETags for lists. A shared cache must not store personalised responses.
- **Require preconditions on risky updates.** Return `428` when `If-Match` is missing for resources where lost updates matter, and use the same ETag generation for GET and PUT (strong validators, or a version column).
- **Export big result sets differently.** For full exports, use an asynchronous job that writes a file, or a streaming response with a server-side cursor, not a page loop through the API.

| Symptom | Likely cause | First action |
|---|---|---|
| Deep pages get slow | Large `OFFSET` scans skipped rows | Switch to keyset pagination with a composite index |
| Clients see duplicates or gaps | Offset pagination on changing data, or a non-unique sort | Use keyset with a unique tie-breaker |
| The list endpoint is the slowest query | Missing index, unbounded size, or `COUNT(*)` per request | Index the sort, cap the size, drop the count |
| `304` never happens | ETag changes on every request (timestamps in the body) | Compute the ETag from stable content, and send validators consistently |

{{< part "impact" "What you can do now" >}}

- Choose between offset and keyset pagination, and build opaque cursors with a total order.
- Allow-list filters and sorting so that user input never reaches SQL as an identifier.
- Use ETags, `If-None-Match` and `If-Match` to save bandwidth and prevent lost updates.

{{< callout type="exercise" title="Exercise: Cursor over a list" >}}
Write a function `paginate(items, size, after=None)` for a list of dictionaries sorted by descending `id` (unique integers). It must return `(page, next_after)` where `next_after` is the id of the last item on the page, or `None` when there are no more items, and `after` means "only items with a smaller id". Walk a list of 25 items with size 10 and check that the pages have 10, 10 and 5 items, that no id repeats, and that inserting a new item with a larger id between the first and second request does not change what the second page returns.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def paginate(items, size, after=None):
    candidates = [i for i in items if after is None or i["id"] < after]
    page = candidates[:size]
    has_more = len(candidates) > size
    return page, (page[-1]["id"] if has_more else None)

items = [{"id": n} for n in range(25, 0, -1)]
first, cursor = paginate(items, 10)
items.insert(0, {"id": 100})                       # a new, larger id arrives mid-walk
second, cursor2 = paginate(items, 10, cursor)
third, cursor3 = paginate(items, 10, cursor2)
assert [len(first), len(second), len(third)] == [10, 10, 5] and cursor3 is None
seen = [i["id"] for i in first + second + third]
assert len(seen) == len(set(seen)) == 25 and 100 not in seen
assert [i["id"] for i in second] == list(range(15, 5, -1))
```

</details>

{{< quiz id="fl52a" q="Why does keyset pagination avoid duplicates while offset pagination does not?" options="Each page starts after the last seen sort key, not at a position that shifts when rows are inserted|It reads fewer columns|It uses a cache" answer="0" explain="An offset is a position, and inserts move positions. A key condition such as created_at < cursor keeps pointing at the same place in the order." >}}

{{< quiz id="fl52b" q="What status code do you return when If-Match does not match the current ETag?" options="412 Precondition Failed|304 Not Modified|404 Not Found" answer="0" explain="412 tells the client that its precondition failed, so its copy is stale. It must reload and decide how to merge." >}}

**Further reading**

- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html), sections on conditional requests (ETag, If-Match, If-None-Match) and [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111.html)
- [RFC 8288: Web Linking](https://www.rfc-editor.org/rfc/rfc8288.html) (the Link header)
- [Flask documentation: API reference for Response](https://flask.palletsprojects.com/en/stable/api/#flask.Response.make_conditional)
- Markus Winand, [*We need tool support for keyset pagination*](https://use-the-index-luke.com/no-offset) and *SQL Performance Explained* (2012).
- Arnaud Lauret, *The Design of Web APIs*, 2nd edition (Manning, 2024), the chapters on collections and caching.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on indexes and secondary indexes.
