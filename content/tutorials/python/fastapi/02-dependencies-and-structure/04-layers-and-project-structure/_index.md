---
title: "Layers and Project Structure"
linkTitle: "Layers and Project Structure"
description: "Split an API into routers, services and repositories with a clear dependency direction, so business rules stay testable without HTTP or a database."
weight: 4
---

{{< part "concept" "Keep HTTP at the edge" >}}

A tutorial app puts everything in the endpoint: parse the request, query the database, apply the rules, build the response. That works for ten routes. At a hundred routes it hurts: rules are copied between endpoints, tests need a database and an HTTP client, and a change to storage touches every route.

The remedy is **layers** with a single rule: **dependencies point inward**.

- **Router (the HTTP layer).** Parses the request, calls a service, maps the result and domain errors to HTTP. Contains no business rules.
- **Service (the business layer).** Holds the rules: "an order needs stock", "a user's email is unique". Knows nothing about HTTP, status codes or JSON. It raises **domain errors**.
- **Repository (the persistence layer).** Reads and writes data behind an interface such as `get`, `add`, `list`. Knows SQL; the service does not.

The service depends on a **repository interface** (a `Protocol`), not on a database. In production, a SQL repository is injected. In tests, an in-memory one. This is the **Repository pattern** and the **service layer** from *Architecture Patterns with Python*. FastAPI's dependency injection is the wiring.

Do not over-build. A small CRUD API can stay in routers and a single module. Add layers when rules appear, when more than one entry point uses them (HTTP, a worker, a CLI), or when tests become slow.

```mermaid
flowchart LR
  R["Router (HTTP)"] --> S["Service (rules)"] --> P["Repository interface"]
  P --> SQL["SQL repository"]
  P --> MEM["In-memory repository (tests)"]
```

{{< part "code" "Building the layers" >}}

### Domain model and errors

The domain has plain classes and errors. There is no FastAPI import here, so this code can be reused in a worker or a script.

```python {output=auto}
from dataclasses import dataclass, field
from typing import Protocol

@dataclass
class Account:
    id: int
    owner: str
    balance: int = 0
    history: list[str] = field(default_factory=list)

class DomainError(Exception):
    """Base class for rule violations."""

class AccountNotFound(DomainError):
    pass

class InsufficientFunds(DomainError):
    pass

class AccountRepository(Protocol):
    def get(self, account_id: int) -> Account | None: ...
    def add(self, owner: str) -> Account: ...
    def save(self, account: Account) -> None: ...
```

### An in-memory repository and a service

The repository stores accounts. The service holds the rules and depends only on the interface above.

```python {cont=true}
class InMemoryAccounts:
    def __init__(self):
        self._items: dict[int, Account] = {}

    def get(self, account_id: int) -> Account | None:
        return self._items.get(account_id)

    def add(self, owner: str) -> Account:
        account = Account(id=len(self._items) + 1, owner=owner)
        self._items[account.id] = account
        return account

    def save(self, account: Account) -> None:
        self._items[account.id] = account

class AccountService:
    def __init__(self, accounts: AccountRepository):
        self.accounts = accounts

    def open(self, owner: str) -> Account:
        return self.accounts.add(owner)

    def deposit(self, account_id: int, amount: int) -> Account:
        account = self._get(account_id)
        account.balance += amount
        account.history.append(f"deposit {amount}")
        self.accounts.save(account)
        return account

    def withdraw(self, account_id: int, amount: int) -> Account:
        account = self._get(account_id)
        if amount > account.balance:
            raise InsufficientFunds(f"balance {account.balance} is lower than {amount}")
        account.balance -= amount
        account.history.append(f"withdraw {amount}")
        self.accounts.save(account)
        return account

    def _get(self, account_id: int) -> Account:
        account = self.accounts.get(account_id)
        if account is None:
            raise AccountNotFound(str(account_id))
        return account

service = AccountService(InMemoryAccounts())
account = service.open("Ada")
service.deposit(account.id, 100)
print(service.withdraw(account.id, 30))
try:
    service.withdraw(account.id, 500)
except InsufficientFunds as error:
    print("rule:", error)
```

### The HTTP layer maps errors once

The router calls the service. One handler per error type turns domain errors into HTTP status codes, so endpoints stay short.

