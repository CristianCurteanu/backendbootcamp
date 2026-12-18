---
title: "OpenAPI and API Evolution"
linkTitle: "OpenAPI and API Evolution"
description: "Treat the OpenAPI document as a contract: stable operation ids, versioned routers, Deprecation and Sunset headers, and an automated breaking-change check."
weight: 4
---

{{< part "concept" "Your API is a promise to clients you cannot see" >}}

Once other teams or customers call your API, every response shape, parameter and status code is a promise. FastAPI generates an **OpenAPI** document from your code, and that document is the machine-readable form of the promise. Client generators, API gateways, documentation sites and contract tests all read it.

Two ideas make evolution safe:

- **The schema is an artifact you review.** Generate it in CI, store a snapshot, and look at the diff in the pull request, as you do for a database migration.
- **Changes are classified.** A change is **backward compatible** if old clients keep working: adding an endpoint, adding an optional request field, adding a response field. A change is **breaking** if some old client can fail: removing or renaming a field, making a parameter required, changing a type, tightening validation, or changing the meaning of a value.

When you must break the contract, you have three tools:

1. **Versioning.** Run the old and new shapes side by side (`/v1/...` and `/v2/...`), usually as separate routers or mounted sub-applications. Other schemes exist (a version header, or content negotiation), but a path prefix is the simplest to route, cache, log and debug.
2. **Deprecation signals.** Mark old operations as `deprecated` in OpenAPI, and send the `Deprecation` header (RFC 9745) and the `Sunset` header (RFC 8594) with a `Link` to the successor. Machines and humans then learn the timeline from the responses themselves.
3. **A migration window.** Measure who still calls the old version (per client, from logs and metrics), contact them, and only remove the version when the numbers allow it. After the sunset date, answer `410 Gone` with a message that points to the new version.

Prefer **additive evolution** first. Tolerant readers (clients that ignore unknown fields) and optional new fields let you avoid a new version for most changes.

```mermaid
flowchart LR
  C["Code change"] --> G["Generate OpenAPI"] --> D["Diff against snapshot"]
  D -->|"additive"| OK["Merge, update snapshot"]
  D -->|"breaking"| V["New version + Deprecation and Sunset on the old"]
```

{{< part "code" "Operation ids, versions, deprecation and a breaking-change check" >}}

### Stable operation ids

Generated client libraries name their methods after the `operationId`. FastAPI's default includes the path and method, so renaming a route path changes the client method name. A custom function gives ids like `users_get_user` that survive path changes.

```python {output=auto}
from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute
from pydantic import BaseModel, create_model

def operation_id(route: APIRoute) -> str:
    return f"{route.tags[0]}_{route.name}" if route.tags else route.name

class UserV1(BaseModel):
    id: int
    name: str

router = APIRouter(prefix="/users", tags=["users"], generate_unique_id_function=operation_id)

@router.get("/{user_id}", response_model=UserV1, summary="Fetch one user")
def get_user(user_id: int):
    return {"id": user_id, "name": "Ada"}

@router.get("", response_model=list[UserV1])
def list_users(limit: int = 10):
    return []

app = FastAPI(title="Shop API", version="1.0.0", summary="Orders and users")
app.include_router(router)

spec = app.openapi()
for path, methods in spec["paths"].items():
    for method, operation in methods.items():
        print(method.upper(), path, "->", operation["operationId"])
print(spec["info"]["title"], spec["info"]["version"], spec["openapi"][:1])
```

### Versioned routers with deprecation headers

The v1 router carries a dependency that adds the headers to every response, and it is marked `deprecated=True`, which sets the flag in the schema. `Deprecation` uses the date format of RFC 9745 (`@` and a Unix timestamp). `Sunset` is an HTTP date.

