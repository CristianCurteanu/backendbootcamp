---
title: "Dependency Injection"
linkTitle: "Dependency Injection"
description: "Share logic with Depends: sub-dependencies, per-request caching, class and parametrized dependencies, router-level dependencies and reusable Annotated aliases."
weight: 1
---

{{< part "concept" "Ask for what you need" >}}

An endpoint often needs things that are not part of the request itself: the current user, a database session, a settings object, a rate limiter, pagination parameters. **Dependency injection** lets the function declare these needs in its signature, and the framework supplies them.

In FastAPI a dependency is any **callable**. You write `Depends(callable)` as a parameter's default (or inside `Annotated`), and FastAPI:

1. Reads the dependency's own signature, so a dependency can have parameters, including query parameters, headers and other dependencies (**sub-dependencies**).
2. Calls it for each request, and passes the result to your function.
3. **Caches** the result for the rest of that request. If two parts of the tree need the same dependency, it runs once.
4. Adds the dependency's parameters to the OpenAPI schema.

Why use it instead of calling a helper function inside the endpoint?

- **Reuse without repetition.** Authentication, pagination and filtering live in one place.
- **Testability.** In tests you replace a dependency with a fake, with no patching of imports (see the settings and testing lessons).
- **Clear contracts.** The signature shows exactly what an endpoint needs, and an unauthorized caller never reaches the body.

The dependency graph is resolved per request, top to bottom, before your function runs.

```mermaid
flowchart TD
  E["Endpoint"] --> U["get_current_user"]
  E --> P["pagination params"]
  U --> T["get_token"]
  U --> D["get_db"]
  P --> V["validated query values"]
```

{{< part "code" "Dependencies from simple to composed" >}}

### A function dependency

The pagination parameters are declared once and shared. FastAPI validates them like any other parameters.

```python {output=auto}
from typing import Annotated
from fastapi import Depends, FastAPI, Query
from fastapi.testclient import TestClient

def pagination(
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    return {"offset": (page - 1) * size, "limit": size}

Pagination = Annotated[dict, Depends(pagination)]   # a reusable alias

app = FastAPI()

@app.get("/books")
def books(p: Pagination):
    return {"books_from": p["offset"], "count": p["limit"]}

@app.get("/authors")
def authors(p: Pagination):
    return {"authors_from": p["offset"], "count": p["limit"]}

client = TestClient(app)
print(client.get("/books?page=3&size=10").json())
print(client.get("/authors").json())
print(client.get("/books?size=500").status_code)
```

### Sub-dependencies and early exits

A dependency can depend on other dependencies. If one raises `HTTPException`, the endpoint never runs.

```python {cont=true}
from fastapi import Header, HTTPException

USERS = {"token-ada": {"name": "Ada", "role": "admin"}, "token-bob": {"name": "Bob", "role": "viewer"}}

def get_token(authorization: Annotated[str | None, Header()] = None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing bearer token", headers={"WWW-Authenticate": "Bearer"})
    return authorization.removeprefix("Bearer ")

def get_current_user(token: Annotated[str, Depends(get_token)]) -> dict:
    user = USERS.get(token)
    if user is None:
        raise HTTPException(401, "invalid token", headers={"WWW-Authenticate": "Bearer"})
    return user

CurrentUser = Annotated[dict, Depends(get_current_user)]

@app.get("/me")
def me(user: CurrentUser):
    return user

print(client.get("/me").status_code)
print(client.get("/me", headers={"Authorization": "Bearer token-ada"}).json())
```

### Per-request caching

If two dependencies need the same sub-dependency, FastAPI runs it once per request. This matters when it opens a connection or hits a database.

