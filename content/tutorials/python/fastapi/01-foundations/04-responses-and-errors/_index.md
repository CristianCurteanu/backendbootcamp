---
title: "Responses and Errors"
linkTitle: "Responses and Errors"
description: "Shape responses with response models, status codes and headers, and return consistent errors with exception handlers and RFC 9457 problem details."
weight: 4
---

{{< part "concept" "Responses are part of the contract" >}}

A client of your API depends on three things in every answer: the **status code**, the **headers** and the **body shape**. Changing any of them can break a client, so treat them as part of the contract, not as accidents of the code.

FastAPI helps in four ways:

- **`response_model`** filters and validates what you return. Extra fields, such as a password hash, are removed, and wrong types are caught before they leave the server.
- **Status codes** are set on the decorator and follow HTTP semantics: `201 Created` for a new resource, `204 No Content` for a delete, `404` for a missing resource.
- **Response classes** (`JSONResponse`, `PlainTextResponse`, `RedirectResponse`, `StreamingResponse`) give you full control when the default JSON is not right.
- **Exception handlers** turn Python exceptions into HTTP responses in one place.

Errors deserve a **single, predictable format**. Clients should not parse a different shape for each failure. The standard for this is **RFC 9457 "Problem Details for HTTP APIs"**, which defines a JSON object with `type`, `title`, `status`, `detail` and `instance`, served as `application/problem+json`. Use it for validation errors, business errors and unexpected failures alike.

```mermaid
flowchart LR
  E["Endpoint raises"] --> H{"Exception handler?"}
  H -- "HTTPException" --> P["Problem JSON, status from exception"]
  H -- "RequestValidationError" --> V["Problem JSON, 422 with errors"]
  H -- "any other exception" --> I["Problem JSON, 500, no internals"]
```

{{< part "code" "Shaping responses and errors" >}}

### Response model, status code and headers

`response_model` filters the output. The `Response` parameter lets you add headers and cookies without building a response by hand.

```python {output=auto}
from fastapi import FastAPI, HTTPException, Response, status
from fastapi.testclient import TestClient
from pydantic import BaseModel

class ProductRead(BaseModel):
    id: int
    name: str

STORE = {1: {"id": 1, "name": "pen", "cost_price": 0.4}}
app = FastAPI()

@app.get("/products/{product_id}", response_model=ProductRead)
def get_product(product_id: int, response: Response):
    product = STORE.get(product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="product not found")
    response.headers["Cache-Control"] = "max-age=60"
    return product

client = TestClient(app)
ok = client.get("/products/1")
print(ok.status_code, ok.json(), ok.headers["cache-control"])
print(client.get("/products/2").status_code, client.get("/products/2").json())
```

### Create, delete and redirect

Return `201` with a `Location` header for a new resource, `204` with no body for a delete, and a redirect for a moved resource.

```python {cont=true}
from fastapi.responses import RedirectResponse

@app.post("/products", status_code=status.HTTP_201_CREATED, response_model=ProductRead)
def create_product(response: Response):
    new_id = max(STORE) + 1
    STORE[new_id] = {"id": new_id, "name": "new", "cost_price": 1.0}
    response.headers["Location"] = f"/products/{new_id}"
    return STORE[new_id]

@app.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int):
    STORE.pop(product_id, None)

@app.get("/old-products/{product_id}")
def moved(product_id: int):
    return RedirectResponse(f"/products/{product_id}", status_code=status.HTTP_308_PERMANENT_REDIRECT)

created = client.post("/products")
print(created.status_code, created.headers["location"])
deleted = client.delete("/products/2")
print(deleted.status_code, repr(deleted.content))
print(client.get("/old-products/1", follow_redirects=False).status_code)
```

### A business exception and one handler

Define your own exception for a domain rule, and register one handler that maps it to a problem response. The endpoint stays free of HTTP details. This step uses a new app, because handlers must be registered before the first request is served.