```python {cont=true}
from typing import Annotated
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

repository = InMemoryAccounts()   # created once for the app

def get_service() -> AccountService:
    return AccountService(repository)

Service = Annotated[AccountService, Depends(get_service)]

class AccountRead(BaseModel):
    id: int
    owner: str
    balance: int

class OpenAccount(BaseModel):
    owner: str = Field(min_length=1)

class Amount(BaseModel):
    amount: int = Field(gt=0)

router = APIRouter(prefix="/accounts", tags=["accounts"])

@router.post("", response_model=AccountRead, status_code=201)
def open_account(body: OpenAccount, service: Service):
    return service.open(body.owner)

@router.post("/{account_id}/withdraw", response_model=AccountRead)
def withdraw(account_id: int, body: Amount, service: Service):
    return service.withdraw(account_id, body.amount)

app = FastAPI()
app.include_router(router)

@app.exception_handler(AccountNotFound)
async def not_found(request: Request, exc: AccountNotFound):
    return JSONResponse(status_code=404, content={"detail": f"account {exc} not found"})

@app.exception_handler(InsufficientFunds)
async def no_funds(request: Request, exc: InsufficientFunds):
    return JSONResponse(status_code=409, content={"detail": str(exc)})

client = TestClient(app)
opened = client.post("/accounts", json={"owner": "Bo"}).json()
print(opened)
print(client.post(f"/accounts/{opened['id']}/withdraw", json={"amount": 5}).json())
print(client.post("/accounts/99/withdraw", json={"amount": 5}).status_code)
```

### Test the rules without HTTP

Because the service needs only a repository, a test needs neither a client nor a database. A fake that counts saves is enough.

```python {cont=true}
class CountingRepo(InMemoryAccounts):
    saves = 0
    def save(self, account: Account) -> None:
        type(self).saves += 1
        super().save(account)

repo = CountingRepo()
tested = AccountService(repo)
a = tested.open("Cy")
tested.deposit(a.id, 50)
try:
    tested.withdraw(a.id, 60)
except InsufficientFunds:
    pass
print(repo.get(a.id).balance, CountingRepo.saves)
```

```text {filename="Output"}
Account(id=1, owner='Ada', balance=70, history=['deposit 100', 'withdraw 30'])
rule: balance 70 is lower than 500
{'id': 1, 'owner': 'Bo', 'balance': 0}
{'detail': 'balance 0 is lower than 5'}
404
50 1
```

### A project layout that matches the layers

Files follow the layers, so a reader knows where to look. This is a layout, not code to run.

```text
app/
  main.py            # create_app(), include routers, exception handlers
  settings.py        # Settings and get_settings
  api/
    deps.py          # get_service, get_current_user, Annotated aliases
    routers/
      accounts.py    # router: HTTP only
  domain/
    models.py        # dataclasses and errors, no framework imports
    services.py      # business rules
  infra/
    repositories.py  # SQL repositories (implement the Protocols)
    db.py            # engine, session factory
tests/
  test_services.py   # rules with in-memory repositories
  test_api.py        # routes with dependency overrides
```

### Read the results

- The rule "cannot withdraw more than the balance" lives in one method and is tested without HTTP. The test shows that a failed withdrawal did not call `save`.
- The router has no `if` about money. It declares the shape of the request and response and lets the service decide.
- Two domain errors became 404 and 409 in two handlers, and every endpoint gets the mapping for free.

{{< part "ops" "Structure that survives growth" >}}

- **Enforce the direction.** `domain` must not import `fastapi` or `sqlalchemy`. A simple check in CI (`grep` in a test, or an import linter) keeps layers honest.
- **One transaction per use case.** A service method is the natural place for a transaction boundary (see the data module). Do not let routers open transactions.
- **Do not leak ORM objects into responses.** Map to `response_model` models at the edge. Returning lazy ORM objects creates hidden queries during serialization.
- **Build the app in a factory.** `create_app(settings)` makes tests and multiple configurations easy, and avoids work at import time.
- **Avoid circular imports.** Shared types go in `domain`. Routers import services, never the reverse.
- **Resist the "generic repository".** A repository with `get`, `list(filters...)`, `update(**kwargs)` for everything hides the real queries. Name methods after what the business asks for, such as `find_overdue(day)`.
- **Package by feature once it grows.** At scale, `accounts/`, `orders/` folders (each with router, service, repository) scale better than `routers/`, `services/` folders that mix everything.

| Symptom | Likely cause | First action |
|---|---|---|
| Tests need a database for simple rules | Rules live in endpoints or repositories | Move them to a service |
| Circular import at startup | Domain imports API modules | Keep imports one way |
| N+1 queries during serialization | ORM objects returned directly | Map to a read model in the service |
| Same rule copied in two routes | No service layer | Extract a service method |

{{< part "impact" "What you can do now" >}}

- Split an API into router, service and repository, with dependencies pointing inward.
- Use a `Protocol` and dependency injection to swap a database for an in-memory fake.
- Map domain errors to HTTP in one place.
- Choose a project layout, and know when layers are worth their cost.