```python {cont=true}
from datetime import datetime, timezone
from email.utils import format_datetime
from fastapi import Depends, Response
from fastapi.testclient import TestClient

DEPRECATED_SINCE = datetime(2026, 12, 1, tzinfo=timezone.utc)
SUNSET = datetime(2027, 3, 31, 23, 59, 59, tzinfo=timezone.utc)

def announce_deprecation(response: Response) -> None:
    response.headers["Deprecation"] = f"@{int(DEPRECATED_SINCE.timestamp())}"
    response.headers["Sunset"] = format_datetime(SUNSET, usegmt=True)
    response.headers["Link"] = '</v2/users>; rel="successor-version"'

class UserV2(BaseModel):
    id: int
    full_name: str

v1 = APIRouter(prefix="/v1/users", tags=["users-v1"], deprecated=True,
               dependencies=[Depends(announce_deprecation)], generate_unique_id_function=operation_id)
v2 = APIRouter(prefix="/v2/users", tags=["users-v2"], generate_unique_id_function=operation_id)

@v1.get("/{user_id}", response_model=UserV1)
def get_user_v1(user_id: int):
    return {"id": user_id, "name": "Ada Lovelace"}

@v2.get("/{user_id}", response_model=UserV2)
def get_user_v2(user_id: int):
    return {"id": user_id, "full_name": "Ada Lovelace"}

api = FastAPI(title="Shop API", version="2.0.0")
api.include_router(v1)
api.include_router(v2)
client = TestClient(api)

old = client.get("/v1/users/1")
print(old.json(), {k: v for k, v in old.headers.items() if k in ("deprecation", "sunset", "link")})
print(client.get("/v2/users/1").json(), "deprecation" in client.get("/v2/users/1").headers)
paths = api.openapi()["paths"]
print(paths["/v1/users/{user_id}"]["get"].get("deprecated"), paths["/v2/users/{user_id}"]["get"].get("deprecated"))
```

### Separate documents with mounted sub-applications

When the versions differ a lot, mount each as its own `FastAPI` app. Each has its own `/openapi.json` and docs, so clients read only the version they use. The cost is separate middleware and dependency setup for each sub-application.

```python {cont=true}
root = FastAPI()
sub_v1 = FastAPI(title="Shop API v1", version="1.9.0")
sub_v2 = FastAPI(title="Shop API v2", version="2.0.0")

@sub_v1.get("/users/{user_id}", response_model=UserV1)
def sub_get_v1(user_id: int):
    return {"id": user_id, "name": "Ada"}

@sub_v2.get("/users/{user_id}", response_model=UserV2)
def sub_get_v2(user_id: int):
    return {"id": user_id, "full_name": "Ada"}

root.mount("/v1", sub_v1)
root.mount("/v2", sub_v2)
mounted = TestClient(root)
print(mounted.get("/v1/openapi.json").json()["info"]["title"], mounted.get("/v2/openapi.json").json()["info"]["title"])
print(mounted.get("/v1/users/3").json(), mounted.get("/v2/users/3").json())
```

### A breaking-change detector

The function compares two OpenAPI documents. It reports removed operations, parameters that became required, and response fields that disappeared. It resolves `$ref` links to the component schemas, because the response fields live there.

```python {cont=true}
def resolve(spec, schema):
    if "$ref" in schema:
        return spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[1]]
    return schema

def response_properties(spec, operation):
    content = operation.get("responses", {}).get("200", {}).get("content", {})
    schema = content.get("application/json", {}).get("schema")
    if schema is None:
        return {}
    schema = resolve(spec, schema)
    if schema.get("type") == "array":
        schema = resolve(spec, schema["items"])
    return resolve(spec, schema).get("properties", {})

def find_breaking(old, new):
    problems = []
    for path, methods in old["paths"].items():
        for method, operation in methods.items():
            label = f"{method.upper()} {path}"
            candidate = new["paths"].get(path, {}).get(method)
            if candidate is None:
                problems.append(f"removed operation: {label}")
                continue
            old_params = {(p["name"], p["in"]): p.get("required", False) for p in operation.get("parameters", [])}
            for param in candidate.get("parameters", []):
                key = (param["name"], param["in"])
                if param.get("required") and not old_params.get(key, False):
                    problems.append(f"{label}: parameter '{key[0]}' is now required")
            for field in response_properties(old, operation):
                if field not in response_properties(new, candidate):
                    problems.append(f"{label}: response field '{field}' removed")
    return problems

print(find_breaking(api.openapi(), api.openapi()))
```

### Run it on real changes

Three versions of a small API are built from one factory: the baseline, an additive change and a breaking one.

