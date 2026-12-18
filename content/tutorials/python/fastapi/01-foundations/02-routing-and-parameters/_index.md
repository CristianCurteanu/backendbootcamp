---
title: "Routing and Parameters"
linkTitle: "Routing and Parameters"
description: "Declare path, query, header and cookie parameters with type hints and Annotated, group routes with APIRouter, and learn matching order and validation errors."
weight: 2
---

{{< part "concept" "Parameters are declared, not parsed" >}}

In FastAPI you never read a request by hand. You declare what you expect in the **function signature**, and FastAPI finds each value in the request, converts it to the right type, validates it, and passes it in. If conversion fails, the client gets a **422 Unprocessable Content** response that says which field was wrong, and your function does not run.

Where a value comes from is decided by simple rules:

- A name that appears in the path template, such as `{item_id}`, is a **path parameter**.
- A simple type (`int`, `str`, `bool`, `float`) that is not in the path is a **query parameter**.
- A Pydantic model is a **JSON body** (next lesson).
- `Header()`, `Cookie()`, `Query()`, `Path()`, `Body()` and `Form()` say so explicitly, and carry constraints such as `ge=1` or `max_length=20`.

Use **`Annotated`** to attach this metadata to a type: `item_id: Annotated[int, Path(ge=1)]`. It keeps defaults honest, works with the type checker, and lets you name a reusable type once.

Routes are matched **in the order you declare them**. A fixed path such as `/users/me` must be declared before `/users/{user_id}`, or the dynamic route takes it. As an API grows, `APIRouter` groups routes with a shared prefix, tags and dependencies, so the app is built from small pieces.

```mermaid
flowchart LR
  R["Request"] --> P["Match path, in declaration order"] --> V["Convert and validate parameters"]
  V -- "valid" --> E["Call endpoint"]
  V -- "invalid" --> X["422 with error details"]
```

{{< part "code" "Declaring and validating parameters" >}}

### Path and query parameters

The path template names the path parameters. Other simple parameters are query parameters, and a default makes one optional.

```python {output=auto}
from typing import Annotated
from fastapi import FastAPI, Path, Query
from fastapi.testclient import TestClient

app = FastAPI()

@app.get("/items/{item_id}")
def read_item(
    item_id: Annotated[int, Path(ge=1, description="Item id")],
    q: Annotated[str | None, Query(max_length=20)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
):
    return {"item_id": item_id, "q": q, "limit": limit}

client = TestClient(app)
print(client.get("/items/7?q=pen&limit=5").json())
print(client.get("/items/7").json())
```

### What a validation error looks like

An invalid value never reaches your function. The response lists each problem with its location in the request.

```python {cont=true}
bad = client.get("/items/0?limit=500")
print(bad.status_code)
for error in bad.json()["detail"]:
    print(error["loc"], error["type"])
print(client.get("/items/abc").json()["detail"][0]["msg"])
```

### Lists, enums and booleans

A query parameter can repeat to make a list, an `Enum` limits the allowed values, and booleans accept the usual spellings.

```python {cont=true}
from enum import Enum

class Sort(str, Enum):
    price = "price"
    name = "name"

@app.get("/search")
def search(
    tags: Annotated[list[str], Query()] = [],
    sort: Sort = Sort.name,
    in_stock: bool = False,
):
    return {"tags": tags, "sort": sort.value, "in_stock": in_stock}

print(client.get("/search?tags=a&tags=b&sort=price&in_stock=yes").json())
print(client.get("/search?sort=size").status_code)
```

### Headers and cookies

`Header()` converts `user_agent` to the header name `user-agent` for you. `Cookie()` reads a cookie by name.

```python {cont=true}
from fastapi import Cookie, Header

@app.get("/whoami")
def whoami(
    user_agent: Annotated[str | None, Header()] = None,
    session: Annotated[str | None, Cookie()] = None,
):
    return {"user_agent": user_agent, "session": session}

print(client.get("/whoami", headers={"User-Agent": "probe"}, cookies={"session": "abc"}).json())
```

### Route order and APIRouter

Declare fixed paths before dynamic ones. A router collects related routes, and `include_router` mounts them under a prefix.

```python {cont=true}
from fastapi import APIRouter

users = APIRouter(prefix="/users", tags=["users"])

@users.get("/me")
def me():
    return {"user": "current"}

@users.get("/{user_id}")
def get_user(user_id: int):
    return {"user_id": user_id}

app.include_router(users)
print(client.get("/users/me").json(), client.get("/users/5").json())
print(sorted(path for path in app.openapi()["paths"] if path.startswith("/users")))
```

### File-like paths and status codes

The `:path` converter keeps slashes in a parameter. A decorator can set the success status code.

```python {cont=true}
from fastapi import status

@app.get("/files/{file_path:path}")
def read_file(file_path: str):
    return {"file_path": file_path}

@app.post("/jobs", status_code=status.HTTP_202_ACCEPTED)
def create_job():
    return {"state": "queued"}

print(client.get("/files/a/b/c.txt").json())
print(client.post("/jobs").status_code)
```

```text {filename="Output"}
{'item_id': 7, 'q': 'pen', 'limit': 5}
{'item_id': 7, 'q': None, 'limit': 10}
422
['path', 'item_id'] greater_than_equal
['query', 'limit'] less_than_equal
Input should be a valid integer, unable to parse string as an integer
{'tags': ['a', 'b'], 'sort': 'price', 'in_stock': True}
422
{'user_agent': 'probe', 'session': 'abc'}
{'user': 'current'} {'user_id': 5}
['/users/me', '/users/{user_id}']
{'file_path': 'a/b/c.txt'}
202
```

