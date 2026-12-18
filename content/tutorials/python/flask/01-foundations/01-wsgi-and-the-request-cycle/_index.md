---
title: "WSGI and the Request Cycle"
linkTitle: "WSGI and the Request Cycle"
description: "See what Flask does for every request: the WSGI contract, application and request contexts, g, hook order, and why proxies like request are thread-safe."
weight: 1
---

{{< part "concept" "A Flask app is a function that a server calls" >}}

Flask is small because it leans on two libraries. **Werkzeug** implements the HTTP and WSGI details (request and response objects, routing, the test client), and **Jinja2** renders templates. Flask itself adds the glue: the application object, contexts, configuration, blueprints and the extension pattern.

The contract that makes this work is **WSGI** (PEP 3333). A WSGI application is a callable `app(environ, start_response)`. The server builds `environ`, a dictionary with the request line, headers and the input stream. The app calls `start_response(status, headers)` and returns an iterable of bytes. Gunicorn, uWSGI and `flask run` all speak this one protocol, which is why you can change servers without changing the app. Calling a Flask application, `app(environ, start_response)`, ends in `app.wsgi_app`, and middleware wraps exactly that method.

Inside `wsgi_app`, Flask does the same steps for every request:

1. Build a **request context** (a `Request` object from `environ`) and an **application context**, and make them current.
2. Match the URL to a view with the **URL map**. A failed match becomes a `404` or `405` exception.
3. Run `before_request` hooks, then the view, then convert the return value to a `Response`.
4. Run `after_request` hooks (they may change the response), then the `teardown_request` and `teardown_appcontext` hooks, **even if an exception happened**.

The two contexts answer different questions. The **application context** says *which app is running* and carries `current_app` and `g`, a scratch object that lives for one app context and is the right place for a request-scoped database connection. The **request context** says *which request is running* and carries `request` and `session`. Names such as `request` look like globals but are **proxies** (`werkzeug.local.LocalProxy`) backed by `contextvars`, so each thread, and each asyncio task, sees its own request. This is why one module-level `request` is safe under many threads, and why using it **outside** a context raises `RuntimeError: Working outside of request context`.

```mermaid
sequenceDiagram
  participant S as WSGI server
  participant F as Flask.wsgi_app
  participant H as Hooks and view
  S->>F: environ, start_response
  F->>F: push app and request context
  F->>H: before_request, then view
  H-->>F: return value
  F->>F: make_response, after_request
  F->>F: teardown_request, teardown_appcontext, pop contexts
  F-->>S: status, headers, body iterable
```

{{< part "code" "Watching the cycle happen" >}}

### Call the app as a bare WSGI callable

No server is needed. Werkzeug's `EnvironBuilder` creates an `environ`, and a tiny `start_response` records the status and headers. This is what Gunicorn does for each request.

```python {output=auto}
from flask import Flask, g, request, current_app
from werkzeug.test import EnvironBuilder

app = Flask(__name__)
app.config["GREETING"] = "hello"
events = []

@app.get("/hello/<name>")
def hello(name):
    events.append("view")
    g.started_by = "view"
    return {"message": f"{current_app.config['GREETING']}, {name}", "path": request.path}

def call_wsgi(app, path, method="GET"):
    environ = EnvironBuilder(path=path, method=method).get_environ()
    captured = {}

    def start_response(status, headers, exc_info=None):
        captured["status"], captured["headers"] = status, dict(headers)

    body = b"".join(app(environ, start_response))
    return captured["status"], captured["headers"]["Content-Type"], body.decode()

print(call_wsgi(app, "/hello/Ada"))
print(call_wsgi(app, "/missing")[0], "|", call_wsgi(app, "/hello/Ada", "POST")[0])
```

### Add hooks and see their order

Hooks wrap the view. `before_request` can short-circuit by returning a response, `after_request` must return a response, and the teardown hooks receive the exception, if there was one. Flask refuses to register hooks or routes after the app has handled its first request, because the app would change while threads use it, so this step builds a second app with everything registered up front.

```python {cont=true}
hooked = Flask("hooked")
hooked.config["GREETING"] = "hello"

@hooked.before_request
def before():
    events.append("before_request")

@hooked.after_request
def after(response):
    events.append("after_request")
    response.headers["X-Handled-By"] = "flask"
    return response

@hooked.teardown_request
def teardown_request(exc):
    events.append(f"teardown_request({type(exc).__name__ if exc else None})")

@hooked.teardown_appcontext
def teardown_appcontext(exc):
    events.append("teardown_appcontext")

@hooked.get("/hello/<name>")
def hooked_hello(name):
    events.append("view")
    return {"message": f"{current_app.config['GREETING']}, {name}"}

@hooked.get("/boom")
def boom():
    events.append("view")
    raise ValueError("bad input")

events.clear()
status, content_type, body = call_wsgi(hooked, "/hello/Grace")
print(events)
print(status, content_type)

try:
    @hooked.get("/late")
    def late():
        return "too late"
except AssertionError as error:
    print("late route refused:", str(error).split(".")[0])
```