```python {cont=true}
def make_app(variant: str) -> FastAPI:
    app = FastAPI(generate_unique_id_function=lambda route: route.name)
    fields = {"id": (int, ...), "full_name": (str, ...)} if variant == "breaking" else {"id": (int, ...), "name": (str, ...)}
    if variant == "additive":
        fields["email"] = (str | None, None)
    User = create_model("User", **fields)

    @app.get("/users/{user_id}", response_model=User)
    def get_user(user_id: int):
        return {}

    if variant == "breaking":
        @app.get("/users")
        def list_users(limit: int):
            return []
    else:
        @app.get("/users")
        def list_users(limit: int = 10, cursor: str | None = None):
            return []
        @app.delete("/users/{user_id}")
        def delete_user(user_id: int):
            return None
    return app

base = make_app("base").openapi()
print("additive:", find_breaking(base, make_app("additive").openapi()))
for problem in find_breaking(base, make_app("breaking").openapi()):
    print("breaking:", problem)
```

### A contract snapshot as a test

Store a canonical form of the schema. A test fails if the current document has a breaking difference. An intended additive change just updates the snapshot in the same pull request, so reviewers see it.

```python {cont=true}
import json
import tempfile
from pathlib import Path

snapshot_file = Path(tempfile.mkdtemp()) / "openapi.snapshot.json"

def canonical(spec) -> str:
    return json.dumps(spec, sort_keys=True, indent=2)

def check_contract(current, update=False):
    if update or not snapshot_file.exists():
        snapshot_file.write_text(canonical(current))
        return []
    return find_breaking(json.loads(snapshot_file.read_text()), current)

print(check_contract(base))                                   # first run writes the snapshot
print(check_contract(make_app("additive").openapi()))           # additive: allowed
print(check_contract(make_app("breaking").openapi())[:1])       # breaking: reported
print(len(canonical(base).splitlines()) > 20)
```

```text {filename="Output"}
GET /users/{user_id} -> users_get_user
GET /users -> users_list_users
Shop API 1.0.0 3
{'id': 1, 'name': 'Ada Lovelace'} {'deprecation': '@1796083200', 'sunset': 'Wed, 31 Mar 2027 23:59:59 GMT', 'link': '</v2/users>; rel="successor-version"'}
{'id': 1, 'full_name': 'Ada Lovelace'} False
True None
Shop API v1 Shop API v2
{'id': 3, 'name': 'Ada'} {'id': 3, 'full_name': 'Ada'}
[]
additive: []
breaking: GET /users/{user_id}: response field 'name' removed
breaking: removed operation: DELETE /users/{user_id}
breaking: GET /users: parameter 'limit' is now required
[]
[]
["GET /users: parameter 'limit' is now required"]
True
```

### Read the results

- The operation ids use the tag and the function name, so a path rename keeps the client method name.
- The v1 response carried `Deprecation: @1796083200`, a `Sunset` HTTP date and a `Link` to the successor. The v2 response carried none. The schema marks only v1 as `deprecated`.
- The mounted sub-applications each publish their own document and title.
- The detector found nothing for an identical document and for the additive variant. For the breaking variant it listed the removed `DELETE`, the parameter that became required and the removed response field `name`. Note that the new field `full_name` is not reported, because adding a field is compatible.
- The snapshot check accepted the additive change and reported the breaking one, which is what you want in CI.

{{< part "ops" "Running an API over years" >}}

- **Publish the snapshot diff in review.** A required CI check that fails on breaking changes, unless the pull request carries an explicit approval label, stops accidental breaks. Tools such as `oasdiff` or `openapi-diff` cover many more cases (enum changes, type changes, security) than the short detector above.
- **Know your clients.** Log the client id (an API key id or a `User-Agent` header) and the API version for every request, and count per version and per client. You cannot sunset a version without knowing who is left.
- **Be tolerant on input, and strict on output.** Accept unknown optional input where it is safe, and keep response fields stable. Document which fields are nullable and which enum values may be added, and tell clients to handle unknown enum values.
- **Do not reuse a field name for new meaning.** Add a new field and deprecate the old one. Silent changes of meaning are the worst kind of break, because no diff tool can see them.
- **Set a clear deprecation policy.** For example: announce at least 6 months before removal, send `Deprecation` and `Sunset` headers from day one, email owners of active clients, and answer `410 Gone` with a `Link` to the successor after the date.
- **Version the schema, not only the code.** Keep `version` in `FastAPI(version=...)` aligned with releases, and expose a `/openapi.json` that is served from the deployed build, not generated on a developer machine.
- **Hide internal routes.** Use `include_in_schema=False` for health, metrics and admin routes so they do not become part of the public contract or a generated client.
- **Generate and test clients.** If you publish SDKs, generate them from the schema in CI and run a smoke test with the generated client against a test deployment.
- **Mind documentation exposure.** `/docs` and `/openapi.json` are useful in staging. In production decide on purpose whether they are public, and restrict them if the API is private.