### Read the results

- `limit=500` and `item_id=0` both failed the constraints, and the error `loc` tells the client the exact place, such as `["query", "limit"]`. Your function ran for neither.
- Repeating `tags` produced a list, and `in_stock=yes` became `True`. FastAPI did the conversion, so the endpoint code stays free of parsing.
- `/users/me` reached the fixed route because it was declared before `/users/{user_id}`. Swap the two and `me` would fail to convert to an `int`.

{{< part "ops" "Parameters in production" >}}

- **Constrain everything that comes from outside.** Use `ge`, `le`, `max_length` and `pattern` so that a client cannot send a 10 MB query string or `limit=10000000`. The limit protects your database as well as your validation.
- **Do not trust path text.** With `{file_path:path}`, a value such as `../../etc/passwd` arrives as given. Resolve it against a base directory and check that the result is inside it before opening any file.
- **Keep the 422 format stable.** Clients and tests depend on `detail[].loc` and `type`. If you replace the handler (next lessons), keep those fields or version the change.
- **Avoid mutable defaults in your own code.** `tags: list[str] = []` is safe here because FastAPI copies defaults, but the habit is wrong in plain Python. Prefer `Query(default_factory=list)` in new code.
- **Name routers by area.** A router per resource (`users`, `orders`) with `prefix` and `tags` keeps `/docs` readable and makes it clear where a route lives.
- **Log, do not print, rejected input** at a low level. A spike of 422 responses is a signal of a broken client or a probe.

| Symptom | Likely cause | First action |
|---|---|---|
| `/users/me` returns 422 for `user_id` | Dynamic route declared before the fixed one | Reorder the routes |
| A boolean is always `True` | The client sends a string such as `"false"` with a non-standard form | Check accepted spellings, or use a model |
| 404 for a route that exists in the router | `include_router` missing, or prefix added twice | List the paths in `app.openapi()["paths"]` |
| Docs show no description for a parameter | No `description` in `Path()` or `Query()` | Add metadata in `Annotated` |

{{< part "impact" "What you can do now" >}}

- Declare path, query, header and cookie parameters with constraints, and read the validation errors.
- Use `Annotated` to attach metadata and keep defaults separate from it.
- Group routes with `APIRouter` and avoid route-order bugs.
- Treat parameters as untrusted input with explicit limits.

{{< callout type="exercise" title="Exercise: A paginated list endpoint" >}}
Write a router mounted at `/books` with `GET /books` that takes `page` (integer, at least 1, default 1), `size` (integer from 1 to 50, default 10) and an optional `genre` query parameter limited to the values `fiction`, `science` and `history` (use an `Enum`). It returns `{"page": ..., "size": ..., "genre": ..., "offset": ...}` where `offset = (page - 1) * size`. Add `GET /books/{book_id}` that accepts a positive integer. Check that `size=51` gives a 422, and that `/books/latest` returns 422 (it is not an integer).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from enum import Enum
from typing import Annotated
from fastapi import APIRouter, FastAPI, Path, Query
from fastapi.testclient import TestClient

class Genre(str, Enum):
    fiction = "fiction"
    science = "science"
    history = "history"

router = APIRouter(prefix="/books", tags=["books"])

@router.get("")
def list_books(
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=50)] = 10,
    genre: Genre | None = None,
):
    return {"page": page, "size": size, "genre": genre.value if genre else None, "offset": (page - 1) * size}

@router.get("/{book_id}")
def get_book(book_id: Annotated[int, Path(ge=1)]):
    return {"book_id": book_id}

app = FastAPI()
app.include_router(router)
client = TestClient(app)

assert client.get("/books?page=3&size=20&genre=science").json() == {"page": 3, "size": 20, "genre": "science", "offset": 40}
assert client.get("/books").json()["offset"] == 0
assert client.get("/books?size=51").status_code == 422
assert client.get("/books?genre=poetry").status_code == 422
assert client.get("/books/latest").status_code == 422
assert client.get("/books/0").status_code == 422
assert client.get("/books/9").json() == {"book_id": 9}
```

</details>

{{< quiz id="fa2a" q="Where does FastAPI look for a parameter named item_id when the route is /items/{item_id}?" options="In the path|In the query string|In the JSON body" answer="0" explain="A name that appears in the path template is a path parameter. Other simple types default to query parameters." >}}

{{< quiz id="fa2b" q="Why must /users/me be declared before /users/{user_id}?" options="Routes are matched in declaration order|FastAPI sorts routes alphabetically|Dynamic routes are always tried last" answer="0" explain="The first matching route wins. If the dynamic route comes first, it takes me and fails to convert it to an int." >}}

**Further reading**

- [FastAPI: Path parameters and numeric validations](https://fastapi.tiangolo.com/tutorial/path-params-numeric-validations/)
- [FastAPI: Query parameters and string validations](https://fastapi.tiangolo.com/tutorial/query-params-str-validations/)
- [FastAPI: Bigger applications with APIRouter](https://fastapi.tiangolo.com/tutorial/bigger-applications/)
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html)
- François Voron, *Building Data Science Applications with FastAPI*, 2nd edition (Packt, 2023).
