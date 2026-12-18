---
title: "Request Validation with Pydantic"
linkTitle: "Validation with Pydantic"
description: "Validate and serialize JSON in Flask with Pydantic v2: input and output models, constraints, cross-field rules, PATCH semantics and JSON Schema."
weight: 1
---

{{< part "concept" "Parse, don't validate by hand" >}}

Flask gives you `request.get_json()`, which returns whatever the client sent: a dictionary, a list, a string, or `None`. Hand-written `if "qty" in body and isinstance(body["qty"], int)` code does not scale, produces inconsistent errors and is easy to forget on one endpoint. The robust approach is to **parse input into typed objects at the edge**, so the rest of the code receives data that is already known to be valid, and to **serialize output through explicit models**, so that internal fields cannot leak.

**Pydantic** (v2) is the usual tool, and it is the same library that powers FastAPI. A model is a class with annotated fields. Calling `Model.model_validate(data)` checks types, applies constraints, converts where it is safe, and raises a `ValidationError` that lists every problem with a **location** (`("items", 0, "qty")`), a message and an error type. Flask has no built-in integration, so a small decorator or helper does the glue, and extensions such as `flask-pydantic` or `spectree` provide ready-made versions.

The design points that matter most:

- **Separate models per purpose.** `OrderCreate` (what a client may send), `OrderUpdate` (everything optional, for PATCH), and `OrderOut` (what you return) differ, and should be different classes. Reusing one model for input, storage and output leads to mass-assignment bugs, where a client sets `is_admin` or `price`.
- **Forbid unknown fields** on write models (`extra="forbid"`), so typos are errors, and so a field that will exist next year cannot be set by a client today.
- **Strict versus lax mode.** By default Pydantic coerces `"5"` to `5`. That is convenient for query strings and form data and wrong for JSON where `"5"` for an integer is a client bug. Use `strict=True` on a field or model where you want exact types.
- **Constraints belong in the type**: `Annotated[int, Field(ge=1, le=100)]`, `constr`-style limits on string length, `EmailStr` (needs `email-validator`), `Decimal` for money (never `float`), and `AwareDatetime` for time stamps.
- **Cross-field rules** use `@model_validator(mode="after")`, and single-field normalization uses `@field_validator`. Keep validators pure and cheap. Anything that needs the database (uniqueness) is checked in the service, and backed by a database constraint.
- **PATCH semantics.** `model.model_dump(exclude_unset=True)` returns only the fields the client sent, so you can tell "not provided" from "set to null".
- **JSON Schema.** `Model.model_json_schema()` produces a schema that doubles as documentation, as input for OpenAPI, and as a basis for contract tests.

```mermaid
flowchart LR
  B["raw JSON body"] --> V["Model.model_validate"]
  V -->|"invalid"| E["422 problem with field locations"]
  V -->|"valid"| T["typed object"]
  T --> S["service logic"]
  S --> O["OutModel.model_dump(mode='json')"]
  O --> R["response"]
```

{{< part "code" "From a raw body to a typed command" >}}

### Input models

`OrderCreate` has nested line items, constraints, a `Decimal` price and a cross-field rule. `extra="forbid"` rejects unknown fields, and a validator normalizes the coupon code.

```python {output=auto}
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

Quantity = Annotated[int, Field(ge=1, le=100, strict=True)]

class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: Annotated[str, Field(pattern=r"^[A-Z]{3}-\d{4}$")]
    qty: Quantity
    unit_price: Annotated[Decimal, Field(gt=0, max_digits=8, decimal_places=2)]

class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    customer_email: Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", max_length=120)]
    items: Annotated[list[Item], Field(min_length=1, max_length=20)]
    coupon: str | None = None
    ship_by: Literal["standard", "express"] = "standard"

    @field_validator("coupon")
    @classmethod
    def normalize_coupon(cls, value):
        return value.upper() if value else None

    @model_validator(mode="after")
    def express_needs_small_orders(self):
        if self.ship_by == "express" and sum(i.qty for i in self.items) > 10:
            raise ValueError("express shipping is limited to 10 units")
        return self

good = OrderCreate.model_validate({"customer_email": " ada@example.com ", "items": [{"sku": "KEY-0001", "qty": 2, "unit_price": "49.90"}], "coupon": "save10"})
print(good.customer_email, good.coupon, good.items[0].unit_price, type(good.items[0].unit_price).__name__)
```

