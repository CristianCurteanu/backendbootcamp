---
title: "ASGI and the Request Lifecycle"
linkTitle: "ASGI and the Request Lifecycle"
description: "See how a request travels from the server through ASGI and Starlette into your FastAPI function, and why that explains async behavior and middleware."
weight: 1
---

{{< part "concept" "What FastAPI really is" >}}

FastAPI is not a web server. It is a thin layer of **type-driven conveniences** on top of two other projects:

- **Starlette** provides the web toolkit: routing, requests, responses, middleware, WebSockets and the test client.
- **Pydantic** provides data validation and serialization from Python type hints.

FastAPI adds the glue: it reads your function signature, validates input with Pydantic, injects dependencies, and builds an **OpenAPI** description of the API, which powers the interactive docs at `/docs`.

Under all of this sits **ASGI**, the *Asynchronous Server Gateway Interface*. ASGI is a small contract between a server (such as Uvicorn) and an application. An application is one async callable:

```python
async def app(scope, receive, send): ...
```

- `scope` is a dictionary that describes the connection: its type (`http`, `websocket` or `lifespan`), the path, the method, the headers.
- `receive` is an async function that returns incoming events, such as a chunk of the request body.
- `send` is an async function that sends events back, such as the response start and the response body.

Older WSGI applications are synchronous and handle one request per worker thread. ASGI applications are asynchronous, so one process can wait on thousands of slow connections, and can also serve WebSockets and streaming responses. This is why the rest of this tutorial keeps asking one question: **does this code block the event loop?**

```mermaid
flowchart LR
  C["Client"] --> S["Uvicorn (server)"] --> M["Middleware stack"] --> R["Router"] --> E["Your endpoint"]
  E --> R --> M --> S --> C
```

Why it matters to a backend engineer: every behavior you debug later - a hung request, a lost header, a slow endpoint, a middleware that runs twice - is a property of this path. Knowing the path turns those bugs from mysteries into checks.

{{< part "code" "From a raw ASGI app to FastAPI" >}}

### A raw ASGI application

This is a complete ASGI app with no framework. It answers every HTTP request with a plain text body, and it ignores other connection types.

```python {output=auto}
import asyncio
import httpx

async def raw_app(scope, receive, send):
    assert scope["type"] == "http"
    await send({"type": "http.response.start", "status": 200,
                "headers": [(b"content-type", b"text/plain; charset=utf-8")]})
    body = f"you asked for {scope['method']} {scope['path']}".encode()
    await send({"type": "http.response.body", "body": body})

async def call(app, path):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path)

response = asyncio.run(call(raw_app, "/hello"))
print(response.status_code, response.headers["content-type"], response.text)
```

### The same behavior in FastAPI

FastAPI objects are ASGI apps too. The decorator registers the function with a router, and FastAPI turns the return value into a JSON response.

```python {cont=true}
from fastapi import FastAPI

app = FastAPI(title="Lifecycle demo")

@app.get("/hello")
async def hello():
    return {"message": "hello"}

response = asyncio.run(call(app, "/hello"))
print(response.status_code, response.headers["content-type"], response.json())
```

### Look at the scope that FastAPI receives

A `Request` object is a wrapper around the ASGI `scope`. You can read the raw scope when you need something the wrapper does not expose.

```python {cont=true}
from fastapi import Request

@app.get("/scope")
async def show_scope(request: Request):
    scope = request.scope
    return {
        "type": scope["type"],
        "method": scope["method"],
        "path": scope["path"],
        "query_string": scope["query_string"].decode(),
        "asgi_version": scope["asgi"]["version"],
        "client_is_tuple": isinstance(scope["client"], (tuple, list)),
    }

print(asyncio.run(call(app, "/scope?x=1&y=2")).json())
```

### What FastAPI adds for free

The framework builds an OpenAPI document from your routes, and serves interactive docs from it. Nothing was written by hand.

```python {cont=true}
openapi = asyncio.run(call(app, "/openapi.json")).json()
print(openapi["info"]["title"], sorted(openapi["paths"]))
print(asyncio.run(call(app, "/docs")).status_code, asyncio.run(call(app, "/nope")).status_code)
```

```text {filename="Output"}
200 text/plain; charset=utf-8 you asked for GET /hello
200 application/json {'message': 'hello'}
{'type': 'http', 'method': 'GET', 'path': '/scope', 'query_string': 'x=1&y=2', 'asgi_version': '3.0', 'client_is_tuple': True}
Lifecycle demo ['/hello', '/scope']
200 404
```

### Run it for real

In a real project you save the app in `main.py` and start a server. The server, not FastAPI, opens the socket.

```bash
uvicorn main:app --reload          # development: restart on code change
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4   # a simple production start
```

