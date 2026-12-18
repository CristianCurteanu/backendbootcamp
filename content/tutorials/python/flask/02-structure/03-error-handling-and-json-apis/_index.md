---
title: "Error Handling and JSON APIs"
linkTitle: "Error Handling and JSON APIs"
description: "Return one error format with RFC 9457 problem details, map domain exceptions to status codes, hide internals, and serialize custom types to JSON."
weight: 3
---

{{< part "concept" "Errors are part of your API" >}}

Clients spend as much code on your errors as on your successes. A service that answers `404` with an HTML page, `400` with a plain string and `500` with a stack trace forces every client to guess. A good API has **one error shape**, uses status codes consistently, and never leaks internals.

Flask's error machinery has three layers that you should keep distinct:

1. **HTTP exceptions.** `abort(404)` raises a Werkzeug `HTTPException` (`NotFound`, `BadRequest`, `MethodNotAllowed`). Flask also raises them itself for unmatched URLs, wrong methods and invalid JSON bodies. By default each renders as an HTML page.
2. **Error handlers.** `@app.errorhandler(HTTPException)` receives every HTTP exception, `@app.errorhandler(404)` one code, and `@app.errorhandler(MyDomainError)` your own exception class. Handlers are chosen by the most specific exception class in the **MRO**, and a blueprint handler wins over an application handler for the same class.
3. **The last resort.** An exception that nothing handles becomes a `500`. In production Flask returns a generic page and logs the traceback. With `DEBUG` or `PROPAGATE_EXCEPTIONS` on, the exception propagates instead.

For the body of an error, the standard is **RFC 9457, Problem Details for HTTP APIs** (it replaces RFC 7807), with media type `application/problem+json` and these members: `type` (a URI naming the problem), `title`, `status`, `detail`, and `instance`, plus any extension members you need, such as a list of field errors. Using a standard shape lets generic clients, gateways and documentation tools understand your errors.

Domain exceptions keep views clean. Instead of building error responses by hand in twenty views, services raise `OutOfStock` or `PermissionDenied`, and **one** handler maps each to a status code and a problem body. The mapping is a design decision that you can test in one place.

Two safety rules apply. **Do not leak:** the body of a `500` must contain a generic message and an **error id** that is also written to the log with the traceback, so support can find the cause without the client seeing it. **Do not swallow:** a broad `except Exception` that returns `200` hides bugs from monitoring.

```mermaid
flowchart TD
  V["view / service raises"] --> Q{"which exception?"}
  Q -->|"HTTPException (abort, 404, 405, 400)"| H["errorhandler(HTTPException)"]
  Q -->|"DomainError subclass"| D["errorhandler(DomainError)"]
  Q -->|"anything else"| U["errorhandler(Exception): log + error id + generic 500"]
  H --> P["application/problem+json"]
  D --> P
  U --> P
```

{{< part "code" "One handler layer for the whole API" >}}

### Domain exceptions and a problem builder

Each domain exception carries a status, a stable `type` slug and a title. A helper builds the problem document and the response, with the correct media type.

```python {output=auto}
import logging
import uuid

from flask import Flask, abort, jsonify, request
from werkzeug.exceptions import HTTPException

class ApiError(Exception):
    status = 400
    slug = "bad-request"
    title = "Bad request"

    def __init__(self, detail=None, **extra):
        super().__init__(detail or self.title)
        self.detail, self.extra = detail, extra

class OutOfStock(ApiError):
    status, slug, title = 409, "out-of-stock", "Item is out of stock"

class ValidationFailed(ApiError):
    status, slug, title = 422, "validation-failed", "Request validation failed"

def problem(status, slug, title, detail=None, **extra):
    body = {"type": f"https://api.example.com/problems/{slug}", "title": title, "status": status, "instance": request.path}
    if detail:
        body["detail"] = detail
    body.update(extra)
    response = jsonify(body)
    response.status_code = status
    response.mimetype = "application/problem+json"
    return response
```

### Register handlers from specific to general

The domain handler, the HTTP handler and the catch-all each produce a problem document. The catch-all logs the traceback with an **error id** and returns only the id.

```python {cont=true}
app = Flask(__name__)
log = logging.getLogger("app.errors")

@app.errorhandler(ApiError)
def handle_api_error(error):
    return problem(error.status, error.slug, error.title, error.detail, **error.extra)

@app.errorhandler(HTTPException)
def handle_http_error(error):
    return problem(error.code, error.name.lower().replace(" ", "-"), error.name, error.description)

@app.errorhandler(Exception)
def handle_unexpected(error):
    error_id = uuid.uuid4().hex[:8]
    log.error("unhandled error %s", error_id, exc_info=error)
    return problem(500, "internal-error", "Internal server error", "An unexpected error occurred.", error_id=error_id)
```

### Views raise, handlers translate

The views contain no error-response code. Services raise domain errors, Flask raises HTTP errors, and a genuine bug (`ZeroDivisionError`) reaches the catch-all.