### Every error at once, with locations

A bad payload yields all problems in one response, which is better for clients than one error per round trip. `include_url=False` and `include_input=False` keep the output small and avoid echoing secrets back.

```python {cont=true}
def errors_of(payload):
    try:
        OrderCreate.model_validate(payload)
    except ValidationError as error:
        return [(".".join(str(part) for part in e["loc"]), e["type"], e["msg"]) for e in error.errors(include_url=False, include_input=False)]

for line in errors_of({"customer_email": "nope", "items": [{"sku": "bad", "qty": "5", "unit_price": 0, "extra": 1}], "ship_by": "drone", "admin": True}):
    print(line)
print(errors_of({"customer_email": "a@b.co", "items": [{"sku": "KEY-0001", "qty": 11, "unit_price": "1.00"}], "ship_by": "express"}))
```

### A decorator that turns errors into responses

`validate_body` parses the JSON once, passes the typed model to the view, and maps `ValidationError` to the problem-details format from the error handling lesson. Malformed JSON and the wrong content type are handled by Flask itself. The same step also registers the PATCH route used later, since all routes must exist before the first request.

```python {cont=true}
from functools import wraps
from flask import Flask, jsonify, request

app = Flask(__name__)

def validate_body(model):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            try:
                command = model.model_validate(request.get_json())
            except ValidationError as error:
                problem = jsonify({"type": "https://api.example.com/problems/validation-failed", "title": "Request validation failed", "status": 422,
                                   "errors": [{"field": ".".join(str(p) for p in e["loc"]), "code": e["type"], "message": e["msg"]} for e in error.errors(include_url=False, include_input=False)]})
                problem.status_code = 422
                problem.mimetype = "application/problem+json"
                return problem
            return view(command, *args, **kwargs)
        return wrapper
    return decorator

@app.post("/orders")
@validate_body(OrderCreate)
def create_order(command):
    total = sum(i.qty * i.unit_price for i in command.items)
    return {"total": total, "items": len(command.items), "coupon": command.coupon}, 201

class OrderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    coupon: str | None = None
    ship_by: Literal["standard", "express"] | None = None

ORDER = {"coupon": "OLD", "ship_by": "standard"}

@app.patch("/orders/1")
@validate_body(OrderUpdate)
def patch_order(command):
    changes = command.model_dump(exclude_unset=True)
    ORDER.update(changes)
    return {"applied": changes, "order": ORDER}

c = app.test_client()
print(c.post("/orders", json={"customer_email": "a@b.co", "items": [{"sku": "KEY-0001", "qty": 3, "unit_price": "19.99"}], "coupon": "x"}).get_json())
bad = c.post("/orders", json={"customer_email": "a@b.co", "items": []})
print(bad.status_code, bad.get_json()["errors"])
```

### PATCH with `exclude_unset`

An update model makes every field optional, and it is registered together with the other routes above. `model_dump(exclude_unset=True)` distinguishes "not sent" from "sent as null", so a partial update does not wipe fields.

```python {cont=true}
print(c.patch("/orders/1", json={"ship_by": "express"}).get_json())
print(c.patch("/orders/1", json={"coupon": None}).get_json())
print(c.patch("/orders/1", json={"price": 1}).status_code)
```

### Output models and discriminated unions

An output model decides exactly which fields leave the service. A **discriminated union** parses a payload whose shape depends on a `kind` field with precise errors, instead of a vague "none of the union members matched".