```python {cont=true}
calls = []

def expensive() -> int:
    calls.append("expensive")
    return 42

def first(value: Annotated[int, Depends(expensive)]) -> int:
    return value + 1

def second(value: Annotated[int, Depends(expensive)]) -> int:
    return value + 2

@app.get("/cached")
def cached(a: Annotated[int, Depends(first)], b: Annotated[int, Depends(second)]):
    return {"a": a, "b": b}

@app.get("/uncached")
def uncached(
    a: Annotated[int, Depends(expensive, use_cache=False)],
    b: Annotated[int, Depends(expensive, use_cache=False)],
):
    return {"a": a, "b": b}

client.get("/cached")
print("cached calls:", len(calls))
calls.clear()
client.get("/uncached")
print("uncached calls:", len(calls))
```

### Parametrized dependencies with a class

A class with `__call__` is a dependency factory. Create it with arguments, then use the instance in `Depends`. This is the standard way to write a role check.

```python {cont=true}
class RequireRole:
    def __init__(self, role: str):
        self.role = role

    def __call__(self, user: CurrentUser) -> dict:
        if user["role"] != self.role:
            raise HTTPException(403, f"requires role {self.role}")
        return user

@app.delete("/reports/{report_id}")
def delete_report(report_id: int, admin: Annotated[dict, Depends(RequireRole("admin"))]):
    return {"deleted": report_id, "by": admin["name"]}

print(client.delete("/reports/1", headers={"Authorization": "Bearer token-bob"}).status_code)
print(client.delete("/reports/1", headers={"Authorization": "Bearer token-ada"}).json())
```

### Dependencies on a router or the whole app

When every route in a group needs the same check, attach it to the router. The dependency runs, but its return value is not passed to the endpoint.

```python {cont=true}
from fastapi import APIRouter

def audit(request_id: Annotated[str | None, Header()] = None) -> None:
    if request_id is None:
        raise HTTPException(400, "request-id header required")

internal = APIRouter(prefix="/internal", dependencies=[Depends(audit)])

@internal.get("/status")
def status():
    return {"ok": True}

app.include_router(internal)
print(client.get("/internal/status").status_code)
print(client.get("/internal/status", headers={"Request-Id": "r1"}).json())
```

```text {filename="Output"}
{'books_from': 20, 'count': 10}
{'authors_from': 0, 'count': 20}
422
401
{'name': 'Ada', 'role': 'admin'}
cached calls: 1
uncached calls: 2
403
{'deleted': 1, 'by': 'Ada'}
400
{'ok': True}
```

### Read the results

- Both `/books` and `/authors` got the same validated pagination values, and `size=500` was rejected before the endpoint ran.
- The unauthorized request stopped inside `get_token` with 401, and `Bearer token-ada` produced a user dict through two dependency levels.
- The cached route called `expensive` once, and the route with `use_cache=False` called it twice.
- The `viewer` got 403 and the `admin` succeeded, with one reusable `RequireRole` class.

{{< part "ops" "Dependencies in production" >}}

- **Keep dependencies cheap and focused.** A dependency runs on every request to every route that uses it. A dependency that does a slow query on each call becomes the slowest part of the API. Cache with an explicit, safe strategy if you must.
- **`def` or `async def`?** A plain `def` dependency runs in a thread pool, and an `async def` one runs on the event loop. A blocking call in an `async def` dependency freezes all requests, so match the style to what the code does.
- **Fail early, with the right code.** Authentication problems are 401 with a `WWW-Authenticate` header, and permission problems are 403. Do this in dependencies, before any work is done.
- **Avoid hidden global state.** A dependency that reads a module-level variable is hard to test. Take everything it needs from its parameters or other dependencies.
- **Do not put business logic in dependencies.** They should resolve inputs (user, session, settings). Put the rules in a service layer (module 02 lesson 4) so you can reuse them outside HTTP.
- **Watch the dependency tree depth.** A deep chain is hard to read and to debug. If a route has ten sub-dependencies, group them in one dependency that returns a small object.
- **`Depends()` with no argument** uses the annotated class as the callable. This works for classes, and is a short form for `Depends(MyClass)`.

