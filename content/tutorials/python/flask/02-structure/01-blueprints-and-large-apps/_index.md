---
title: "Blueprints and Large Applications"
linkTitle: "Blueprints and Large Apps"
description: "Split a Flask app into blueprints: prefixes, endpoint names, scoped hooks and error handlers, nesting, API versions, and a layout that avoids import cycles."
weight: 1
---

{{< part "concept" "Blueprints are routes you can mount" >}}

A **blueprint** is a bundle of routes, hooks, error handlers, templates and static files that is not tied to an application until you **register** it. `Blueprint("orders", __name__, url_prefix="/orders")` records the operations you declare, and `app.register_blueprint(bp)` replays them onto an app, adding a prefix and prefixing every endpoint with the blueprint name (`orders.list_orders`). This gives you three things that a single `app` object cannot:

- **Modularity.** Each feature (billing, users, admin) owns its views, templates and tests, in its own package, and the factory just registers them.
- **Namespacing.** Endpoint names are `blueprint.function`, so two features can both have a function called `index`. Inside a blueprint, `url_for(".detail")` means "my own endpoint".
- **Reuse and versioning.** The same blueprint can be registered more than once, under different prefixes and names (for example `/v1` and `/v2` of an API), and blueprints can be nested (`parent.register_blueprint(child)`).

Scoping rules are the part that surprises people. `@bp.before_request` and `@bp.errorhandler` apply **only to requests handled by that blueprint**, while `@bp.before_app_request`, `@bp.app_errorhandler` and `@bp.app_template_filter` apply to the **whole application**. A blueprint-level `404` handler never sees a 404 for a URL that no route matched, because there is no blueprint for that request yet. Use an app-level handler for that.

For large code bases the layout matters as much as the API. A reliable structure is one package per domain, each with `views.py` (the blueprint and routes), `services.py` (business logic with no Flask imports) and `models.py`, plus a top-level `create_app` that imports and registers the blueprints **inside the function**. The services layer is what makes the code testable without HTTP, and it removes most circular imports, because views depend on services and models, and nothing depends on views.

```mermaid
flowchart TD
  F["create_app()"] --> B1["orders blueprint /orders"]
  F --> B2["users blueprint /users"]
  F --> B3["api v1 /api/v1"]
  F --> B4["api v2 /api/v2"]
  B3 --> S["services (no Flask imports)"]
  B4 --> S
  B1 --> S
  S --> M["models and database"]
```

{{< part "code" "Three blueprints, a versioned API and scoped handlers" >}}

### Define a blueprint

The orders blueprint has a prefix, a list route and a detail route. The services are plain functions, so they can be tested without Flask. Inside the blueprint, `url_for(".detail", ...)` refers to its own endpoint.

```python {output=auto}
from flask import Blueprint, Flask, abort, g, jsonify, request, url_for

ORDERS = {1: {"id": 1, "total": 2500}, 2: {"id": 2, "total": 900}}

def find_order(order_id):
    return ORDERS.get(order_id)

orders = Blueprint("orders", __name__, url_prefix="/orders")

@orders.get("/")
def index():
    return {"orders": [{"id": o["id"], "url": url_for(".detail", order_id=o["id"])} for o in ORDERS.values()]}

@orders.get("/<int:order_id>")
def detail(order_id):
    order = find_order(order_id)
    if order is None:
        abort(404)
    return order
```

### Scoped hooks and error handlers

The `before_request` below only runs for the orders blueprint. The `errorhandler` only handles `404` raised by orders views. A `before_app_request` runs for every request and is the right place for app-wide work such as a request id.

```python {cont=true}
@orders.before_request
def tag_blueprint():
    g.area = "orders"

@orders.errorhandler(404)
def order_not_found(error):
    return {"error": "order not found", "area": g.area}, 404

@orders.before_app_request
def request_id():
    g.request_id = request.headers.get("X-Request-ID", "none")

users = Blueprint("users", __name__, url_prefix="/users")

@users.get("/<int:user_id>")
def user_detail(user_id):
    if user_id != 1:
        abort(404)
    return {"id": 1, "name": "Ada", "area": getattr(g, "area", None), "request_id": g.request_id}
```

### A versioned API from one blueprint factory

