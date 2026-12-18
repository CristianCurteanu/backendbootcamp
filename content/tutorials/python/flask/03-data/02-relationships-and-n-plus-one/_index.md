---
title: "Relationships and the N+1 Problem"
linkTitle: "Relationships and N+1"
description: "Model one-to-many and many-to-many relationships, count queries per request, remove N+1 with selectinload and joinedload, and make lazy loading fail loudly."
weight: 2
---

{{< part "concept" "Lazy loading hides the cost of a loop" >}}

A relationship such as `book.author` or `author.books` looks like an attribute, but reading it can run a query. By default SQLAlchemy loads related objects **lazily**: the first access issues a `SELECT`. That is convenient and dangerous, because a loop over 100 books that reads `book.author.name` runs **1 query for the books plus 100 for the authors**. This is the **N+1 problem**. It does not show up in tests with three rows, and it can bring a production page to a halt.

You choose how related data is loaded with **loader strategies**, either on the relationship or per query with `.options(...)`:

| Strategy | SQL | Best for |
|---|---|---|
| `lazy="select"` (default) | One query per access | Rarely needed relationships |
| `joinedload` | `LEFT OUTER JOIN` in the same query | To-one relationships (`book.author`) |
| `selectinload` | A second `SELECT ... WHERE id IN (...)` | Collections (`author.books`), many-to-many |
| `subqueryload` | A second query with a subquery | Legacy; usually prefer `selectinload` |
| `raiseload` or `lazy="raise"` | Raises an error on lazy access | Catching N+1 in tests and development |
| `contains_eager` | Uses a join you wrote | When you also filter or sort on the joined table |

The rule of thumb is: **`joinedload` for many-to-one, `selectinload` for one-to-many and many-to-many**. Joining a collection multiplies rows (an author with 50 books returns 50 rows, each repeating the author columns), which makes joined collection loading wasteful and interacts badly with `LIMIT`. `selectinload` costs one extra, small query and returns each row once.

The deeper habit is to **measure**. Count the queries each endpoint runs, and set a budget in a test (`assert count <= 3`). The tools are a SQLAlchemy event listener on the engine (shown below), `echo=True` while developing, and in production, a slow query log plus tracing.

```mermaid
flowchart LR
  A["1 query: SELECT books"] --> B{"loop: book.author"}
  B -->|"lazy"| C["N queries: SELECT author WHERE id = ?"]
  B -->|"joinedload"| D["0 extra: author joined"]
  B -->|"selectinload"| E["1 extra: SELECT ... WHERE id IN (...)"]
```

{{< part "code" "Counting queries and fixing them" >}}

### Models with a one-to-many and a many-to-many

Books belong to one author and have many tags, through an association table. The seed creates 5 authors, 20 books and 4 tags, enough for N+1 to show up in the counts.

```python {output=auto}
from flask import Flask, jsonify
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import Column, ForeignKey, String, Table, event, select
from sqlalchemy.orm import DeclarativeBase, Mapped, joinedload, mapped_column, relationship, selectinload, raiseload, load_only

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

book_tags = Table("book_tags", Base.metadata,
    Column("book_id", ForeignKey("book.id"), primary_key=True),
    Column("tag_id", ForeignKey("tag.id"), primary_key=True))

class Author(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    books: Mapped[list["Book"]] = relationship(back_populates="author", cascade="all, delete-orphan")

class Tag(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(30))

class Book(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(80))
    author_id: Mapped[int] = mapped_column(ForeignKey("author.id"), index=True)
    author: Mapped[Author] = relationship(back_populates="books")
    tags: Mapped[list[Tag]] = relationship(secondary=book_tags)

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
db.init_app(app)
queries = []

with app.app_context():
    event.listen(db.engine, "before_cursor_execute", lambda conn, cur, statement, *a: queries.append(statement))
    db.create_all()
    tags = [Tag(label=name) for name in ("python", "web", "sql", "ops")]
    for a in range(5):
        author = Author(name=f"Author {a}")
        for b in range(4):
            author.books.append(Book(title=f"Book {a}-{b}", tags=tags[(a + b) % 4:(a + b) % 4 + 2]))
        db.session.add(author)
    db.session.commit()
    db.session.expunge_all()
    queries.clear()
    print(db.session.scalar(select(db.func.count()).select_from(Book)))
```

### A counting helper

`count_queries` runs a function, returns its result and the number of SQL statements it issued. The same helper becomes a test assertion later.

```python {cont=true}
def count_queries(work):
    queries.clear()
    with app.app_context():
        result = work()
        db.session.expunge_all()
    return result, len(queries)

def titles_naive():
    books = db.session.scalars(select(Book).order_by(Book.id)).all()
    return [f"{b.title} by {b.author.name}" for b in books]

rows, n = count_queries(titles_naive)
print("naive:", n, "queries for", len(rows), "books")
```

