---
title: "Routing, Views and Request Data"
linkTitle: "Routing, Views and Request Data"
description: "Design URLs with converters and url_for, write method views, read query, form and JSON input safely, and shape responses, redirects and status codes."
weight: 2
---

{{< part "concept" "URLs are an API, and input is untrusted" >}}

A route maps a URL pattern and an HTTP method to a **view**, a callable that returns a response. Flask compiles all routes into a Werkzeug **URL map** at start-up, and this map works in both directions: it matches an incoming path to a view, and `url_for("endpoint", **values)` builds a path from an endpoint name. Generating URLs with `url_for` (never by string concatenation) keeps links correct when a route moves, when the app is mounted under a prefix, or when a blueprint renames an endpoint.

Three details trip people up:

- **Converters** validate and convert path parts: `<int:id>`, `<uuid:token>`, `<path:rest>`. A failing conversion is a `404`, which is the right answer for "this resource does not exist". You can write your own for a domain type such as a slug or a date.
- **Trailing slashes.** `@app.get("/users/")` redirects `/users` to `/users/` with a `308`, while a route declared without the slash answers `404` for `/users/`. Pick one style for the whole API.
- **Methods.** `@app.get`, `@app.post` and friends declare the allowed method. Flask answers `405 Method Not Allowed` with an `Allow` header, and automatically adds `HEAD` and `OPTIONS`. Do not branch on `request.method` inside a view that serves several verbs when separate views would be clearer. For resources with several verbs, use a class-based **`MethodView`**, which maps methods to class methods.

Input reaches a view through the `request` object, and every part is **untrusted**: `request.args` (query string), `request.form` and `request.files` (form bodies), `request.get_json()` (JSON body), `request.headers` and `request.cookies`. Parse and validate it at the edge. `request.args.get("page", 1, type=int)` converts, and returns the default if conversion fails. `request.get_json()` raises `415 Unsupported Media Type` for a wrong content type and `400 Bad Request` for malformed JSON, which is exactly the HTTP behavior you want from a public API.

A view's return value becomes a response: a string (HTML), a `dict` or `list` (JSON), a `Response`, or a tuple `(body, status, headers)`. Return the right **status code** (`201` for a created resource with a `Location` header, `204` for no content, `303` after a form post) so that clients and caches behave correctly.

```mermaid
flowchart LR
  U["/orders/42/?expand=items"] --> M["URL map: match + convert"]
  M -->|"converter fails or no rule"| N["404"]
  M -->|"wrong verb"| X["405 + Allow"]
  M --> V["view(order_id=42)"]
  V --> R["request.args / get_json: parse + validate"]
  R --> O["response: body, status, headers"]
```

{{< part "code" "A small orders API, built up in layers" >}}

### Routes, converters and `url_for`

The app declares a list route (with a trailing slash), a detail route with an `int` converter and a `uuid` route. `url_for` builds URLs from endpoint names, and extra values become the query string.

```python {output=auto}
import uuid
from flask import Flask, abort, jsonify, redirect, request, url_for

app = Flask(__name__)
ORDERS = {1: {"id": 1, "item": "keyboard", "qty": 2}, 2: {"id": 2, "item": "monitor", "qty": 1}}
TOKENS = {uuid.UUID("12345678-1234-5678-1234-567812345678"): "demo token"}

@app.get("/orders/")
def list_orders():
    return {"orders": list(ORDERS.values())}

@app.get("/orders/<int:order_id>")
def get_order(order_id):
    order = ORDERS.get(order_id)
    if order is None:
        abort(404, description=f"order {order_id} does not exist")
    return order

@app.get("/tokens/<uuid:token>")
def get_token(token):
    return {"token": str(token), "label": TOKENS.get(token, "unknown")}

with app.test_request_context():
    print(url_for("get_order", order_id=7), url_for("list_orders", page=2, sort="item"))
    print(url_for("get_token", token=uuid.UUID(int=1)))
```

### A custom converter

A converter turns a path segment into a Python value and back. This one accepts only ISO dates and returns a `date`. Registering it is a setup step, so it comes before the routes that use it.

```python {cont=true}
from datetime import date
from werkzeug.routing import BaseConverter, ValidationError

class IsoDateConverter(BaseConverter):
    regex = r"\d{4}-\d{2}-\d{2}"

    def to_python(self, value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise ValidationError()

    def to_url(self, value):
        return value.isoformat()

app.url_map.converters["isodate"] = IsoDateConverter

@app.get("/reports/<isodate:day>")
def report(day):
    return {"day": day.isoformat(), "weekday": day.strftime("%A")}

with app.test_request_context():
    print(url_for("report", day=date(2026, 3, 1)))
```

### Reading and validating input

Query parameters get a type and a default, and the page size is clamped. A POST body must be JSON, and the view checks the fields itself before touching state. Returning `(body, 201, headers)` sets the status and the `Location` header.