{{< callout type="exercise" title="Exercise: A stock service" >}}
Write a domain layer for inventory: `Item(sku, quantity)`, errors `UnknownSku` and `NotEnoughStock`, a `StockRepository` Protocol with `get(sku)` and `save(item)`, an in-memory implementation, and a `StockService` with `receive(sku, qty)` (creates the item if needed) and `ship(sku, qty)`. Then add routes `POST /stock/{sku}/receive` and `POST /stock/{sku}/ship` with body `{"qty": int > 0}`, mapping `UnknownSku` to 404 and `NotEnoughStock` to 409 with exception handlers. Test the service alone first, then the HTTP layer.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from dataclasses import dataclass
from typing import Annotated, Protocol
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

@dataclass
class Item:
    sku: str
    quantity: int = 0

class UnknownSku(Exception): pass
class NotEnoughStock(Exception): pass

class StockRepository(Protocol):
    def get(self, sku: str) -> Item | None: ...
    def save(self, item: Item) -> None: ...

class MemoryStock:
    def __init__(self):
        self.items: dict[str, Item] = {}
    def get(self, sku): return self.items.get(sku)
    def save(self, item): self.items[item.sku] = item

class StockService:
    def __init__(self, repo: StockRepository):
        self.repo = repo
    def receive(self, sku: str, qty: int) -> Item:
        item = self.repo.get(sku) or Item(sku)
        item.quantity += qty
        self.repo.save(item)
        return item
    def ship(self, sku: str, qty: int) -> Item:
        item = self.repo.get(sku)
        if item is None:
            raise UnknownSku(sku)
        if item.quantity < qty:
            raise NotEnoughStock(sku)
        item.quantity -= qty
        self.repo.save(item)
        return item

# the rules, tested without HTTP
service = StockService(MemoryStock())
service.receive("pen", 10)
assert service.ship("pen", 4).quantity == 6
for sku, qty, error in [("ink", 1, UnknownSku), ("pen", 99, NotEnoughStock)]:
    try:
        service.ship(sku, qty)
    except error:
        pass
    else:
        raise AssertionError(error)

# the HTTP layer
repo = MemoryStock()
def get_service() -> StockService:
    return StockService(repo)

class Qty(BaseModel):
    qty: int = Field(gt=0)

app = FastAPI()

@app.post("/stock/{sku}/receive")
def receive(sku: str, body: Qty, service: Annotated[StockService, Depends(get_service)]):
    return service.receive(sku, body.qty)

@app.post("/stock/{sku}/ship")
def ship(sku: str, body: Qty, service: Annotated[StockService, Depends(get_service)]):
    return service.ship(sku, body.qty)

@app.exception_handler(UnknownSku)
async def unknown(request: Request, exc: UnknownSku):
    return JSONResponse({"detail": f"unknown sku {exc}"}, status_code=404)

@app.exception_handler(NotEnoughStock)
async def short(request: Request, exc: NotEnoughStock):
    return JSONResponse({"detail": f"not enough stock for {exc}"}, status_code=409)

client = TestClient(app)
assert client.post("/stock/pen/receive", json={"qty": 5}).json() == {"sku": "pen", "quantity": 5}
assert client.post("/stock/pen/ship", json={"qty": 2}).json()["quantity"] == 3
assert client.post("/stock/ink/ship", json={"qty": 1}).status_code == 404
assert client.post("/stock/pen/ship", json={"qty": 9}).status_code == 409
assert client.post("/stock/pen/ship", json={"qty": 0}).status_code == 422
```

</details>

{{< quiz id="fa8a" q="In a layered API, where do business rules belong?" options="In the service layer|In the router|In the repository" answer="0" explain="The service holds the rules and knows nothing about HTTP or SQL. Routers translate, and repositories store." >}}

{{< quiz id="fa8b" q="Why does the service depend on a Protocol rather than a SQL class?" options="So tests can inject a fake and storage can change without touching the rules|Because Protocols are faster|Because SQL classes cannot be imported" answer="0" explain="Depending on an interface lets you replace the storage, for example with an in-memory fake in tests." >}}

**Further reading**

- Harry Percival and Bob Gregory, *Architecture Patterns with Python* (O'Reilly, 2020). Free online at [cosmicpython.com](https://www.cosmicpython.com/).
- Martin Fowler, *Patterns of Enterprise Application Architecture* (Addison-Wesley, 2002), on Repository, Service Layer and Unit of Work.
- Robert C. Martin, *Clean Architecture* (Pearson, 2017), on the dependency rule.
- [FastAPI: Bigger applications](https://fastapi.tiangolo.com/tutorial/bigger-applications/)
- [Python: typing.Protocol](https://docs.python.org/3/library/typing.html#typing.Protocol)
