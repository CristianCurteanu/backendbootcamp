---
title: "Testing FastAPI Services"
linkTitle: "Testing FastAPI Services"
description: "Build a fast, reliable test suite: app factories, fixtures, dependency overrides, parametrized authorization tests, async tests with lifespan, and test levels."
weight: 2
---

{{< part "concept" "Tests are how you change a service without fear" >}}

An API without tests becomes unchangeable. The goal of a test suite is not coverage numbers but **confidence**: you can refactor, upgrade a library or add a feature, and know in minutes whether you broke a promise to your clients.

Good suites for services have **layers**, often drawn as a pyramid:

- **Unit tests** for rules in the service layer, with in-memory fakes. They run in milliseconds and make up most of the suite. (Module 02, lesson 4 made this possible.)
- **API tests** that call the application in the same process with `TestClient` or `httpx.AsyncClient`. They check routing, validation, status codes, auth and the response shape, with a real, temporary database or an in-memory one.
- **A few end-to-end tests** against a deployed environment, for the happy path and the integrations that cannot be faked.

Four techniques make API tests pleasant:

1. **An app factory** (`create_app(settings)`), so each test builds a fresh app with its own settings and no shared state.
2. **Fixtures** that create the app, the client and any data once and clean up afterwards.
3. **`app.dependency_overrides`** to replace the database, the clock, the current user or an outbound client with controlled versions.
4. **Parametrized tests** that run one test body over a table of cases, which is the natural form for validation and authorization matrices.

Two more rules make tests trustworthy. **Never call the real network** in tests (inject fake clients). And **make time and randomness injectable**, so a test controls them.

```mermaid
flowchart TD
  U["Many unit tests: services with fakes"] --> A["Some API tests: app + test DB, overrides"] --> E["Few end-to-end tests: deployed environment"]
```

{{< part "code" "A small service and its test suite" >}}

### The application under test

The module has a factory, a repository dependency and a clock dependency. Nothing is global, so tests can replace each part. The example writes real files into a temporary project and runs real `pytest`.

```python {output=auto}
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())

def write(name: str, source: str) -> None:
    (project / name).write_text(textwrap.dedent(source), encoding="utf-8")

write("app.py", '''
    import time
    from typing import Annotated
    from fastapi import Depends, FastAPI, Header, HTTPException
    from pydantic import BaseModel, Field

    class ItemIn(BaseModel):
        name: str = Field(min_length=1, max_length=40)
        price: int = Field(gt=0)

    class Repository:
        def __init__(self):
            self.items: dict[int, dict] = {}

        def add(self, data: dict) -> dict:
            item = {"id": len(self.items) + 1, **data}
            self.items[item["id"]] = item
            return item

    def get_repository() -> Repository:      # replaced in tests
        raise RuntimeError("repository not configured")

    def get_clock():
        return time.time

    def current_role(authorization: Annotated[str | None, Header()] = None) -> str:
        roles = {"Bearer admin-token": "admin", "Bearer user-token": "user"}
        role = roles.get(authorization or "")
        if role is None:
            raise HTTPException(401, "unauthenticated")
        return role

    def create_app(repository: Repository | None = None) -> FastAPI:
        app = FastAPI()
        repository = repository or Repository()
        app.dependency_overrides[get_repository] = lambda: repository

        @app.post("/items", status_code=201)
        def create_item(item: ItemIn, repo: Annotated[Repository, Depends(get_repository)],
                        clock: Annotated[object, Depends(get_clock)], role: Annotated[str, Depends(current_role)]):
            return repo.add({**item.model_dump(), "created_at": int(clock())})

        @app.delete("/items/{item_id}", status_code=204)
        def delete_item(item_id: int, repo: Annotated[Repository, Depends(get_repository)],
                        role: Annotated[str, Depends(current_role)]):
            if role != "admin":
                raise HTTPException(403, "admin only")
            if repo.items.pop(item_id, None) is None:
                raise HTTPException(404, "item not found")

        return app
''')
print(sorted(path.name for path in project.iterdir()))
```

### Shared fixtures

`conftest.py` holds fixtures every test file can use. The `client` fixture builds a fresh app per test, so tests cannot affect each other.

```python {cont=true}
write("conftest.py", '''
    import pytest
    from fastapi.testclient import TestClient
    from app import Repository, create_app, get_clock

    @pytest.fixture
    def repository():
        return Repository()

    @pytest.fixture
    def app(repository):
        app = create_app(repository)
        app.dependency_overrides[get_clock] = lambda: (lambda: 1_700_000_000)   # a frozen clock
        return app

    @pytest.fixture
    def client(app):
        with TestClient(app) as client:        # runs the lifespan on enter and exit
            yield client

    @pytest.fixture
    def admin():
        return {"Authorization": "Bearer admin-token"}

    @pytest.fixture
    def user():
        return {"Authorization": "Bearer user-token"}
''')
print("conftest written")
```

