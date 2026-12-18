---
title: "Pydantic Models and Validation"
linkTitle: "Pydantic Models and Validation"
description: "Model request bodies with Pydantic v2: constraints, custom validators, nested and union types, create, read and update models, and safe partial updates."
weight: 3
---

{{< part "concept" "A model is a contract at the boundary" >}}

Data enters your service as untyped text: JSON, form fields, query strings. A **Pydantic model** turns that text into typed Python objects, or rejects it with a precise error. FastAPI uses a model in three places: to **validate** request bodies, to **filter and serialize** responses, and to **describe** both in the OpenAPI schema.

Good API design uses **several models for one resource**, not one model for everything:

- `ItemCreate`: what a client may send to create an item. No `id`, no server-controlled fields.
- `ItemRead`: what the API returns. Has the `id`, and never contains secrets such as a password hash.
- `ItemUpdate`: what a client may change. Every field optional, so a `PATCH` can send only what changed.

This separation prevents a whole class of bugs, such as **mass assignment**, where a client sets a field (`is_admin`, `owner_id`) that it should never control. Think of the model as an allow-list.

Pydantic v2 validates in **Rust**, which makes it fast, and it distinguishes **lax** mode (accepts `"5"` for an `int`) from **strict** mode (accepts only a real `int`). Know which mode a field is in, because it decides what the API accepts.

```mermaid
flowchart LR
  J["JSON body"] --> V["Parse and validate (Pydantic)"]
  V -- "ok" --> O["Typed model instance"] --> E["Endpoint"]
  V -- "errors" --> X["422 with field errors"]
```

{{< part "code" "From a simple model to safe partial updates" >}}

### A model with constraints

`Field` adds constraints and documentation. The model validates on creation, and a bad value raises `ValidationError`.

```python {output=auto}
from decimal import Decimal
from typing import Annotated
from pydantic import BaseModel, Field, ValidationError

class ItemCreate(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=50)]
    price: Annotated[Decimal, Field(gt=0, max_digits=8, decimal_places=2)]
    tags: list[str] = Field(default_factory=list, max_length=5)

item = ItemCreate(name="pen", price="1.50")
print(item)
print(item.model_dump())

try:
    ItemCreate(name="", price="-1", tags=list("abcdefg"))
except ValidationError as error:
    for problem in error.errors():
        print(problem["loc"], problem["type"])
```

### Custom validators

Use `field_validator` for one field and `model_validator` for rules that span several fields. Raise `ValueError` with a clear message.

```python {cont=true}
from pydantic import field_validator, model_validator

class Booking(BaseModel):
    guest: str
    nights: int = Field(ge=1, le=30)
    check_in: int   # day of year
    check_out: int

    @field_validator("guest")
    @classmethod
    def clean_guest(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("guest must not be blank")
        return value.title()

    @model_validator(mode="after")
    def dates_match_nights(self):
        if self.check_out - self.check_in != self.nights:
            raise ValueError("check_out minus check_in must equal nights")
        return self

print(Booking(guest="  ada lovelace ", nights=2, check_in=10, check_out=12).guest)
try:
    Booking(guest="Ada", nights=3, check_in=10, check_out=12)
except ValidationError as error:
    print(error.errors()[0]["msg"])
```

### Nested models and unions

Models can contain models. A **discriminated union** picks the right model from one field, so the error messages stay short and the match is fast.

```python {cont=true}
from typing import Literal, Union

class Card(BaseModel):
    kind: Literal["card"]
    last4: str = Field(pattern=r"^\d{4}$")

class Transfer(BaseModel):
    kind: Literal["transfer"]
    iban: str

class Payment(BaseModel):
    amount: int = Field(gt=0)
    method: Union[Card, Transfer] = Field(discriminator="kind")

print(Payment(amount=5, method={"kind": "card", "last4": "4242"}).method)
try:
    Payment(amount=5, method={"kind": "cash"})
except ValidationError as error:
    print(error.errors()[0]["type"])
```

### Create, read and update models in an API

Three models describe one resource. The server owns `id`, the update model makes every field optional, and `extra="forbid"` rejects unknown fields.