```python {cont=true}
@app.get("/search")
def search():
    page = max(request.args.get("page", 1, type=int), 1)
    size = min(request.args.get("size", 10, type=int), 50)
    tags = request.args.getlist("tag")
    return {"page": page, "size": size, "tags": tags}

@app.post("/orders/")
def create_order():
    body = request.get_json()                      # 415 if not JSON, 400 if malformed
    errors = {}
    if not isinstance(body.get("item"), str) or not body["item"].strip():
        errors["item"] = "required, non-empty string"
    if not isinstance(body.get("qty"), int) or isinstance(body.get("qty"), bool) or body["qty"] < 1:
        errors["qty"] = "required, integer >= 1"
    if errors:
        return {"errors": errors}, 422
    order_id = max(ORDERS) + 1
    ORDERS[order_id] = {"id": order_id, "item": body["item"].strip(), "qty": body["qty"]}
    return ORDERS[order_id], 201, {"Location": url_for("get_order", order_id=order_id)}
```

### A method view for a resource with several verbs

`MethodView` maps HTTP methods to class methods and lets you attach decorators to every method with the `decorators` attribute. `add_url_rule` registers it with an endpoint name.

```python {cont=true}
from flask.views import MethodView

def require_key(view):
    from functools import wraps
    @wraps(view)
    def wrapper(*args, **kwargs):
        if request.headers.get("X-Api-Key") != "secret":
            abort(401)
        return view(*args, **kwargs)
    return wrapper

class OrderAPI(MethodView):
    decorators = [require_key]

    def put(self, order_id):
        order = ORDERS.get(order_id) or abort(404)
        order["qty"] = request.get_json()["qty"]
        return order

    def delete(self, order_id):
        ORDERS.pop(order_id, None)
        return "", 204

app.add_url_rule("/admin/orders/<int:order_id>", view_func=OrderAPI.as_view("admin_order"))

@app.get("/old-orders")
def old_orders():
    return redirect(url_for("list_orders"), code=301)
```

### Call every route and read the status lines

The test client sends requests through the same URL map and hooks as a real server. Each line prints the status and the part of the response that matters.

```python {cont=true}
c = app.test_client()
print(c.get("/orders/1").get_json())
print(c.get("/orders/99").status_code, c.get("/orders/abc").status_code, c.get("/orders").status_code, c.get("/orders", follow_redirects=False).headers["Location"])
print(c.post("/orders/1").status_code, c.post("/orders/1").headers["Allow"])
print(c.get("/reports/2026-03-01").get_json(), c.get("/reports/2026-13-45").status_code)
print(c.get("/search?page=0&size=999&tag=a&tag=b&extra=1").get_json())
print(c.get("/search?page=abc").get_json())
created = c.post("/orders/", json={"item": " mouse ", "qty": 3})
print(created.status_code, created.headers["Location"], created.get_json())
print(c.post("/orders/", json={"item": "", "qty": 0}).get_json())
print(c.post("/orders/", data="item=x").status_code, c.post("/orders/", data="{bad", content_type="application/json").status_code)
print(c.put("/admin/orders/1", json={"qty": 5}).status_code, c.put("/admin/orders/1", json={"qty": 5}, headers={"X-Api-Key": "secret"}).get_json())
print(c.delete("/admin/orders/1", headers={"X-Api-Key": "secret"}).status_code, c.get("/old-orders").status_code)
```

```text {filename="Output"}
/orders/7 /orders/?page=2&sort=item
/tokens/00000000-0000-0000-0000-000000000001
/reports/2026-03-01
{'id': 1, 'item': 'keyboard', 'qty': 2}
404 404 308 http://localhost/orders/
405 OPTIONS, HEAD, GET
{'day': '2026-03-01', 'weekday': 'Sunday'} 404
{'page': 1, 'size': 50, 'tags': ['a', 'b']}
{'page': 1, 'size': 10, 'tags': []}
201 /orders/3 {'id': 3, 'item': 'mouse', 'qty': 3}
{'errors': {'item': 'required, non-empty string', 'qty': 'required, integer >= 1'}}
415 400
401 {'id': 1, 'item': 'keyboard', 'qty': 5}
204 301
```

### Read the results

- `url_for` built `/orders/7` and a query string from the extra values, and the custom converter turned a `date` into `/reports/2026-03-01`.
- `/orders/99` gave `404`, and `/orders/abc` gave `404` as well, because the `int` converter did not match. `/orders` redirected to `/orders/` with the trailing slash, and a `POST` to a `GET` route gave `405` with an `Allow` header.
- The report route accepted a real date and rejected `2026-13-45`, because `to_python` raised `ValidationError`.
- `page=0` was clamped to 1 and `size=999` to 50, a bad `page=abc` fell back to the default, and `getlist` returned both tags. Unknown parameters were ignored.
- A valid POST returned `201` with a `Location` header and trimmed input, the invalid one returned field errors with `422`, a form body returned `415` and malformed JSON returned `400`.
- The method view rejected a call without the key (`401`) and accepted one with it, and `delete` returned `204` with no body.

{{< part "ops" "Operating a route table" >}}

