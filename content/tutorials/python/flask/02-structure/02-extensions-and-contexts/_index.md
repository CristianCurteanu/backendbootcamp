---
title: "Writing Extensions and Managing Resources"
linkTitle: "Extensions and Resource Management"
description: "Learn the Flask extension pattern with init_app, per-app state and per-request resources, then build one that opens, shares and always closes a connection."
weight: 2
---

{{< part "concept" "Extensions exist before any app does" >}}

Almost every Flask extension (Flask-SQLAlchemy, Flask-Login, Flask-Migrate, Flask-Limiter) follows one pattern, and knowing it lets you read their code, debug them and write your own. The extension object is created **at module level without an app**, and is attached later with `init_app(app)` inside the factory:

```python
db = SQLAlchemy()          # module level: no app yet
def create_app():
    app = Flask(__name__)
    db.init_app(app)       # inside the factory: bound to this app
```

This works because the extension keeps **no per-app state on itself**. In `init_app` it reads configuration from `app.config`, creates its per-app state (an engine, a client, a settings object) and stores it in `app.extensions["name"]`, so that the same extension object can serve many apps (for instance several test apps) without mixing their data. At runtime it finds the right state through `current_app`, which is why using an extension outside an application context raises `RuntimeError`.

Per-**request** resources follow a second convention. A function such as `get_db()` creates the resource on first use, stores it on `g`, and returns the same object for the rest of the request. A `teardown_appcontext` function registered in `init_app` closes it, whether the request succeeded or failed. The three lifetimes to keep apart are:

- **Process lifetime:** one engine or connection pool, created in `init_app`, kept in `app.extensions`.
- **Request lifetime:** one connection or session checked out from the pool, kept on `g`, returned in teardown.
- **Operation lifetime:** one transaction or cursor, scoped by a `with` block.

Mixing these up causes the classic bugs: a connection shared between threads, a session that outlives its request, or a pool created for every request.

```mermaid
flowchart TD
  M["module level: ext = Extension()"] --> I["create_app: ext.init_app(app)"]
  I --> S["app.extensions['ext'] = per-app state (pool)"]
  S --> R["first use in a request: g.conn = pool.checkout()"]
  R --> T["teardown_appcontext: return connection"]
```

{{< part "code" "A small database extension, built the standard way" >}}

### The extension object

`SQLite` stores a configuration-derived state object per app, and counts opens and closes so we can observe the lifecycle. It reads its settings in `init_app` and validates them there, not at first use.

```python {output=auto}
import sqlite3
import tempfile
from pathlib import Path

from flask import Flask, current_app, g

class State:
    def __init__(self, path, timeout):
        self.path, self.timeout = path, timeout
        self.opened = self.closed = 0

class SQLite:
    def __init__(self, app=None):
        if app is not None:
            self.init_app(app)

    def init_app(self, app):
        path = app.config.get("SQLITE_PATH")
        if not path:
            raise RuntimeError("SQLITE_PATH must be configured")
        app.extensions["sqlite"] = State(path, app.config.get("SQLITE_TIMEOUT", 5.0))
        app.teardown_appcontext(self._close)

    @property
    def state(self):
        try:
            return current_app.extensions["sqlite"]
        except KeyError:
            raise RuntimeError("SQLite extension is not initialised for this app") from None

    def connection(self):
        if "sqlite_conn" not in g:
            state = self.state
            conn = sqlite3.connect(state.path, timeout=state.timeout)
            conn.row_factory = sqlite3.Row
            state.opened += 1
            g.sqlite_conn = conn
        return g.sqlite_conn

    def _close(self, exception):
        conn = g.pop("sqlite_conn", None)
        if conn is not None:
            if exception is None:
                conn.commit()
            else:
                conn.rollback()
            conn.close()
            current_app.extensions["sqlite"].closed += 1

db = SQLite()
```

### Bind it to two apps

The module-level `db` serves two different apps with different files. Each app has its own state, and nothing is stored on `db` itself.