### Tests: behavior, validation and authorization

One body runs over a table of invalid payloads, and another over the role matrix. The frozen clock makes `created_at` exact.

```python {cont=true}
write("test_api.py", '''
    import pytest

    def test_create_item_stores_it_with_frozen_time(client, admin, repository):
        response = client.post("/items", json={"name": "pen", "price": 3}, headers=admin)
        assert response.status_code == 201
        assert response.json() == {"id": 1, "name": "pen", "price": 3, "created_at": 1_700_000_000}
        assert repository.items[1]["name"] == "pen"

    @pytest.mark.parametrize("payload", [
        {"name": "", "price": 3},
        {"name": "pen", "price": 0},
        {"name": "pen"},
        {"name": "x" * 41, "price": 1},
    ])
    def test_invalid_payloads_are_rejected(client, admin, payload, repository):
        assert client.post("/items", json=payload, headers=admin).status_code == 422
        assert repository.items == {}

    @pytest.mark.parametrize("headers_name, expected", [(None, 401), ("user", 403), ("admin", 204)])
    def test_delete_authorization(client, repository, request, headers_name, expected):
        repository.add({"name": "pen", "price": 3})
        headers = request.getfixturevalue(headers_name) if headers_name else {}
        assert client.delete("/items/1", headers=headers).status_code == expected

    def test_delete_missing_item_is_404(client, admin):
        assert client.delete("/items/99", headers=admin).status_code == 404
''')
print("tests written")
```

### An async test with the lifespan

Async tests use `httpx.AsyncClient` with `ASGITransport`. The `anyio` plugin that ships with AnyIO runs them. The app's lifespan is entered explicitly.

```python {cont=true}
write("test_async.py", '''
    import httpx
    import pytest

    pytestmark = pytest.mark.anyio

    @pytest.fixture
    def anyio_backend():
        return "asyncio"

    async def test_concurrent_creates_get_distinct_ids(app, admin):
        transport = httpx.ASGITransport(app=app)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                import asyncio
                responses = await asyncio.gather(*(
                    client.post("/items", json={"name": f"n{i}", "price": 1}, headers=admin) for i in range(5)))
        assert sorted(r.json()["id"] for r in responses) == [1, 2, 3, 4, 5]
''')
print("async test written")
```

### Run the suite

The example runs pytest in the temporary project and prints only the summary, without timings.

```python {cont=true}
import re

result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header"],
                        cwd=project, capture_output=True, text=True)
summary = [line for line in result.stdout.splitlines() if re.search(r"\d+ (passed|failed)", line)]
print(re.sub(r" in [\d.]+s", "", summary[-1]) if summary else result.stdout[-400:])
print("exit code:", result.returncode)
```

```text {filename="Output"}
['app.py']
conftest written
tests written
async test written
10 passed
exit code: 0
```

### Read the results

- The suite ran ten tests (one create, four invalid payloads, three roles, one 404, one async) and all passed. Every test used a fresh app and a fresh repository.
- The frozen clock made `created_at` exact, and nothing touched the network or a real database.
- The role matrix is one function with three rows. Adding a new role is one more row.

{{< part "ops" "A suite that stays healthy" >}}

- **Isolate every test.** Build the app and data per test (function scope fixtures). Shared global state, such as a module-level app or a shared database, produces tests that pass alone and fail together.
- **Use a real database in API tests when it matters.** SQLite in memory is fast, but a different engine hides bugs in SQL and transactions. Run PostgreSQL in CI (a service container, or Testcontainers), and give each test a transaction that is rolled back, or a fresh schema.
- **Keep time and randomness injectable.** A `get_clock` dependency, as above, replaces `freezegun` tricks. Seed random generators or inject ids.
- **Fake outbound calls at the boundary.** Replace your HTTP clients with `httpx.MockTransport` handlers, or fakes behind a `Protocol`. Add a test that fails on any real network call (for example by blocking sockets with `pytest-socket`).
- **Test the contract, not just the code.** Assert status codes and response bodies the way a client sees them. Store the OpenAPI document and compare it in CI, as the next lesson shows.
- **Cover failure paths.** The valuable tests are timeouts, 5xx from dependencies, duplicate requests and invalid input, not only the happy path.
- **Run in CI on every change, in parallel.** `pytest-xdist` (`-n auto`) shortens runs, which only works if tests are isolated. Fail the build on warnings that matter, such as unawaited coroutines.
- **Measure what matters.** Track flaky tests and fix or delete them quickly. Branch coverage shows untested code, but a high number does not prove quality.
- **Test migrations.** Apply them to an empty database and to a snapshot of production-like data in CI.