```python {cont=true}
STOCK = {"keyboard": 2}

@app.post("/orders")
def create_order():
    body = request.get_json()
    errors = {}
    if body.get("item") not in STOCK:
        errors["item"] = "unknown item"
    if not isinstance(body.get("qty"), int) or body["qty"] < 1:
        errors["qty"] = "must be an integer >= 1"
    if errors:
        raise ValidationFailed("One or more fields are invalid.", errors=errors)
    if STOCK[body["item"]] < body["qty"]:
        raise OutOfStock(f"Only {STOCK[body['item']]} left.", available=STOCK[body["item"]])
    STOCK[body["item"]] -= body["qty"]
    return {"item": body["item"], "qty": body["qty"]}, 201

@app.get("/items/<int:item_id>")
def item(item_id):
    abort(404, description=f"Item {item_id} was not found.")

@app.get("/bug")
def bug():
    return {"ratio": 1 / 0}
```

### Serialize custom types

`Decimal`, `datetime` and dataclasses are not JSON types. Flask lets you replace its JSON provider, so every `jsonify` and every returned `dict` uses the same rules. Like routes, this is set up before the first request.

```python {cont=true}
import datetime as dt
import decimal
import dataclasses
from flask.json.provider import DefaultJSONProvider

class Provider(DefaultJSONProvider):
    @staticmethod
    def default(value):
        if isinstance(value, decimal.Decimal):
            return str(value)                                  # exact, no float rounding
        if isinstance(value, dt.datetime):
            return value.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
        if dataclasses.is_dataclass(value):
            return dataclasses.asdict(value)
        return DefaultJSONProvider.default(value)

@dataclasses.dataclass
class Price:
    amount: decimal.Decimal
    currency: str

app.json = Provider(app)

@app.get("/price")
def price():
    return {"price": Price(decimal.Decimal("19.90"), "USD"), "at": dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)}

```

### Call it and compare the answers

Every error, whether it came from our code, from Flask's router or from a bug, has the same shape and the same media type. The log captured the traceback only for the bug.

```python {cont=true}
logging.disable(logging.NOTSET)
records = []
handler = logging.Handler()
handler.emit = records.append
log.addHandler(handler)

c = app.test_client()
for label, response in [
    ("valid", c.post("/orders", json={"item": "keyboard", "qty": 1})),
    ("invalid", c.post("/orders", json={"item": "pen", "qty": 0})),
    ("out of stock", c.post("/orders", json={"item": "keyboard", "qty": 5})),
    ("not found", c.get("/items/7")),
    ("no route", c.get("/nowhere")),
    ("wrong method", c.put("/orders")),
    ("bad json", c.post("/orders", data="{", content_type="application/json")),
    ("bug", c.get("/bug")),
]:
    body = response.get_json()
    print(f"{label:13}", response.status_code, response.mimetype, {k: ("<id>" if k == "error_id" else v) for k, v in body.items() if k in ("title", "detail", "errors", "available", "error_id")})
print(c.get("/price").get_json())
print("logged:", len(records), "record(s); id matches response:", records[0].args[0] == body["error_id"])
```

```text {filename="Output"}
valid         201 application/json {}
invalid       422 application/problem+json {'detail': 'One or more fields are invalid.', 'errors': {'item': 'unknown item', 'qty': 'must be an integer >= 1'}, 'title': 'Request validation failed'}
out of stock  409 application/problem+json {'available': 1, 'detail': 'Only 1 left.', 'title': 'Item is out of stock'}
not found     404 application/problem+json {'detail': 'Item 7 was not found.', 'title': 'Not Found'}
no route      404 application/problem+json {'detail': 'The requested URL was not found on the server. If you entered the URL manually please check your spelling and try again.', 'title': 'Not Found'}
wrong method  405 application/problem+json {'detail': 'The method is not allowed for the requested URL.', 'title': 'Method Not Allowed'}
bad json      400 application/problem+json {'detail': 'The browser (or proxy) sent a request that this server could not understand.', 'title': 'Bad Request'}
bug           500 application/problem+json {'detail': 'An unexpected error occurred.', 'error_id': '<id>', 'title': 'Internal server error'}
{'at': '2026-03-01T12:00:00Z', 'price': {'amount': '19.90', 'currency': 'USD'}}
logged: 1 record(s); id matches response: True
```

### Read the results

- The valid order returned `201`. The invalid one gave `422` with a field-level `errors` member, and the out-of-stock order gave `409` with the available count as an extension member.
- A missing resource, an unmatched URL, a wrong method and malformed JSON, which Flask itself raised, all came out in the same `application/problem+json` shape with the right status.
- The bug (`1 / 0`) returned a generic `500` with an `error_id`. The traceback was **logged once**, and the same id appears in the log record, so support can connect the two without exposing details.
- The custom JSON provider wrote the `Decimal` as an exact string and the aware `datetime` as UTC with a `Z` suffix, with a dataclass nested inside.