### Hooks run even when the view fails

An unhandled exception becomes a 500 response, and the teardown hooks still run and see the exception. With `PROPAGATE_EXCEPTIONS` off (the default when not in debug or testing) the server gets a response, not a crash.

```python {cont=true}
events.clear()
hooked.logger.disabled = True
print(call_wsgi(hooked, "/boom")[0])
print(events)
```

### Contexts and proxies

Outside a request, `request` does not exist, and a manual `app.app_context()` gives you `current_app` and `g` without a request. Inside `test_request_context`, a request exists without any HTTP. Each thread sees its own `request`, because the proxies read `contextvars`.

```python {cont=true}
import threading

try:
    request.path
except RuntimeError as error:
    print("outside:", str(error).split(".")[0])

with hooked.app_context():
    g.counter = 1
    print("app context:", current_app.name == hooked.name, g.counter)

seen = {}
def worker(path):
    with hooked.test_request_context(path):
        threading.Event().wait(0.05)             # let the threads overlap
        seen[path] = request.path

threads = [threading.Thread(target=worker, args=(f"/t/{n}",)) for n in range(4)]
for thread in threads: thread.start()
for thread in threads: thread.join()
print(sorted(seen.items()))
```

### Middleware wraps `wsgi_app`

A WSGI middleware is a callable that wraps another. Wrapping `app.wsgi_app` keeps `app` as the Flask object, so `app.route` and the test client still work. This is the standard place for cross-cutting work that happens before Flask sees the request.

```python {cont=true}
class TimingHeader:
    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        def patched(status, headers, exc_info=None):
            headers.append(("X-Path-Seen", environ["PATH_INFO"]))
            return start_response(status, headers, exc_info)
        return self.wsgi_app(environ, patched)

hooked.wsgi_app = TimingHeader(hooked.wsgi_app)
client = hooked.test_client()
response = client.get("/hello/Linus")
print(response.status_code, response.headers["X-Path-Seen"], response.headers["X-Handled-By"], response.get_json()["message"])
```

```text {filename="Output"}
('200 OK', 'application/json', '{"message":"hello, Ada","path":"/hello/Ada"}\n')
404 NOT FOUND | 405 METHOD NOT ALLOWED
['before_request', 'view', 'after_request', 'teardown_request(None)', 'teardown_appcontext']
200 OK application/json
late route refused: The setup method 'get' can no longer be called on the application
500 INTERNAL SERVER ERROR
['before_request', 'view', 'after_request', 'teardown_request(ValueError)', 'teardown_appcontext']
outside: Working outside of request context
app context: True 1
[('/t/0', '/t/0'), ('/t/1', '/t/1'), ('/t/2', '/t/2'), ('/t/3', '/t/3')]
200 /hello/Linus flask hello, Linus
```

### Read the results

- The first step proved that a Flask app is a WSGI callable. A route returned JSON, an unknown path gave `404 NOT FOUND` and a `POST` to a `GET` route gave `405 METHOD NOT ALLOWED`, all from the URL map before any view ran.
- The hook list shows the order: `before_request`, the view, `after_request`, `teardown_request` and `teardown_appcontext`. The response gained the `X-Handled-By` header.
- Registering a route after the first request raised an `AssertionError`, so register everything at start-up. This is one reason to build the app in a factory function.
- The failing view still produced a `500` response, and the teardown hooks ran and received the `ValueError`. Here `after_request` also ran, because Flask turned the error into a 500 response first. When the exception propagates instead (debug mode, or testing with `PROPAGATE_EXCEPTIONS`), `after_request` is skipped while the teardown hooks still run, so teardown is the only hook you can rely on for cleanup.
- `request` outside a request raised `RuntimeError`, an app context alone gave `current_app` and `g`, and four overlapping threads each saw their own path.
- The middleware added a header from `environ` and kept the Flask `app` object usable.

{{< part "ops" "What to watch in production" >}}