- **List your routes.** `flask routes` prints every rule, method and endpoint. Review it in code review and in CI, to catch an accidentally exposed debug route or a missing method restriction.
- **Pick one trailing-slash policy** and keep it. Set `app.url_map.strict_slashes = False` for an API where clients are inconsistent, or standardize on one form and let redirects teach clients. Redirects cost a round trip, and some clients drop the body on a redirected POST.
- **Limit request size.** Set `MAX_CONTENT_LENGTH` (and in Flask 3.1 `MAX_FORM_MEMORY_SIZE`) so a client cannot upload gigabytes. Oversized bodies are answered with `413`. Also limit it at the reverse proxy.
- **Return consistent errors.** One JSON shape for every error (see the error handling lesson) makes clients simpler and logs easier to search.
- **Never trust the content type or `request.json` shape.** Validate field types, sizes and ranges, and reject unknown fields when the API is strict. Validation gets its own lesson in this tutorial.
- **Use correct status codes and caching headers.** `201` plus `Location`, `204`, `304` with ETags, `409` for conflicts, `422` or `400` for validation. Do not return `200` with an error in the body.
- **Mind URL length and enumeration.** Do not put secrets in URLs (they appear in logs), and do not expose sequential ids when guessing them is a risk. Use `uuid` or check ownership on every access.

| Symptom | Likely cause | First action |
|---|---|---|
| `404` on a URL that looks right | Converter mismatch or trailing-slash difference | Run `flask routes`, check the converter and the slash |
| `405` for a valid verb | The route declares different methods, or `OPTIONS` preflight is blocked | Check `Allow`, add the method, configure CORS |
| POST body is lost after a redirect | A `301` or `302` redirect changed POST to GET | Use `307` or `308`, or redirect to the canonical URL directly |
| `415` or `400` from `get_json()` | Client sent the wrong content type or malformed JSON | Fix the client, or use `get_json(silent=True)` and a custom error |

{{< part "impact" "What you can do now" >}}

- Design URLs with converters and build them only with `url_for`.
- Read query, JSON and header input with types, defaults and limits, and fail with the right status code.
- Use `MethodView` and decorators for resources, and return responses with correct status codes and headers.
- Inspect the route table as part of review.

{{< callout type="exercise" title="Exercise: A slug converter and a paged list" >}}
Build an app with a custom converter `slug` that accepts only lowercase letters, digits and hyphens (regex `[a-z0-9]+(?:-[a-z0-9]+)*`) and a route `/articles/<slug:name>` that returns `{"slug": name}`. Add `/articles/` which takes `?page` and `?size` as integers (defaults 1 and 10, size at most 20) and returns them. Check that `/articles/hello-world` works, `/articles/Hello_World` gives `404`, a bad `size=abc` falls back to 10, `size=500` is clamped to 20, and `url_for` builds `/articles/my-post`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from flask import Flask, request, url_for
from werkzeug.routing import BaseConverter

class SlugConverter(BaseConverter):
    regex = r"[a-z0-9]+(?:-[a-z0-9]+)*"

app = Flask(__name__)
app.url_map.converters["slug"] = SlugConverter

@app.get("/articles/<slug:name>")
def article(name):
    return {"slug": name}

@app.get("/articles/")
def articles():
    page = max(request.args.get("page", 1, type=int), 1)
    size = min(request.args.get("size", 10, type=int), 20)
    return {"page": page, "size": size}

client = app.test_client()
assert client.get("/articles/hello-world").get_json() == {"slug": "hello-world"}
assert client.get("/articles/Hello_World").status_code == 404
assert client.get("/articles/?size=abc").get_json()["size"] == 10
assert client.get("/articles/?size=500").get_json()["size"] == 20
with app.test_request_context():
    assert url_for("article", name="my-post") == "/articles/my-post"
```

</details>

{{< quiz id="fl12a" q="Why build links with url_for and not by joining strings?" options="Links stay correct when routes, prefixes or blueprint names change|It is faster at runtime|Browsers require it" answer="0" explain="url_for reads the URL map, so a renamed route or a mounted prefix updates every link automatically." >}}

{{< quiz id="fl12b" q="A client sends a POST with a form body to a view that calls request.get_json(). What happens?" options="Flask answers 415 Unsupported Media Type|The form is converted to JSON|The view returns None" answer="0" explain="get_json() requires a JSON content type. A missing or wrong type gives 415 and malformed JSON gives 400, unless you pass silent=True." >}}

**Further reading**

- [Flask documentation: Quickstart: Routing](https://flask.palletsprojects.com/en/stable/quickstart/#routing) and [Class-based views](https://flask.palletsprojects.com/en/stable/views/)
- [Werkzeug documentation: Routing](https://werkzeug.palletsprojects.com/en/stable/routing/)
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html), sections on methods and status codes
- Roy T. Fielding, *Architectural Styles and the Design of Network-based Software Architectures* (doctoral dissertation, University of California, Irvine, 2000), chapter 5.
- Leonard Richardson and Mike Amundsen, *RESTful Web APIs* (O'Reilly, 2013).
- Miguel Grinberg, *Flask Web Development*, 2nd edition (O'Reilly, 2018).