```python {cont=true}
from typing import Union

class OrderRecord:
    def __init__(self):
        self.id, self.customer_email, self.total = 7, "ada@example.com", Decimal("99.80")
        self.internal_cost, self.password_hash = Decimal("40.00"), "scrypt:..."

class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    customer_email: str
    total: Decimal

print(OrderOut.model_validate(OrderRecord()).model_dump(mode="json"))

class Card(BaseModel):
    kind: Literal["card"]
    number: Annotated[str, Field(pattern=r"^\d{16}$")]

class Transfer(BaseModel):
    kind: Literal["transfer"]
    iban: str

class Payment(BaseModel):
    method: Annotated[Union[Card, Transfer], Field(discriminator="kind")]

for payload in ({"method": {"kind": "card", "number": "4111111111111111"}}, {"method": {"kind": "card", "number": "12"}}, {"method": {"kind": "cash"}}):
    try:
        print("ok:", Payment.model_validate(payload).method.kind)
    except ValidationError as error:
        print("error:", [(".".join(str(p) for p in e["loc"]), e["type"]) for e in error.errors()])

schema = OrderCreate.model_json_schema()
print(sorted(schema["properties"]), "| required:", schema["required"], "| additionalProperties:", schema["additionalProperties"])
```

```text {filename="Output"}
ada@example.com SAVE10 49.90 Decimal
('customer_email', 'string_pattern_mismatch', "String should match pattern '^[^@\\s]+@[^@\\s]+\\.[a-z]{2,}$'")
('items.0.sku', 'string_pattern_mismatch', "String should match pattern '^[A-Z]{3}-\\d{4}$'")
('items.0.qty', 'int_type', 'Input should be a valid integer')
('items.0.unit_price', 'greater_than', 'Input should be greater than 0')
('items.0.extra', 'extra_forbidden', 'Extra inputs are not permitted')
('ship_by', 'literal_error', "Input should be 'standard' or 'express'")
('admin', 'extra_forbidden', 'Extra inputs are not permitted')
[('', 'value_error', 'Value error, express shipping is limited to 10 units')]
{'coupon': 'X', 'items': 1, 'total': '59.97'}
422 [{'code': 'too_short', 'field': 'items', 'message': 'List should have at least 1 item after validation, not 0'}]
{'applied': {'ship_by': 'express'}, 'order': {'coupon': 'OLD', 'ship_by': 'express'}}
{'applied': {'coupon': None}, 'order': {'coupon': None, 'ship_by': 'express'}}
422
{'id': 7, 'customer_email': 'ada@example.com', 'total': '99.80'}
ok: card
error: [('method.card.number', 'string_pattern_mismatch')]
error: [('method', 'union_tag_invalid')]
['coupon', 'customer_email', 'items', 'ship_by'] | required: ['customer_email', 'items'] | additionalProperties: False
```

### Read the results

- The valid payload was normalized: surrounding spaces were stripped, the coupon became upper case, and the price is a `Decimal`, not a float, so money arithmetic stays exact.
- The invalid payload produced **all** problems together, with dotted locations such as `items.0.sku`, and for the string `"5"` given as a quantity, strict mode rejected it where lax mode would have coerced it. The unknown `admin` and `extra` fields were rejected, and the cross-field rule rejected express shipping for more than 10 units.
- The decorator returned `422` problem details with a list of field errors, and the view received only a valid `OrderCreate`.
- PATCH applied only the fields the client sent: setting `coupon` to `null` changed it, and omitting it left it alone. An unknown field returned `422`.
- The output model returned only `id`, `customer_email` and `total`, so `internal_cost` and `password_hash` could not leak. The discriminated union pointed at the failing branch (`method.card.number`) and reported an unknown `kind` precisely. The generated JSON Schema lists the fields, the required ones and `additionalProperties: false`.

{{< part "ops" "Validation in production" >}}

- **Validate at every boundary**: HTTP bodies, query strings, headers, queue messages and webhooks. Treat data from your own database or other services as untrusted when its shape can change.
- **Limit sizes.** Set `MAX_CONTENT_LENGTH`, and constrain lists and strings in the models (`max_length`), because Pydantic will happily parse a 100 MB list. Add depth limits for recursive structures.
- **Do not echo input in errors** (`include_input=False`) for fields that may be secrets, and do not return raw exception text.
- **Version your schemas.** Publish the JSON Schema or OpenAPI document, review changes to it like code, and keep old fields working for a deprecation period. Adding an optional field is compatible, removing or tightening is not.
- **Keep validators fast and pure.** A validator that calls the database or the network makes validation slow and flaky, and turns bad input into a denial-of-service vector. Do uniqueness checks in the service and rely on the unique constraint for the final word.
- **Use `Decimal` and aware datetimes** for money and time, and store integers (cents) when you can. Reject naive datetimes at the edge.
- **Test the schema.** Add contract tests with example payloads (valid and invalid), and use property-based tests (Hypothesis, with `hypothesis-jsonschema`) for the edge cases that people do not write by hand.