```python {cont=true}
folder = Path(tempfile.mkdtemp())

def create_app(name):
    app = Flask(name)
    app.config["SQLITE_PATH"] = str(folder / f"{name}.db")
    db.init_app(app)

    @app.post("/notes/<text>")
    def add(text):
        conn = db.connection()
        conn.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, text TEXT NOT NULL)")
        conn.execute("INSERT INTO notes (text) VALUES (?)", (text,))
        return {"saved": text}, 201

    @app.get("/notes")
    def list_notes():
        conn = db.connection()
        conn.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, text TEXT NOT NULL)")
        return {"notes": [row["text"] for row in conn.execute("SELECT text FROM notes ORDER BY id")]}

    @app.get("/twice")
    def twice():
        return {"same_connection": db.connection() is db.connection()}

    @app.get("/fail")
    def fail():
        conn = db.connection()
        conn.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, text TEXT NOT NULL)")
        conn.execute("INSERT INTO notes (text) VALUES ('half-written')")
        raise ValueError("boom")

    return app

app_a, app_b = create_app("alpha"), create_app("beta")
a, b = app_a.test_client(), app_b.test_client()
a.post("/notes/one"); a.post("/notes/two"); b.post("/notes/other")
print(a.get("/notes").get_json(), b.get("/notes").get_json())
print(a.get("/twice").get_json())
```

### Count opens and closes, including the failing request

Teardown ran for each request and the connection was always closed. A failing view rolls back, so `half-written` never appears.

```python {cont=true}
app_a.logger.disabled = True
print(a.get("/fail").status_code)
print(a.get("/notes").get_json())
state = app_a.extensions["sqlite"]
print("opened", state.opened, "closed", state.closed, "| other app:", app_b.extensions["sqlite"].opened, app_b.extensions["sqlite"].closed)
```

### Misuse produces clear errors

Using the extension without an app context, or with an app that never called `init_app`, raises a specific message. Missing configuration fails at `init_app`, which is at start-up and not on the first request.

```python {cont=true}
try:
    db.connection()
except RuntimeError as error:
    print("no context:", str(error).split(".")[0])

with Flask("bare").app_context():
    try:
        db.connection()
    except RuntimeError as error:
        print("not initialised:", error)

try:
    db.init_app(Flask("misconfigured"))
except RuntimeError as error:
    print("start-up:", error)
```

```text {filename="Output"}
{'notes': ['one', 'two']} {'notes': ['other']}
{'same_connection': True}
500
{'notes': ['one', 'two']}
opened 6 closed 6 | other app: 2 2
no context: Working outside of application context
not initialised: SQLite extension is not initialised for this app
start-up: SQLITE_PATH must be configured
```

### Read the results

- The two apps kept separate notes in separate files, although they share the single `db` object. The per-app data lives in `app.extensions["sqlite"]`.
- Two calls to `db.connection()` inside one request returned the same connection, so a request uses one connection however many helpers ask for it.
- Every request opened one connection and closed it in teardown, including the request that raised an exception. The counters match (`opened` equals `closed`), and the half-written row was rolled back.
- Calling the extension outside an app context, or in an app without `init_app`, raised an error that names the cause. A missing `SQLITE_PATH` failed at start-up, not at the first request.

{{< part "ops" "Running extensions in production" >}}

- **Initialize everything in the factory** and fail on missing configuration there. A deploy that fails to start is a visible problem. A request that fails later is a user-facing one.
- **Never create a pool, client or session per request.** Create it once per process in `init_app`, and check out resources per request. Per-request engines exhaust connections within minutes.
- **Mind process forks.** Gunicorn with `--preload` imports the app in the master and then forks workers. Connections and thread pools created before the fork are shared by the children, which corrupts them. Create them lazily after the fork, or call `engine.dispose()` in a `post_fork` hook.
- **Always release in `teardown_appcontext`.** It receives the exception, so you can roll back or mark the resource as broken. Do not rely on garbage collection to close connections.
- **Pin and review extension versions.** Extensions are third-party code with access to your requests and database. Read their release notes, pin them, and keep them updated for security fixes.
- **Check what you depend on.** Many extensions are thin wrappers, so ask whether the underlying library (SQLAlchemy, `redis-py`) used directly would be simpler. A thin extension that you understand beats a large one you do not.
- **Export health.** Count opens, closes, pool size and wait time as metrics, as the example did with counters. A growing gap between opened and closed is a leak.