```python {cont=true}
from fastapi import Request
from fastapi.responses import JSONResponse

PROBLEM = "application/problem+json"

class OutOfStock(Exception):
    def __init__(self, sku: str):
        self.sku = sku

orders_app = FastAPI()

@orders_app.exception_handler(OutOfStock)
async def out_of_stock_handler(request: Request, exc: OutOfStock):
    return JSONResponse(
        status_code=409,
        media_type=PROBLEM,
        content={"type": "https://example.com/problems/out-of-stock", "title": "Out of stock",
                 "status": 409, "detail": f"{exc.sku} is out of stock", "instance": request.url.path},
    )

@orders_app.post("/orders/{sku}")
def order(sku: str):
    raise OutOfStock(sku)

response = TestClient(orders_app).post("/orders/PEN-1")
print(response.status_code, response.headers["content-type"], response.json()["detail"])
```

### One format for validation errors

Replace the default 422 body with the same problem format, and keep the field details in an `errors` list.

```python {cont=true}
from fastapi.exceptions import RequestValidationError

validation_app = FastAPI()

@validation_app.get("/products/{product_id}")
def read(product_id: int):
    return {"id": product_id}

@validation_app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    errors = [{"field": ".".join(str(part) for part in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
    return JSONResponse(
        status_code=422,
        media_type=PROBLEM,
        content={"type": "https://example.com/problems/validation", "title": "Invalid request",
                 "status": 422, "detail": "One or more fields are invalid", "errors": errors},
    )

print(TestClient(validation_app).get("/products/abc").json())
```

### A safe handler for unexpected errors

Unexpected exceptions must return 500 without internals. The test client re-raises server errors by default, so turn that off to see the real response.

```python {cont=true}
crash_app = FastAPI()

@crash_app.get("/boom")
def boom():
    raise RuntimeError("secret database password is hunter2")

@crash_app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    return JSONResponse(status_code=500, media_type=PROBLEM,
                        content={"type": "about:blank", "title": "Internal Server Error", "status": 500})

safe_client = TestClient(crash_app, raise_server_exceptions=False)
failed = safe_client.get("/boom")
print(failed.status_code, failed.json(), "hunter2" in failed.text)
```

```text {filename="Output"}
200 {'id': 1, 'name': 'pen'} max-age=60
404 {'detail': 'product not found'}
201 /products/2
204 b''
308
409 application/problem+json PEN-1 is out of stock
{'type': 'https://example.com/problems/validation', 'title': 'Invalid request', 'status': 422, 'detail': 'One or more fields are invalid', 'errors': [{'field': 'product_id', 'message': 'Input should be a valid integer, unable to parse string as an integer'}]}
500 {'type': 'about:blank', 'title': 'Internal Server Error', 'status': 500} False
```

### Read the results

- The response model removed `cost_price`, and the endpoint set `Cache-Control` through the `Response` parameter.
- `204` returned an empty body, and `201` carried a `Location` header that tells the client where the new resource lives.
- Three different failures - a domain error, a validation error and a crash - all use the same fields, `type`, `title` and `status`, so a client writes one error parser.
- The crash response did not contain the secret in the exception message. The details belong in your logs, not in the response.

{{< part "ops" "Errors you can operate" >}}

- **Never leak internals.** A stack trace or an exception message in a 500 response can expose paths, SQL and secrets. Return a generic problem, and log the full exception with a request id so you can find it.
- **Pick the right status.** Use 400 for malformed requests, 401 for missing or invalid credentials, 403 for authenticated but not allowed, 404 for missing, 409 for state conflicts, 422 for failed validation, 429 for rate limiting, and 5xx only for your own faults. Monitors that alert on 5xx rates rely on this.
- **Register handlers before serving.** Starlette builds the middleware and handler stack on the first request. A handler added after that is ignored, which is why each step above uses its own app. Register handlers where the app is created.
- **Handlers are matched by class.** A handler for `Exception` catches everything not handled elsewhere, but it does not run for errors raised in middleware that wraps it. See the middleware lesson for a full error boundary.
- **Keep error types stable.** The `type` URI in a problem is an identifier clients can switch on. Do not change the text in `detail` and expect clients to keep working, but do keep `type` stable.
- **Declare errors in the docs.** `@app.get(..., responses={404: {"model": Problem}})` adds error shapes to OpenAPI, so generated clients have error types.
- **Avoid big error bodies.** Limit the number of validation errors you echo back. A client that sends 10,000 bad fields should not get a 10,000-entry response.