```python {cont=true}
from pydantic import ConfigDict
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    name: str
    password: str = Field(min_length=8)

class UserRead(BaseModel):
    id: int
    email: str
    name: str

class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str | None = None
    name: str | None = None

DB: dict[int, dict] = {}
app = FastAPI()

@app.post("/users", response_model=UserRead, status_code=201)
def create_user(body: UserCreate):
    user = {"id": len(DB) + 1, "email": body.email, "name": body.name, "password_hash": "x" + body.password[::-1]}
    DB[user["id"]] = user
    return user

client = TestClient(app)
created = client.post("/users", json={"email": "a@x.io", "name": "Ada", "password": "s3cret-pass"})
print(created.status_code, created.json())
print(client.post("/users", json={"email": "b@x.io", "name": "Bo", "password": "s3cret-pass", "is_admin": True}).json()["detail"][0]["type"])
```

### Partial updates with PATCH

`model_dump(exclude_unset=True)` returns only the fields the client actually sent, so omitted fields stay unchanged and an explicit `null` is still honored.

```python {cont=true}
@app.patch("/users/{user_id}", response_model=UserRead)
def update_user(user_id: int, body: UserUpdate):
    user = DB.get(user_id)
    if user is None:
        raise HTTPException(404, "user not found")
    changes = body.model_dump(exclude_unset=True)
    user.update(changes)
    return user

print(client.patch("/users/1", json={"name": "Ada L."}).json())
print(client.patch("/users/1", json={}).json())
print(client.patch("/users/9", json={"name": "x"}).status_code)
```

```text {filename="Output"}
name='pen' price=Decimal('1.50') tags=[]
{'name': 'pen', 'price': Decimal('1.50'), 'tags': []}
('name',) string_too_short
('price',) greater_than
('tags',) too_long
Ada Lovelace
Value error, check_out minus check_in must equal nights
kind='card' last4='4242'
union_tag_invalid
201 {'id': 1, 'email': 'a@x.io', 'name': 'Ada'}
extra_forbidden
{'id': 1, 'email': 'a@x.io', 'name': 'Ada L.'}
{'id': 1, 'email': 'a@x.io', 'name': 'Ada L.'}
404
```

### Read the results

- The first model rejected three problems at once: an empty name, a negative price and too many tags. Clients can fix everything in one round trip.
- `UserRead` never leaked `password_hash`, even though the stored dictionary has it. The response model is a filter.
- The `is_admin` field was rejected by `extra="forbid"`. Without it, Pydantic ignores unknown keys silently. That is safe here because the model would not use the value, but forbidding extras catches client typos early.
- `PATCH` with `{}` changed nothing, and `exclude_unset` kept `email` as it was.

{{< part "ops" "Validation in production" >}}

- **Bound every size.** Put `max_length` on strings and lists, and set a request body limit at the server or proxy. A valid but huge body can still exhaust memory.
- **Use `Decimal` for money.** Floats cannot store `0.10` exactly. Accept strings or `Decimal` for money, and store integers of the smallest unit (cents) when you can.
- **Do not validate in the database alone.** Constraints in the schema are the last line of defense, but the API should reject bad input with a 422 before a query runs.
- **Strict or lax is a decision.** In lax mode `"5"` becomes `5` and `1` becomes `True`. Use `strict=True` on a field, or `ConfigDict(strict=True)`, for APIs that must not accept sloppy types.
- **Keep validators pure.** A validator that calls a database or an HTTP service turns every parse into I/O and makes tests slow. Do that check in the endpoint or in a dependency.
- **Do not reuse the create model for output.** Reusing it risks sending back write-only fields. Keep read models separate, and use `response_model` to enforce them.
- **Schema changes are API changes.** Adding a required field to a request model breaks existing clients. Add optional fields, or version the API.

| Symptom | Likely cause | First action |
|---|---|---|
| A client typo is ignored | Unknown fields are ignored by default | `extra="forbid"` on input models |
| PATCH overwrites fields with `None` | `model_dump()` without `exclude_unset` | Use `exclude_unset=True` |
| Secrets appear in responses | Endpoint returns the stored object without a response model | Set `response_model` to a read model |
| Prices are off by a cent | `float` for money | Use `Decimal` or integer cents |