- **Never run `flask run` or `app.run` in production.** That is the development server. Use a production WSGI server such as Gunicorn or uWSGI, or Waitress on Windows, behind a reverse proxy.
- **Put request-scoped resources on `g`** and release them in `teardown_appcontext`, which also runs for exceptions. A resource opened in `before_request` and released in `after_request` can leak whenever an exception propagates.
- **Do not store request state in module globals.** Under threaded or async workers it is shared between requests. Use `g`, `request`, or arguments.
- **Do work in the right hook.** Cheap, universal work (request ids, auth lookup) goes in `before_request`, header changes go in `after_request`, and heavy per-request work belongs in the view or a service layer where it is easy to test.
- **Wrap `wsgi_app`, not the app, for middleware** such as `ProxyFix`, which makes Flask trust `X-Forwarded-*` headers only from a proxy you control.
- **Be careful with contexts in new threads.** A thread you start inside a request has no request context. Copy the data you need, or use `copy_current_request_context`, and never share the request object.

| Symptom | Likely cause | First action |
|---|---|---|
| `Working outside of request context` | Using `request` or `session` in a thread, a task or at import time | Pass the values as arguments, or push a context explicitly |
| `Working outside of application context` | Using `current_app` or the database in a script or CLI | Wrap the code in `with app.app_context():` |
| Connections leak after errors | Cleanup written in `after_request`, which an escaping exception skips | Move it to `teardown_appcontext` |
| Wrong client IP or scheme behind a proxy | Forwarded headers ignored | Add `ProxyFix` with the correct number of proxies |

{{< part "impact" "What you can do now" >}}

- Explain what happens between the server and your view, in order.
- Choose the right hook for cleanup, headers and short-circuits.
- Use `g`, `current_app` and `request` safely, and know why they are thread-safe.
- Add WSGI middleware without losing the Flask app object.

{{< callout type="exercise" title="Exercise: A request id middleware" >}}
Build a Flask app with a route `/ping` that returns `{"id": g.request_id}`. In a `before_request` hook, set `g.request_id` from the incoming `X-Request-ID` header, or generate a short one with `uuid.uuid4().hex[:8]` when it is absent. In an `after_request` hook, copy the id to the response header `X-Request-ID`. Check with the test client that a supplied id is echoed in both the body and the header, that a generated id is 8 characters long, and that a 404 response also carries an id header.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import uuid

from flask import Flask, g, request

app = Flask(__name__)

@app.before_request
def assign_request_id():
    g.request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:8]

@app.after_request
def echo_request_id(response):
    response.headers["X-Request-ID"] = g.request_id
    return response

@app.get("/ping")
def ping():
    return {"id": g.request_id}

client = app.test_client()
supplied = client.get("/ping", headers={"X-Request-ID": "abc-123"})
assert supplied.get_json() == {"id": "abc-123"}
assert supplied.headers["X-Request-ID"] == "abc-123"

generated = client.get("/ping")
assert len(generated.headers["X-Request-ID"]) == 8
assert generated.get_json()["id"] == generated.headers["X-Request-ID"]

missing = client.get("/nope")
assert missing.status_code == 404 and len(missing.headers["X-Request-ID"]) == 8
```

</details>

{{< quiz id="fl11a" q="Why is the module-level request object safe to use with many threads?" options="It is a proxy that reads the current context from contextvars|Flask locks every request|Each thread gets its own copy of the module" answer="0" explain="request, session, g and current_app are LocalProxy objects. They look up the object for the current thread or task, so concurrent requests do not see each other." >}}

{{< quiz id="fl11b" q="Where should you release a database connection that you stored on g?" options="teardown_appcontext, which runs even after an error|after_request only|At import time" answer="0" explain="after_request is skipped when an exception propagates, for example in debug or testing mode, so a connection released there can leak. Teardown hooks always run." >}}

**Further reading**

- [PEP 3333: Python Web Server Gateway Interface v1.0.1](https://peps.python.org/pep-3333/)
- [Flask documentation: The Application Context](https://flask.palletsprojects.com/en/stable/appcontext/) and [The Request Context](https://flask.palletsprojects.com/en/stable/reqcontext/)
- [Werkzeug documentation: Local proxies](https://werkzeug.palletsprojects.com/en/stable/local/)
- Miguel Grinberg, *Flask Web Development*, 2nd edition (O'Reilly, 2018).
- Armin Ronacher, [*Flask design notes*](https://flask.palletsprojects.com/en/stable/design/) in the official documentation.
- Dan Bader, *Flask by Example*, and the WSGI chapters of Luciano Ramalho, *Fluent Python*, 2nd edition (O'Reilly, 2022), for the Python mechanics behind proxies and context variables.