| Symptom | Likely cause | First action |
|---|---|---|
| A 500 shows a stack trace | Debug mode or no catch-all handler | Add a generic handler, disable debug |
| Tests see an exception, not a 500 | `TestClient` re-raises by default | `raise_server_exceptions=False` |
| Client breaks after an error change | Changed `type` or removed a field | Keep problem fields stable |
| A password is in the logs of a 422 | Echoing the request body in errors | Log field names, never values |

{{< part "impact" "What you can do now" >}}

- Return the right status code, headers and body for create, read, delete and redirect.
- Filter output with response models so private fields never leave the server.
- Return all errors, from validation to crashes, in one problem format.
- Keep internals in the logs and out of the response.

{{< callout type="exercise" title="Exercise: A uniform error format" >}}
Build an app with `GET /accounts/{account_id}` (integer path parameter) that raises `HTTPException(404)` for ids other than 1, and `POST /accounts/{account_id}/withdraw` with a JSON body `{"amount": int > 0}` that raises your own `InsufficientFunds` exception (status 409) when `amount > 100`. Add handlers so that **all** of these responses - 404, 409 and 422 - have the media type `application/problem+json` and contain `type`, `title` and `status`. Register a handler for `StarletteHTTPException` (from `starlette.exceptions`) so the framework's own 404 for unknown paths also uses the format.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

class InsufficientFunds(Exception):
    pass

class Withdrawal(BaseModel):
    amount: int = Field(gt=0)

def problem(status: int, title: str, **extra):
    return JSONResponse(status_code=status, media_type="application/problem+json",
                        content={"type": "about:blank", "title": title, "status": status, **extra})

app = FastAPI()

@app.exception_handler(StarletteHTTPException)
async def http_handler(request: Request, exc: StarletteHTTPException):
    return problem(exc.status_code, str(exc.detail))

@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    return problem(422, "Invalid request", errors=[e["loc"] for e in exc.errors()])

@app.exception_handler(InsufficientFunds)
async def funds_handler(request: Request, exc: InsufficientFunds):
    return problem(409, "Insufficient funds")

@app.get("/accounts/{account_id}")
def get_account(account_id: int):
    if account_id != 1:
        raise HTTPException(404, "Account not found")
    return {"id": 1, "balance": 100}

@app.post("/accounts/{account_id}/withdraw")
def withdraw(account_id: int, body: Withdrawal):
    if body.amount > 100:
        raise InsufficientFunds()
    return {"id": account_id, "withdrawn": body.amount}

client = TestClient(app)
for response, status in [
    (client.get("/accounts/2"), 404),
    (client.get("/missing"), 404),
    (client.post("/accounts/1/withdraw", json={"amount": 500}), 409),
    (client.post("/accounts/1/withdraw", json={"amount": 0}), 422),
    (client.get("/accounts/x"), 422),
]:
    assert response.status_code == status, (response.status_code, status)
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert {"type", "title", "status"} <= body.keys() and body["status"] == status
assert client.post("/accounts/1/withdraw", json={"amount": 5}).json() == {"id": 1, "withdrawn": 5}
```

</details>

{{< quiz id="fa4a" q="Which status code should a successful DELETE that returns no body use?" options="204 No Content|200 with an empty list|201 Created" answer="0" explain="204 means the request succeeded and there is no body. It is the usual answer for a delete." >}}

{{< quiz id="fa4b" q="Why return the same problem format for every error?" options="Clients can write one error parser and monitors can group failures|It makes responses smaller|FastAPI requires it" answer="0" explain="A single, stable error shape keeps clients simple. RFC 9457 defines such a shape and its media type." >}}

**Further reading**

- [RFC 9457: Problem Details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457.html)
- [FastAPI: Handling errors](https://fastapi.tiangolo.com/tutorial/handling-errors/)
- [FastAPI: Response model](https://fastapi.tiangolo.com/tutorial/response-model/)
- [RFC 9110, section 15: Status codes](https://www.rfc-editor.org/rfc/rfc9110.html#name-status-codes)
- Michael T. Nygard, *Release It!*, 2nd edition (Pragmatic Bookshelf, 2018), on failure modes and stability patterns.