| Symptom | Likely cause | First action |
|---|---|---|
| A dependency runs twice per request | `use_cache=False`, or two different callables | Use the same function object in both places |
| Whole API stalls under load | Blocking call in an `async def` dependency | Make it `def`, or use an async client |
| Docs show a parameter you did not expect | A dependency declares it | Read the dependency's signature |
| Router dependency result is unavailable | Router-level dependencies do not inject values | Also declare it on the endpoint |

{{< part "impact" "What you can do now" >}}

- Share pagination, authentication and permission checks with `Depends` and `Annotated` aliases.
- Compose dependencies, and know when FastAPI caches them.
- Build parametrized dependencies with classes, and attach dependencies to routers.
- Keep dependencies small, early-failing and easy to replace in tests.

{{< callout type="exercise" title="Exercise: An API key with a plan limit" >}}
Write a dependency `get_api_key` that reads the `X-API-Key` header and returns a dict from a small in-memory table (`"free-1"` is plan `free`, `"pro-1"` is plan `pro`), or raises 401 for a missing or unknown key. Write `require_plan(minimum)` as a class dependency with `__call__`, where the order is `free < pro`, raising 403 when the key's plan is lower. Add `GET /search` (any plan) and `GET /export` (pro only). Count calls to `get_api_key` and check that a request to `/export` calls it **once**, even though both `get_api_key` and `require_plan` depend on it.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from typing import Annotated
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

KEYS = {"free-1": {"plan": "free"}, "pro-1": {"plan": "pro"}}
ORDER = {"free": 0, "pro": 1}
lookups = []

def get_api_key(x_api_key: Annotated[str | None, Header()] = None) -> dict:
    lookups.append(x_api_key)
    if x_api_key is None or x_api_key not in KEYS:
        raise HTTPException(401, "invalid api key")
    return KEYS[x_api_key]

ApiKey = Annotated[dict, Depends(get_api_key)]

class require_plan:
    def __init__(self, minimum: str):
        self.minimum = minimum

    def __call__(self, key: ApiKey) -> dict:
        if ORDER[key["plan"]] < ORDER[self.minimum]:
            raise HTTPException(403, f"plan {self.minimum} required")
        return key

app = FastAPI()

@app.get("/search")
def search(key: ApiKey):
    return {"plan": key["plan"]}

@app.get("/export")
def export(key: Annotated[dict, Depends(require_plan("pro"))], same: ApiKey):
    return {"plan": key["plan"], "same": same is key}

client = TestClient(app)
assert client.get("/search").status_code == 401
assert client.get("/search", headers={"X-API-Key": "nope"}).status_code == 401
assert client.get("/search", headers={"X-API-Key": "free-1"}).json() == {"plan": "free"}
assert client.get("/export", headers={"X-API-Key": "free-1"}).status_code == 403
lookups.clear()
ok = client.get("/export", headers={"X-API-Key": "pro-1"})
assert ok.json() == {"plan": "pro", "same": True}
assert lookups == ["pro-1"], lookups
```

</details>

{{< quiz id="fa5a" q="Two dependencies in one request both depend on get_db. How many times does get_db run?" options="Once, because the result is cached for the request|Twice, once per dependent|Once per worker process" answer="0" explain="FastAPI caches a dependency's result for the duration of one request. use_cache=False turns this off." >}}

{{< quiz id="fa5b" q="What does a class with __call__ allow you to do as a dependency?" options="Create a configured dependency, such as RequireRole('admin')|Skip validation|Run the dependency only at startup" answer="0" explain="The instance is the callable. Constructor arguments configure it, so one class serves many routes." >}}

**Further reading**

- [FastAPI: Dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/)
- [FastAPI: Advanced dependencies](https://fastapi.tiangolo.com/advanced/advanced-dependencies/)
- Harry Percival and Bob Gregory, *Architecture Patterns with Python* (O'Reilly, 2020), on dependency injection and the service layer. A free version is at [cosmicpython.com](https://www.cosmicpython.com/).
- François Voron, *Building Data Science Applications with FastAPI*, 2nd edition (Packt, 2023).
- Martin Fowler, [Inversion of Control Containers and the Dependency Injection pattern](https://martinfowler.com/articles/injection.html).