{{< part "ops" "Operating an API's error behavior" >}}

- **Log with context.** Include the error id, route, method, user id and request id in the log line, and send exceptions to a tracker such as Sentry. Alert on the rate of `5xx`, not on single errors.
- **Never return stack traces, SQL or file paths** to clients. Return an id. In production, make sure the debugger is off, and set `PROPAGATE_EXCEPTIONS` only in tests.
- **Use stable `type` URIs.** Clients branch on them, and changing them is a breaking change. Document each problem type. Keep `detail` human-readable and free of values that attackers can use, such as whether a username exists.
- **Choose status codes with care.** `400` for malformed requests, `401` for missing or invalid credentials, `403` for authenticated but not allowed, `404` for missing, `409` for conflicts with current state, `422` for semantically invalid input, `429` for rate limits (with `Retry-After`), `503` for temporary unavailability.
- **Make retries safe.** For `5xx` and timeouts, clients retry. Support an `Idempotency-Key` header for creation endpoints, so a retried payment does not run twice.
- **Handle errors in blueprints consistently.** Register the handlers on the application (`register_error_handler`) so that every blueprint gets them, and avoid duplicates that disagree.
- **Test the error paths.** For each handler, write a test that checks status, media type and body, and one test that an unexpected exception does not leak its message.

| Symptom | Likely cause | First action |
|---|---|---|
| Clients get HTML on API errors | Only some codes have handlers, so others use Flask's HTML | Register one handler for `HTTPException` |
| Handler for `500` never runs | The exception propagated because of debug or testing mode | Check `PROPAGATE_EXCEPTIONS`, and test with it off |
| Stack trace visible to users | Debug mode on, or the handler prints `str(error)` | Turn debug off, return only an error id |
| Different services return different error shapes | No shared contract | Adopt RFC 9457 and share the helper |

{{< part "impact" "What you can do now" >}}

- Produce one error contract with RFC 9457 problem details across the whole API.
- Translate domain exceptions to status codes in one place, and keep views short.
- Log unexpected errors with an id and return only the id to clients.
- Serialize `Decimal`, `datetime` and dataclasses predictably.

{{< callout type="exercise" title="Exercise: A rate-limit error" >}}
Add a domain exception `RateLimited(ApiError)` with status `429`, slug `rate-limited` and a `retry_after` value in seconds. Write a handler for it that returns a problem document and also sets the `Retry-After` header. Add a route `/limited` that always raises it with `retry_after=30`. Check the status, the media type `application/problem+json`, the header `Retry-After: 30`, and that the body type ends with `/rate-limited`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from flask import Flask, jsonify, request

class ApiError(Exception):
    status, slug, title = 400, "bad-request", "Bad request"

class RateLimited(ApiError):
    status, slug, title = 429, "rate-limited", "Too many requests"

    def __init__(self, retry_after):
        super().__init__(self.title)
        self.retry_after = retry_after

app = Flask(__name__)

@app.errorhandler(RateLimited)
def handle_rate_limited(error):
    body = {"type": f"https://api.example.com/problems/{error.slug}", "title": error.title, "status": error.status, "instance": request.path}
    response = jsonify(body)
    response.status_code = error.status
    response.mimetype = "application/problem+json"
    response.headers["Retry-After"] = str(error.retry_after)
    return response

@app.get("/limited")
def limited():
    raise RateLimited(retry_after=30)

response = app.test_client().get("/limited")
assert response.status_code == 429
assert response.mimetype == "application/problem+json"
assert response.headers["Retry-After"] == "30"
assert response.get_json()["type"].endswith("/rate-limited")
```

</details>

{{< quiz id="fl23a" q="A blueprint and the application both register a handler for 404. Which one handles a 404 raised inside that blueprint's view?" options="The blueprint's handler|The application's handler|Neither, Flask picks randomly" answer="0" explain="Blueprint handlers take precedence for requests handled by that blueprint. Application handlers cover the rest." >}}

{{< quiz id="fl23b" q="What should a 500 response body contain?" options="A generic message and an error id that is also in the log|The exception message and stack trace|The SQL that failed" answer="0" explain="Internal details help attackers. An id lets support find the full traceback in the logs." >}}

**Further reading**

- [RFC 9457: Problem Details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457.html)
- [Flask documentation: Handling Application Errors](https://flask.palletsprojects.com/en/stable/errorhandling/) and [JSON provider](https://flask.palletsprojects.com/en/stable/api/#flask.json.provider.JSONProvider)
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html), the status code definitions
- Arnaud Lauret, *The Design of Web APIs*, 2nd edition (Manning, 2024).
- Michael T. Nygard, *Release It!*, 2nd edition (Pragmatic Bookshelf, 2018), on stability patterns and failure.
- Sam Newman, *Building Microservices*, 2nd edition (O'Reilly, 2021), the chapter on resiliency.