### Fix many-to-one with `joinedload`

One query joins the author. The counts drop from 21 to 1.

```python {cont=true}
def titles_joined():
    books = db.session.scalars(select(Book).options(joinedload(Book.author)).order_by(Book.id)).all()
    return [f"{b.title} by {b.author.name}" for b in books]

rows, n = count_queries(titles_joined)
print("joinedload:", n, "query")
```

### Fix collections with `selectinload`

Loading each author's books, and each book's tags, takes one query per level. A nested `selectinload` loads three levels in three queries. A joined load of the same collections would multiply rows.

```python {cont=true}
def authors_tree():
    authors = db.session.scalars(select(Author).options(selectinload(Author.books).selectinload(Book.tags)).order_by(Author.id)).all()
    return {a.name: sum(len(b.tags) for b in a.books) for a in authors}

def authors_naive():
    authors = db.session.scalars(select(Author).order_by(Author.id)).all()
    return {a.name: sum(len(b.tags) for b in a.books) for a in authors}

tree, n_tree = count_queries(authors_tree)
naive, n_naive = count_queries(authors_naive)
print("selectinload:", n_tree, "queries | naive:", n_naive, "queries | same result:", tree == naive)

from sqlalchemy.exc import InvalidRequestError

with app.app_context():
    stmt = select(Author).options(joinedload(Author.books)).order_by(Author.id)
    try:
        db.session.scalars(stmt).all()
    except InvalidRequestError as error:
        print("without unique():", type(error).__name__)
    authors = db.session.scalars(stmt).unique().all()
    rows = len(db.session.execute(select(Author.id).join(Author.books)).all())
    print("with unique():", len(authors), "authors, from", rows, "joined SQL rows")
    db.session.expunge_all()
```

### Make lazy loading fail loudly

`raiseload("*")` turns every unplanned lazy load into an error. This is the best N+1 detector: a view that forgets an eager option fails in a test, instead of going slow in production. `load_only` fetches just the columns you need.

```python {cont=true}
with app.app_context():
    books = db.session.scalars(select(Book).options(raiseload("*")).limit(1)).all()
    try:
        books[0].author
    except Exception as error:
        print(type(error).__name__, "-", str(error).split(" - ")[0][:70])
    slim = db.session.scalars(select(Book).options(load_only(Book.title), joinedload(Book.author).load_only(Author.name)).limit(1)).first()
    print(queries[-1].split("FROM")[0].replace("\n", " ").strip()[:110])
    db.session.expunge_all()
```

### A view with a query budget

The endpoint declares what it needs, and a test asserts the budget, so a regression in the loading strategy fails the build.

```python {cont=true}
@app.get("/books")
def books():
    stmt = select(Book).options(joinedload(Book.author), selectinload(Book.tags)).order_by(Book.id).limit(10)
    return jsonify([{"title": b.title, "author": b.author.name, "tags": [t.label for t in b.tags]} for b in db.session.scalars(stmt)])

queries.clear()
response = app.test_client().get("/books")
print(response.status_code, len(response.get_json()), "books in", len(queries), "queries")
assert len(queries) <= 3, "query budget exceeded"
```

```text {filename="Output"}
20
naive: 6 queries for 20 books
joinedload: 1 query
selectinload: 3 queries | naive: 26 queries | same result: True
without unique(): InvalidRequestError
with unique(): 5 authors, from 20 joined SQL rows
InvalidRequestError - 'Book.author' is not available due to lazy='raise'
SELECT book.id, book.title, book.author_id, author_1.id AS id_1, author_1.name
200 10 books in 2 queries
```

### Read the results

- The naive loop issued **6** queries for 20 books: one for the books and one for each of the 5 distinct authors, because the session's identity map reuses an author it has already loaded. With 20 distinct authors it would be 21. `joinedload` did the same work in **1** query.
- `selectinload` loaded authors, books and tags in **3** queries and returned the same data as the lazy version, which needed **26** queries (one per author, and one for the tags of every book).
- Joining a collection produced 20 SQL rows for 5 authors. SQLAlchemy refuses to return them until you call `.unique()` to merge the duplicates, which is the sign that `selectinload` is the better choice for collections.
- `raiseload("*")` turned the lazy `author` access into an error, which is how you catch N+1 early. `load_only` trimmed the `SELECT` to the columns that the view needs.
- The budgeted view returned ten books with their authors and tags in 2 queries (the join for authors and one `IN` query for tags), and the assertion would fail the build if that grew.

{{< part "ops" "Finding N+1 in a live system" >}}