A function that builds a blueprint is the simplest way to register the same behavior twice. Each version has its own name (so endpoint names do not collide) and prefix. Version 2 changes the response shape, and shares the service function.

```python {cont=true}
def make_api(version, shape):
    api = Blueprint(f"api_v{version}", __name__, url_prefix=f"/api/v{version}")

    @api.get("/orders/<int:order_id>")
    def order(order_id):
        found = find_order(order_id) or abort(404)
        return shape(found)

    return api

api_v1 = make_api(1, lambda o: {"id": o["id"], "total": o["total"]})
api_v2 = make_api(2, lambda o: {"id": o["id"], "total": {"amount": o["total"], "currency": "USD"}})

admin = Blueprint("admin", __name__, url_prefix="/admin")
stats = Blueprint("stats", __name__, url_prefix="/stats")

@stats.get("/")
def stats_index():
    return {"orders": len(ORDERS)}

admin.register_blueprint(stats)                       # nested: /admin/stats/
```

### Register everything in the factory and inspect the map

Registration happens inside `create_app`, which keeps imports cycle-free. `url_map` shows the final endpoint names, which include the nesting.

```python {cont=true}
def create_app():
    app = Flask(__name__)
    for blueprint in (orders, users, api_v1, api_v2, admin):
        app.register_blueprint(blueprint)

    @app.errorhandler(404)
    def app_not_found(error):
        return {"error": "no such route", "path": request.path}, 404

    return app

app = create_app()
for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
    if rule.endpoint != "static":
        print(f"{rule.rule:32} {rule.endpoint}")
```

### Exercise the scoping rules

The same 404 looks different depending on which handler sees it. The `X-Request-ID` header proves that the app-wide hook runs for the users blueprint too.

```python {cont=true}
c = app.test_client()
print(c.get("/orders/").get_json())
print(c.get("/orders/99").get_json())
print(c.get("/users/1", headers={"X-Request-ID": "r-7"}).get_json())
print(c.get("/users/2").get_json())
print(c.get("/nothing").get_json())
print(c.get("/api/v1/orders/1").get_json(), c.get("/api/v2/orders/1").get_json())
print(c.get("/admin/stats/").get_json())
```

```text {filename="Output"}
/admin/stats/                    admin.stats.stats_index
/api/v1/orders/<int:order_id>    api_v1.order
/api/v2/orders/<int:order_id>    api_v2.order
/orders/                         orders.index
/orders/<int:order_id>           orders.detail
/users/<int:user_id>             users.user_detail
{'orders': [{'id': 1, 'url': '/orders/1'}, {'id': 2, 'url': '/orders/2'}]}
{'area': 'orders', 'error': 'order not found'}
{'area': None, 'id': 1, 'name': 'Ada', 'request_id': 'r-7'}
{'error': 'no such route', 'path': '/users/2'}
{'error': 'no such route', 'path': '/nothing'}
{'id': 1, 'total': 2500} {'id': 1, 'total': {'amount': 2500, 'currency': 'USD'}}
{'orders': 2}
```

### Read the results

- The URL map lists every endpoint with its blueprint prefix, such as `orders.detail`, `api_v1.order` and `admin.stats.stats_index`. The nested blueprint's endpoint carries both names.
- `/orders/99` used the blueprint handler (it includes `area: orders`), while `/users/2` and `/nothing` fell to the app-level handler. The blueprint's `before_request` ran only for orders, which is why users reported `area: None`.
- The app-wide hook set `request_id` for the users route, although it was declared on the orders blueprint with `before_app_request`.
- The same service served two API versions with different response shapes, without duplicating the lookup.

{{< part "ops" "Keeping a large app healthy" >}}

- **Structure by domain, not by type.** `orders/{views,services,models}.py` scales better than top-level `views/`, `models/` and `services/` folders, because a change usually touches one domain. Enforce the direction of dependencies (views, then services, then models) with a linter such as `import-linter`.
- **Keep Flask out of services.** A service that takes plain arguments and returns plain objects can be unit tested, reused by CLI commands and background jobs, and moved to another framework if needed.
- **Import blueprints inside `create_app`.** Importing them at module top is fine when they do not import the app, but a function-level import removes the remaining cycles.
- **Version APIs deliberately.** Register versions as separate blueprints with a shared service layer, deprecate with `Sunset` and `Deprecation` headers, and monitor traffic per version before removing one.
- **Name blueprints uniquely** and watch for the error `The name 'x' is already registered`. When registering one blueprint twice, give each registration a distinct `name=`.
- **Use `flask routes` in CI** to snapshot the route table, so a route added or removed without review shows up in the diff. Check that every blueprint with write routes has authentication and CSRF protection applied.
- **Per-blueprint templates and static folders** are looked up after the application's own, so an application template can override a blueprint's. This is useful for theming and a surprise for duplicate names.