| Symptom | Likely cause | First action |
|---|---|---|
| Tests pass alone, fail together | Shared state between tests | Function-scoped fixtures, no globals |
| Overrides leak into other tests | `dependency_overrides` not cleaned up | Create a new app per test, or clear in teardown |
| Lifespan code does not run | `TestClient` used without `with` | `with TestClient(app) as client` |
| Async test is skipped or errors | No async plugin | Mark with `anyio` and define `anyio_backend` |

{{< part "impact" "What you can do now" >}}

- Structure tests as units, API tests and a few end-to-end checks, and say what each is for.
- Use an app factory, fixtures and `dependency_overrides` to isolate tests.
- Write parametrized tests for validation and authorization, and async tests that include the lifespan.
- Control time, randomness and outbound calls, and run the suite reliably in CI.

{{< callout type="exercise" title="Exercise: Test a rate-limited endpoint with a fake clock" >}}
You have `create_app(clock)` returning an app with `GET /ping` that allows 2 calls per 10 seconds per `X-Client` header, using the `clock` function you pass in (return 429 when over the limit). Write a pytest file that uses a fake clock fixture (`now = [0.0]`) and checks, in separate tests: (1) two calls pass and the third gets 429, (2) a different client is not affected, and (3) after the clock moves 10 seconds, the first client can call again. Run it with `pytest` as in the example and print the summary.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import re
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "app.py").write_text(textwrap.dedent('''
    from fastapi import FastAPI, Header, HTTPException

    def create_app(clock):
        app = FastAPI()
        calls: dict[str, list[float]] = {}

        @app.get("/ping")
        def ping(x_client: str = Header()):
            now = clock()
            recent = [t for t in calls.get(x_client, []) if now - t < 10]
            if len(recent) >= 2:
                calls[x_client] = recent
                raise HTTPException(429, "slow down")
            calls[x_client] = recent + [now]
            return {"ok": True}

        return app
'''))
(project / "test_ping.py").write_text(textwrap.dedent('''
    import pytest
    from fastapi.testclient import TestClient
    from app import create_app

    @pytest.fixture
    def now():
        return [0.0]

    @pytest.fixture
    def client(now):
        return TestClient(create_app(lambda: now[0]))

    def codes(client, name, count):
        return [client.get("/ping", headers={"X-Client": name}).status_code for _ in range(count)]

    def test_third_call_is_limited(client):
        assert codes(client, "a", 3) == [200, 200, 429]

    def test_other_clients_are_not_affected(client):
        codes(client, "a", 3)
        assert codes(client, "b", 2) == [200, 200]

    def test_window_slides(client, now):
        assert codes(client, "a", 3) == [200, 200, 429]
        now[0] += 10
        assert codes(client, "a", 1) == [200]
'''))
result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header"],
                        cwd=project, capture_output=True, text=True)
assert result.returncode == 0, result.stdout
assert "3 passed" in result.stdout
```

</details>

{{< quiz id="fa22a" q="How do you replace the database in an API test without patching imports?" options="app.dependency_overrides for the dependency that provides it|Edit the production settings file|Call the real database and clean up later" answer="0" explain="If the database is provided by a dependency, an override swaps in a test version for that app instance only." >}}

{{< quiz id="fa22b" q="Why does TestClient need a with block for some tests?" options="The with block runs the lifespan startup and shutdown|It makes requests faster|It enables HTTPS" answer="0" explain="Entering the client as a context manager runs lifespan events. Without it, startup code such as creating pools does not run." >}}

**Further reading**

- [FastAPI: Testing](https://fastapi.tiangolo.com/tutorial/testing/) and [Testing dependencies with overrides](https://fastapi.tiangolo.com/advanced/testing-dependencies/)
- [pytest documentation: fixtures and parametrization](https://docs.pytest.org/en/stable/how-to/fixtures.html)
- [AnyIO: Testing with AnyIO](https://anyio.readthedocs.io/en/stable/testing.html)
- [HTTPX: MockTransport](https://www.python-httpx.org/advanced/transports/#mock-transports)
- Brian Okken, *Python Testing with pytest*, 2nd edition (Pragmatic Bookshelf, 2022).
- Titus Winters, Tom Manshreck and Hyrum Wright, *Software Engineering at Google* (O'Reilly, 2020), the chapters on testing.