### Read the results

- The raw app and the FastAPI app produced the same kind of answer. FastAPI chose the status code, the `content-type` header and the JSON encoding from the function's return value.
- The scope shows that the request arrived as an `http` connection with a method, a path and an undecoded query string. Everything FastAPI gives you is built from these few fields.
- `/openapi.json` listed the routes, and `/docs` returned 200 without any code from you. An unknown path produced a 404 from the router, not from your code.

{{< part "ops" "Operating the lifecycle" >}}

- **One process, one event loop.** Uvicorn runs the loop in the main thread of each worker process. A blocking call inside an `async def` endpoint stops **every** request on that worker, not just yours. The async lesson in module 03 shows how to avoid this.
- **Workers are processes.** `--workers 4` starts four independent processes. Memory is not shared between them, so an in-memory cache or counter is per worker. Use Redis or a database for shared state.
- **Know who sets what.** The client address and scheme come from the server and from the proxy in front of it. Behind a load balancer start Uvicorn with `--proxy-headers` and `--forwarded-allow-ips` for the proxy addresses, or the app sees the proxy's address and `http` instead of `https`.
- **Keep the docs surface in mind.** `/docs`, `/redoc` and `/openapi.json` are public by default. Turn them off with `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)` for private APIs, or protect them.
- **Reload is for development only.** `--reload` watches files and restarts. Never use it in production.

| Symptom | Likely cause | First action |
|---|---|---|
| Every request stalls while one is slow | Blocking call inside `async def` | Use `def`, a thread, or an async library |
| Client IP is always the proxy's | Proxy headers not trusted | `--proxy-headers` and `--forwarded-allow-ips` |
| `404` for routes that exist in code | Router not included, or a different path prefix | Check `app.routes` and `include_router` |
| Cached value differs between requests | Several worker processes | Move state to a shared store |

{{< part "impact" "What you can do now" >}}

- Explain the path from server to endpoint, and where Starlette and Pydantic fit.
- Read and write the three arguments of an ASGI callable.
- Test an app in the same process with `httpx.ASGITransport`, with no server.
- Predict which problems come from blocking the loop and which from process boundaries.

{{< callout type="exercise" title="Exercise: A header-reading ASGI app" >}}
Write a raw ASGI application `echo_app` that returns a JSON body `{"user_agent": ..., "path": ...}` for HTTP requests. Read the `user-agent` header from `scope["headers"]` (a list of byte pairs with lowercase names). Return `{"error": "unsupported"}` with status 400 for a `scope["type"]` that is not `http`. Then write a FastAPI endpoint that does the same, using `request.headers`. Check both with the test client.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import asyncio, json
import httpx
from fastapi import FastAPI, Request

async def echo_app(scope, receive, send):
    if scope["type"] != "http":
        raise RuntimeError("unsupported")
    headers = {k.decode(): v.decode() for k, v in scope["headers"]}
    body = json.dumps({"user_agent": headers.get("user-agent", ""), "path": scope["path"]}).encode()
    await send({"type": "http.response.start", "status": 200,
                "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": body})

app = FastAPI()

@app.get("/echo")
async def echo(request: Request):
    return {"user_agent": request.headers.get("user-agent", ""), "path": request.url.path}

async def get(application, path, **kwargs):
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path, **kwargs)

raw = asyncio.run(get(echo_app, "/echo", headers={"user-agent": "probe/1.0"}))
fast = asyncio.run(get(app, "/echo", headers={"user-agent": "probe/1.0"}))
assert raw.json() == fast.json() == {"user_agent": "probe/1.0", "path": "/echo"}
```

</details>

{{< quiz id="fa1a" q="Which statement about ASGI is true?" options="An ASGI app is an async callable that takes scope, receive and send|An ASGI app is a synchronous function that returns a string|ASGI requires one thread per request" answer="0" explain="ASGI defines an async callable with scope, receive and send, which lets one process serve many connections, including WebSockets." >}}

{{< quiz id="fa1b" q="You start Uvicorn with 4 workers and keep a counter in a global variable. What happens?" options="Each worker process has its own counter|All workers share one counter|The counter is shared only while the app is idle" answer="0" explain="Workers are separate processes. Global variables are not shared between them, so shared state belongs in an external store." >}}

**Further reading**

- [ASGI specification](https://asgi.readthedocs.io/en/latest/specs/main.html)
- [FastAPI: First steps](https://fastapi.tiangolo.com/tutorial/first-steps/)
- [Starlette documentation](https://starlette.dev/)
- Luciano Ramalho, *Fluent Python*, 2nd edition (O'Reilly, 2022), the chapter on asynchronous programming.
- François Voron, *Building Data Science Applications with FastAPI*, 2nd edition (Packt, 2023).