| Symptom | Likely cause | First action |
|---|---|---|
| `BuildError: Could not build url for endpoint 'detail'` | Missing blueprint prefix, or `.` used outside a blueprint | Use `orders.detail`, or a leading `.` only inside the blueprint |
| Blueprint 404 handler never runs | The URL matched no route, so no blueprint was involved | Add an app-level 404 handler |
| `ValueError: The name 'api' is already registered` | Two blueprints share a name | Give each a unique name or pass `name=` when registering |
| `ImportError: cannot import name 'app'` | A cycle between views and the app module | Move to a factory, import blueprints inside it |

{{< part "impact" "What you can do now" >}}

- Split an app into blueprints and register them with prefixes and nesting.
- Predict which hooks and error handlers see a request.
- Serve several API versions from a shared service layer.
- Use a package layout that keeps the code testable and free of cycles.

{{< callout type="exercise" title="Exercise: A reusable blueprint" >}}
Write a function `make_health(name, checks)` that returns a blueprint called `name` with a route `/health` that runs each function in the dictionary `checks`, returns `{"status": "ok"}` with `200` when all return truthy, and `{"status": "degraded", "failed": [...names]}` with `503` otherwise. Register it twice in one app, as `public` with prefix `/public` (checks: `db` true) and as `internal` with prefix `/internal` (checks: `db` true and `queue` false). Check the status codes and bodies, and that `url_for("internal.health")` is `/internal/health`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from flask import Blueprint, Flask, url_for

def make_health(name, checks):
    bp = Blueprint(name, __name__)

    @bp.get("/health")
    def health():
        failed = [check for check, fn in checks.items() if not fn()]
        if failed:
            return {"status": "degraded", "failed": failed}, 503
        return {"status": "ok"}

    return bp

app = Flask(__name__)
app.register_blueprint(make_health("public", {"db": lambda: True}), url_prefix="/public")
app.register_blueprint(make_health("internal", {"db": lambda: True, "queue": lambda: False}), url_prefix="/internal")

client = app.test_client()
assert client.get("/public/health").get_json() == {"status": "ok"}
bad = client.get("/internal/health")
assert bad.status_code == 503 and bad.get_json() == {"status": "degraded", "failed": ["queue"]}
with app.test_request_context():
    assert url_for("internal.health") == "/internal/health"
```

</details>

{{< quiz id="fl21a" q="Which decorator runs a function for every request in the application, when declared on a blueprint?" options="before_app_request|before_request|errorhandler" answer="0" explain="before_request on a blueprint only applies to that blueprint's requests. The app_ variants apply to the whole application." >}}

{{< quiz id="fl21b" q="Why can a blueprint 404 handler miss some 404 responses?" options="A URL that matches no route belongs to no blueprint|Blueprints cannot raise 404|Handlers run only in debug mode" answer="0" explain="Unmatched URLs never reach a blueprint, so only an application-level handler can answer them." >}}

**Further reading**

- [Flask documentation: Modular Applications with Blueprints](https://flask.palletsprojects.com/en/stable/blueprints/) and [Large applications as packages](https://flask.palletsprojects.com/en/stable/patterns/packages/)
- [import-linter documentation](https://import-linter.readthedocs.io/)
- Harry Percival and Bob Gregory, *Architecture Patterns with Python* (O'Reilly, 2020), on layering services away from the web framework.
- Robert C. Martin, *Clean Architecture* (Prentice Hall, 2017), on dependency direction.
- Miguel Grinberg, *Flask Web Development*, 2nd edition (O'Reilly, 2018), the chapter on large application structure.
- Eric Evans, *Domain-Driven Design* (Addison-Wesley, 2003), on organizing code around domains.