| Symptom | Likely cause | First action |
|---|---|---|
| `RuntimeError: Working outside of application context` | The extension was used in a script or thread without a context | Wrap with `with app.app_context():` |
| "too many connections" under load | A connection or pool is created per request | Create the pool once in `init_app`, check out per request |
| Random database errors after enabling `--preload` | Connections created before the fork are shared | Create lazily, dispose in `post_fork` |
| Tests see each other's data | A module-level state, not per-app state | Keep state in `app.extensions`, build one app per test |

{{< part "impact" "What you can do now" >}}

- Read and write extensions that follow the `init_app` pattern.
- Distinguish process, request and operation lifetimes for resources.
- Clean up per-request resources in teardown, including on error paths.
- Avoid the fork and per-request-pool mistakes that cause production outages.

{{< callout type="exercise" title="Exercise: A counter extension" >}}
Write an extension class `Counter` with `init_app(app)` that stores a per-app dictionary in `app.extensions["counter"]`, and a method `hit(key)` that increments and returns the count for the current app (using `current_app`). Create two apps with the same `Counter` object, make a route `/hit/<key>` returning `{"count": n}` in each, and check that hitting the same key twice in app one gives 2 while app two still starts at 1. Also check that calling `hit` without an app context raises `RuntimeError`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from flask import Flask, current_app

class Counter:
    def init_app(self, app):
        app.extensions["counter"] = {}

    def hit(self, key):
        counts = current_app.extensions["counter"]
        counts[key] = counts.get(key, 0) + 1
        return counts[key]

counter = Counter()

def create_app():
    app = Flask(__name__)
    counter.init_app(app)

    @app.post("/hit/<key>")
    def hit(key):
        return {"count": counter.hit(key)}

    return app

one, two = create_app(), create_app()
c1, c2 = one.test_client(), two.test_client()
assert c1.post("/hit/x").get_json() == {"count": 1}
assert c1.post("/hit/x").get_json() == {"count": 2}
assert c2.post("/hit/x").get_json() == {"count": 1}
try:
    counter.hit("x")
except RuntimeError:
    pass
else:
    raise AssertionError("expected RuntimeError")
```

</details>

{{< quiz id="fl22a" q="Why does an extension store its state in app.extensions and not on itself?" options="One extension object can then serve many apps without mixing their state|It is faster|Flask forbids attributes on extensions" answer="0" explain="The module-level object is shared. Per-app state keyed by the app keeps tests and multiple apps isolated." >}}

{{< quiz id="fl22b" q="Where should a per-request database connection be released?" options="In teardown_appcontext, which also receives the exception|In the view, at the end|At interpreter shutdown" answer="0" explain="A view that raises never reaches its last line. Teardown always runs, so the connection is returned on every path." >}}

**Further reading**

- [Flask documentation: Flask Extension Development](https://flask.palletsprojects.com/en/stable/extensiondev/) and [Using SQLite 3 with Flask](https://flask.palletsprojects.com/en/stable/patterns/sqlite3/)
- [Gunicorn documentation: Settings (preload and server hooks)](https://gunicorn.org/reference/settings/)
- Martin Fowler, *Patterns of Enterprise Application Architecture* (Addison-Wesley, 2002), on Unit of Work and registry patterns.
- Brandon Rhodes and John Goerzen, *Foundations of Python Network Programming*, 3rd edition (Apress, 2014).
- Luciano Ramalho, *Fluent Python*, 2nd edition (O'Reilly, 2022), on context managers and descriptors.
- Michael T. Nygard, *Release It!*, 2nd edition (Pragmatic Bookshelf, 2018), on connection and resource management.