- **Count queries per request.** Log the number and total time of queries for each request, as in the observability lesson, and alert when an endpoint's count grows with the size of the data. A count that depends on the number of rows is an N+1.
- **Enable `raiseload` in tests and staging.** Set `lazy="raise"` on relationships that should never load lazily, and opt in with `selectinload` where you need them. An error in CI is cheaper than a slow page.
- **Mind pagination with joined collections.** `LIMIT` applies to joined rows, not to parent objects, so SQLAlchemy has to wrap the query in a subquery. Use `selectinload` for collections on paginated lists.
- **Don't eager-load everything.** Loading every relationship on every query makes simple queries heavy. Declare the loading per use case, close to the view.
- **Use `EXPLAIN` and indexes.** Index foreign keys (PostgreSQL does not create them automatically), and read the plan for slow joins. `selectinload` uses `IN (...)` with batches of 500 values by default, which needs an index on the foreign key.
- **Beware of `len(author.books)` and `.count`.** Loading a whole collection to count it is wasteful. Use `select(func.count())` or a `column_property` for counts, and `lazy="dynamic"`-style queries for huge collections.
- **Protect the memory.** A big result set loaded into the session stays in memory until the request ends. Stream with `yield_per` for exports, and paginate for lists.

| Symptom | Likely cause | First action |
|---|---|---|
| The endpoint gets slower as data grows, with low CPU | N+1 queries over a relationship | Count queries, add `selectinload` or `joinedload` |
| `InvalidRequestError: The unique() method must be invoked` | A joined collection returned duplicate parent rows | Call `.unique()`, or switch to `selectinload` |
| Pagination returns fewer rows than the page size | A joined collection with `LIMIT` | Use `selectinload` for the collection |
| `lazy="raise"` error in a view | A relationship is accessed without being loaded | Add the right loader option to that query |

{{< part "impact" "What you can do now" >}}

- Model one-to-many and many-to-many relationships with the right cascade settings.
- Measure the queries of an endpoint and keep them within a budget in tests.
- Choose between `joinedload`, `selectinload` and `raiseload`, and know why joining collections is a trap.
- Detect N+1 problems in development rather than in production.

{{< callout type="exercise" title="Exercise: Fix and guard an N+1" >}}
Create an in-memory app with `Team` (`name`) and `Player` (`name`, `team_id`, with a `team` relationship). Seed 4 teams with 3 players each. Write a function `roster_naive()` that returns `["<player> (<team>)", ...]` using lazy loading, and `roster()` that gives the same result with `joinedload`. Count the SQL statements with an engine event listener, and assert that the naive version needs 5 or more statements, the fixed one exactly 1, and that the two lists are equal.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import ForeignKey, event, select
from sqlalchemy.orm import DeclarativeBase, Mapped, joinedload, mapped_column, relationship

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

class Team(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]

class Player(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    team_id: Mapped[int] = mapped_column(ForeignKey("team.id"))
    team: Mapped[Team] = relationship()

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
db.init_app(app)
statements = []

with app.app_context():
    event.listen(db.engine, "before_cursor_execute", lambda conn, cur, stmt, *a: statements.append(stmt))
    db.create_all()
    for t in range(4):
        db.session.add_all([Player(name=f"P{t}{p}", team=Team(name=f"T{t}")) for p in range(3)])
    db.session.commit()
    db.session.expunge_all()

    def roster_naive():
        return [f"{p.name} ({p.team.name})" for p in db.session.scalars(select(Player).order_by(Player.id))]

    def roster():
        stmt = select(Player).options(joinedload(Player.team)).order_by(Player.id)
        return [f"{p.name} ({p.team.name})" for p in db.session.scalars(stmt)]

    statements.clear()
    naive = roster_naive()
    naive_count = len(statements)
    db.session.expunge_all()
    statements.clear()
    fixed = roster()
    assert naive_count >= 5 and len(statements) == 1 and naive == fixed
```

</details>

{{< quiz id="fl32a" q="Which loader is usually best for a one-to-many collection on a paginated list?" options="selectinload|joinedload|lazy loading in a loop" answer="0" explain="selectinload runs one extra query and returns each parent once. Joining a collection multiplies rows and breaks LIMIT semantics." >}}

{{< quiz id="fl32b" q="What does lazy='raise' on a relationship do?" options="Raises an error when the relationship is read without being loaded|Loads it eagerly always|Disables the relationship" answer="0" explain="It turns accidental lazy loads into errors, which makes N+1 visible in tests." >}}

**Further reading**

- [SQLAlchemy documentation: Relationship Loading Techniques](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html)
- [SQLAlchemy documentation: Basic Relationship Patterns](https://docs.sqlalchemy.org/en/20/orm/basic_relationships.html)
- [PostgreSQL documentation: Using EXPLAIN](https://www.postgresql.org/docs/current/using-explain.html)
- Markus Winand, *SQL Performance Explained* (2012), the chapter on joins. See [use-the-index-luke.com](https://use-the-index-luke.com/).
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on data models and query languages.
- Bill Karwin, *SQL Antipatterns* (Pragmatic Bookshelf, 2010), on common schema and query mistakes.