{{< part "impact" "What you can do now" >}}

- Model request data with constraints, validators, nested models and discriminated unions.
- Separate create, read and update models to prevent mass assignment and leaks.
- Implement a correct `PATCH` that tells "not sent" from "sent as null".
- Choose lax or strict validation on purpose.

{{< callout type="exercise" title="Exercise: A safe task API" >}}
Write models for a `Task`. `TaskCreate` has `title` (1 to 80 characters) and an optional `due_day` (integer from 1 to 366). `TaskRead` adds `id` and `done` (default `False`). `TaskUpdate` has optional `title`, `due_day` and `done`, and forbids extra fields. Write `POST /tasks` returning 201 with `TaskRead`, and `PATCH /tasks/{task_id}` that applies only the sent fields. Check that a client cannot set `id` on create (it is ignored because `TaskCreate` has no such field), that `PATCH` with `{"done": true}` leaves the title alone, and that `{"owner": "x"}` gives a 422.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from typing import Annotated
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field

class TaskCreate(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=80)]
    due_day: Annotated[int | None, Field(ge=1, le=366)] = None

class TaskRead(TaskCreate):
    id: int
    done: bool = False

class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str | None, Field(min_length=1, max_length=80)] = None
    due_day: Annotated[int | None, Field(ge=1, le=366)] = None
    done: bool | None = None

TASKS: dict[int, TaskRead] = {}
app = FastAPI()

@app.post("/tasks", response_model=TaskRead, status_code=201)
def create(body: TaskCreate):
    task = TaskRead(id=len(TASKS) + 1, **body.model_dump())
    TASKS[task.id] = task
    return task

@app.patch("/tasks/{task_id}", response_model=TaskRead)
def update(task_id: int, body: TaskUpdate):
    task = TASKS.get(task_id)
    if task is None:
        raise HTTPException(404, "task not found")
    TASKS[task_id] = task.model_copy(update=body.model_dump(exclude_unset=True))
    return TASKS[task_id]

client = TestClient(app)
made = client.post("/tasks", json={"title": "write", "due_day": 10, "id": 99})
assert made.status_code == 201 and made.json()["id"] == 1 and made.json()["done"] is False
assert client.patch("/tasks/1", json={"done": True}).json() == {"title": "write", "due_day": 10, "id": 1, "done": True}
assert client.patch("/tasks/1", json={"owner": "x"}).status_code == 422
assert client.patch("/tasks/1", json={"due_day": 400}).status_code == 422
assert client.patch("/tasks/5", json={"done": True}).status_code == 404
assert client.post("/tasks", json={"title": ""}).status_code == 422
```

</details>

{{< quiz id="fa3a" q="Why use separate create, read and update models?" options="To stop clients from setting server-controlled fields and to avoid leaking private ones|Because Pydantic allows only one model per route|To make validation slower and safer" answer="0" explain="Separate models act as allow-lists for input and output. They prevent mass assignment and accidental exposure of fields such as password hashes." >}}

{{< quiz id="fa3b" q="What does model_dump(exclude_unset=True) return?" options="Only the fields that were explicitly provided|Only fields whose value is None|All fields with defaults filled in" answer="0" explain="It returns just the fields the client sent. That lets a PATCH tell omitted fields from fields sent as null." >}}

**Further reading**

- [Pydantic: Models](https://docs.pydantic.dev/latest/concepts/models/)
- [Pydantic: Validators](https://docs.pydantic.dev/latest/concepts/validators/)
- [FastAPI: Request body](https://fastapi.tiangolo.com/tutorial/body/) and [Extra models](https://fastapi.tiangolo.com/tutorial/extra-models/)
- [OWASP API Security Top 10: Broken Object Property Level Authorization](https://owasp.org/API-Security/editions/2023/en/0xa3-broken-object-property-level-authorization/)
- José Haro Peralta, *Microservice APIs* (Manning, 2023).
- François Voron, *Building Data Science Applications with FastAPI*, 2nd edition (Packt, 2023).