| Symptom | Likely cause | First action |
|---|---|---|
| Clients can set fields they should not (mass assignment) | One model for input and storage | Use separate create, update and output models, and `extra="forbid"` |
| `"5"` is accepted as an integer | Lax coercion on JSON | Use `strict=True` for those fields |
| PATCH erases values | `model_dump()` includes defaults | Use `exclude_unset=True` |
| Large payloads exhaust memory | No size limits | Set `MAX_CONTENT_LENGTH` and model-level max lengths |
| Errors differ between endpoints | Hand-written checks | Use one decorator and one problem format |

{{< part "impact" "What you can do now" >}}

- Parse requests into typed models with constraints, cross-field rules and strictness where needed.
- Return field-level `422` problems, and keep write, update and output models separate.
- Implement correct PATCH semantics, discriminated unions, and publish JSON Schema.

{{< callout type="exercise" title="Exercise: A signup model" >}}
Write a Pydantic model `Signup` with `username` (3 to 20 characters, letters, digits and underscores, stripped of whitespace), `password` and `password_confirm` (both at least 12 characters), `age` (integer from 13 to 120, strict) and `extra="forbid"`. A model validator must raise an error when the two passwords differ. Check that a valid payload parses, that `age` given as `"30"` is rejected, that mismatching passwords fail with a message mentioning "match", that an unknown field fails, and that a short username is reported with the location `username`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

class Signup(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    username: Annotated[str, Field(min_length=3, max_length=20, pattern=r"^\w+$")]
    password: Annotated[str, Field(min_length=12)]
    password_confirm: Annotated[str, Field(min_length=12)]
    age: Annotated[int, Field(ge=13, le=120, strict=True)]

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.password_confirm:
            raise ValueError("passwords must match")
        return self

base = {"username": " ada_l ", "password": "correct horse battery", "password_confirm": "correct horse battery", "age": 36}
assert Signup.model_validate(base).username == "ada_l"

def failure(**changes):
    try:
        Signup.model_validate({**base, **changes})
    except ValidationError as error:
        return error.errors()
    raise AssertionError("expected a validation error")

assert failure(age="30")[0]["loc"] == ("age",)
assert "match" in failure(password_confirm="another long password")[0]["msg"]
assert failure(admin=True)[0]["type"] == "extra_forbidden"
assert failure(username="ab")[0]["loc"] == ("username",)
```

</details>

{{< quiz id="fl51a" q="Why use separate models for create, update and output?" options="So clients cannot set internal fields, and internal fields cannot leak|Pydantic requires it|It makes validation faster" answer="0" explain="One shared model lets a client write fields such as is_admin or price, and lets an output expose internal data. Separate models make each direction explicit." >}}

{{< quiz id="fl51b" q="What does model_dump(exclude_unset=True) give you in a PATCH handler?" options="Only the fields the client actually sent|All fields including defaults|Only fields with value None" answer="0" explain="It separates not provided from provided as null, so a partial update does not overwrite fields the client never mentioned." >}}

**Further reading**

- [Pydantic documentation: Models](https://docs.pydantic.dev/latest/concepts/models/), [Validators](https://docs.pydantic.dev/latest/concepts/validators/) and [JSON Schema](https://docs.pydantic.dev/latest/concepts/json_schema/)
- [Flask documentation: Handling Request Data](https://flask.palletsprojects.com/en/stable/patterns/)
- [RFC 8259: The JSON Data Interchange Format](https://www.rfc-editor.org/rfc/rfc8259) and [JSON Schema](https://json-schema.org/)
- [OWASP API Security Top 10 (2023): API3 Broken Object Property Level Authorization](https://owasp.org/API-Security/editions/2023/en/0xa3-broken-object-property-level-authorization/)
- Alexis King, "Parse, don't validate" (2019), [lexi-lambda.github.io](https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/).
- Scott Wlaschin, *Domain Modeling Made Functional* (Pragmatic Bookshelf, 2018), on making illegal states unrepresentable.
- Neil Madden, *API Security in Action* (Manning, 2020).