| Symptom | Likely cause | First action |
|---|---|---|
| Generated client method names changed | Default operation id includes the path | Set `generate_unique_id_function` and keep ids stable |
| An old client broke after a release | A field was renamed or a parameter became required | Diff the schema in CI, restore the old field and add the new one |
| Cannot remove v1 | No data about who still calls it | Add client id and version to logs and metrics |
| Docs show internal endpoints | Routes included in the schema | `include_in_schema=False` or a separate internal app |

{{< part "impact" "What you can do now" >}}

- Treat the OpenAPI document as a reviewed contract with a stored snapshot.
- Classify changes as additive or breaking, and automate the check in CI.
- Run versions side by side with routers or mounted sub-applications, and announce retirement with `Deprecation`, `Sunset` and `Link` headers.
- Plan a deprecation policy backed by per-client usage data.

{{< callout type="exercise" title="Exercise: Detect a changed response field type" >}}
Extend the idea of the detector: write `type_changes(old, new)` that compares the response fields of `GET /items/{item_id}` in two OpenAPI documents and returns messages such as `field 'price' changed type from integer to string`. Build two small apps where `price` is `int` in the first and `str` in the second, and check that the function reports the change and reports nothing when the schemas are identical.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from fastapi import FastAPI
from pydantic import BaseModel, create_model

def make(price_type):
    Item = create_model("Item", id=(int, ...), price=(price_type, ...), __base__=BaseModel)
    app = FastAPI()

    @app.get("/items/{item_id}", response_model=Item)
    def read_item(item_id: int):
        return {}

    return app.openapi()

def properties(spec):
    schema = spec["paths"]["/items/{item_id}"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    name = schema["$ref"].rsplit("/", 1)[1]
    return spec["components"]["schemas"][name]["properties"]

def type_changes(old, new):
    old_props, new_props = properties(old), properties(new)
    return [f"field '{name}' changed type from {prop['type']} to {new_props[name]['type']}"
            for name, prop in old_props.items()
            if name in new_props and prop.get("type") != new_props[name].get("type")]

assert type_changes(make(int), make(int)) == []
assert type_changes(make(int), make(str)) == ["field 'price' changed type from integer to string"]
```

</details>

{{< quiz id="fa24a" q="Which change is backward compatible for existing clients?" options="Adding an optional field to a response|Renaming a response field|Making an optional query parameter required" answer="0" explain="Clients that ignore unknown fields keep working. Renames and newly required parameters break callers that rely on the old shape." >}}

{{< quiz id="fa24b" q="What do the Deprecation and Sunset headers tell a client?" options="That the operation is deprecated, and when it will stop working|That the server is overloaded|That the response is cached" answer="0" explain="Deprecation marks an operation as deprecated (RFC 9745). Sunset gives the date it is expected to become unavailable (RFC 8594)." >}}

**Further reading**

- [OpenAPI Specification](https://spec.openapis.org/oas/latest.html)
- [FastAPI: Generate clients](https://fastapi.tiangolo.com/advanced/generate-clients/) and [Path operation advanced configuration](https://fastapi.tiangolo.com/advanced/path-operation-advanced-configuration/)
- [RFC 9745: The Deprecation HTTP Response Header Field](https://www.rfc-editor.org/rfc/rfc9745)
- [RFC 8594: The Sunset HTTP Header Field](https://www.rfc-editor.org/rfc/rfc8594)
- [oasdiff: OpenAPI diff and breaking-change detection](https://github.com/oasdiff/oasdiff)
- Arnaud Lauret, *The Design of Web APIs*, 2nd edition (Manning, 2024).
- Mike Amundsen, *RESTful Web API Patterns and Practices Cookbook* (O'Reilly, 2022).
