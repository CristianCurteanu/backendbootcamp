---
title: "Authorization and Scopes"
linkTitle: "Authorization and Scopes"
description: "Decide what an authenticated caller may do: OAuth2 scopes with SecurityScopes, roles, object-level checks against BOLA, tenant isolation and a tested policy."
weight: 2
---

{{< part "concept" "Being logged in is not being allowed" >}}

Authentication tells you **who** is calling. **Authorization** decides **what they may do**. The most common serious API vulnerability is not a broken login, but a missing authorization check: the API verifies a token and then hands out any record the caller asks for. OWASP ranks this first in its API Security Top 10 as **Broken Object Level Authorization (BOLA)**, also called IDOR. A user changes `/invoices/17` to `/invoices/18` and reads someone else's invoice.

Authorization has three levels, and you need all of them:

1. **Function level: may this caller use this operation?** Decided by **roles** (admin, editor, viewer) or **scopes** (`invoices:read`, `invoices:write`). Scopes are fine-grained permissions carried in the token. FastAPI supports them natively with `Security(...)` and `SecurityScopes`.
2. **Object level: may this caller use this record?** The invoice must belong to the caller, or to their organization. The check is part of the **query**, not an afterthought.
3. **Property level: may this caller see or set this field?** Read and write models hide or reject fields such as `cost` or `is_admin` (lesson 3 of module 01).

Follow two rules. **Deny by default**: a route with no declared requirement should not be reachable, so put the requirement in a dependency every route has to pass. **Authorize on the server**: a hidden button in the UI is not security.

```mermaid
flowchart LR
  R["Request + token"] --> A["Authenticate: who?"] --> F["Function level: scope or role"] --> O["Object level: owner or tenant"] --> P["Property level: allowed fields"] --> E["Endpoint"]
```

{{< part "code" "Scopes, ownership and a tested policy" >}}

### Tokens that carry scopes

A scope is a string in the token. The token endpoint would grant them from the user's role. Here a helper makes tokens for the examples.

```python {output=auto}
import time
import jwt

SECRET = "s" * 40
ROLE_SCOPES = {
    "viewer": ["invoices:read"],
    "editor": ["invoices:read", "invoices:write"],
    "admin": ["invoices:read", "invoices:write", "invoices:delete"],
}

def make_token(user: str, role: str, org: str) -> str:
    now = int(time.time())
    claims = {"sub": user, "org": org, "scope": " ".join(ROLE_SCOPES[role]), "iat": now, "exp": now + 900}
    return jwt.encode(claims, SECRET, algorithm="HS256")

print(jwt.decode(make_token("ada", "editor", "acme"), SECRET, algorithms=["HS256"])["scope"])
```

### Check scopes with SecurityScopes

`Security()` is `Depends()` plus required scopes. One dependency reads the scopes that the route and its parents declared, and compares them with the token.

```python {cont=true}
from typing import Annotated
from fastapi import Depends, FastAPI, HTTPException, Security
from fastapi.security import OAuth2PasswordBearer, SecurityScopes
from fastapi.testclient import TestClient

oauth2 = OAuth2PasswordBearer(tokenUrl="token", scopes={
    "invoices:read": "Read invoices", "invoices:write": "Create and edit invoices", "invoices:delete": "Delete invoices"})

def current_user(security_scopes: SecurityScopes, token: Annotated[str, Depends(oauth2)]) -> dict:
    try:
        claims = jwt.decode(token, SECRET, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.InvalidTokenError:
        raise HTTPException(401, "invalid token", headers={"WWW-Authenticate": "Bearer"})
    granted = set(claims.get("scope", "").split())
    missing = [s for s in security_scopes.scopes if s not in granted]
    if missing:
        raise HTTPException(403, f"missing scope: {', '.join(missing)}")
    return {"id": claims["sub"], "org": claims["org"], "scopes": granted}

app = FastAPI()
INVOICES = {
    1: {"id": 1, "org": "acme", "owner": "ada", "amount": 100},
    2: {"id": 2, "org": "acme", "owner": "bo", "amount": 250},
    3: {"id": 3, "org": "globex", "owner": "cy", "amount": 900},
}

@app.get("/invoices")
def list_invoices(user: Annotated[dict, Security(current_user, scopes=["invoices:read"])]):
    return [i["id"] for i in INVOICES.values() if i["org"] == user["org"]]

client = TestClient(app)
def auth(user, role, org):
    return {"Authorization": f"Bearer {make_token(user, role, org)}"}

print(client.get("/invoices").status_code)
print(client.get("/invoices", headers=auth("ada", "viewer", "acme")).json())
```

### Function-level rules per route

Each route lists the scopes it needs. A viewer may read but not write, and only an admin may delete.

```python {cont=true}
@app.post("/invoices", status_code=201)
def create_invoice(amount: int, user: Annotated[dict, Security(current_user, scopes=["invoices:write"])]):
    invoice = {"id": max(INVOICES) + 1, "org": user["org"], "owner": user["id"], "amount": amount}
    INVOICES[invoice["id"]] = invoice
    return invoice

@app.delete("/invoices/{invoice_id}", status_code=204)
def delete_invoice(invoice_id: int, user: Annotated[dict, Security(current_user, scopes=["invoices:delete"])]):
    INVOICES.pop(invoice_id, None)

viewer, editor, admin = auth("vi", "viewer", "acme"), auth("ed", "editor", "acme"), auth("ad", "admin", "acme")
print(client.post("/invoices?amount=5", headers=viewer).json())
print(client.post("/invoices?amount=5", headers=editor).status_code)
print(client.delete("/invoices/4", headers=editor).status_code, client.delete("/invoices/4", headers=admin).status_code)
```

### Object-level authorization

The vulnerable version loads by id only. The safe version puts the organization in the lookup, and answers 404 for records the caller may not know exist.

```python {cont=true}
@app.get("/vulnerable/invoices/{invoice_id}")
def vulnerable(invoice_id: int, user: Annotated[dict, Security(current_user, scopes=["invoices:read"])]):
    invoice = INVOICES.get(invoice_id)                 # BUG: no ownership check
    if invoice is None:
        raise HTTPException(404, "not found")
    return invoice

def get_visible_invoice(invoice_id: int, user: dict) -> dict:
    invoice = INVOICES.get(invoice_id)
    if invoice is None or invoice["org"] != user["org"]:        # same answer for "missing" and "not yours"
        raise HTTPException(404, "invoice not found")
    return invoice

@app.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: int, user: Annotated[dict, Security(current_user, scopes=["invoices:read"])]):
    return get_visible_invoice(invoice_id, user)

acme = auth("ada", "viewer", "acme")
print("vulnerable leaks other org:", client.get("/vulnerable/invoices/3", headers=acme).json())
print("safe:", client.get("/invoices/3", headers=acme).status_code, client.get("/invoices/1", headers=acme).json()["amount"])
```

### A policy function you can test

Rules that depend on the record, such as "editors may change only their own invoices", belong in one function. A table of cases then documents and tests the rules.

```python {cont=true}
def can(user: dict, action: str, invoice: dict) -> bool:
    if invoice["org"] != user["org"]:
        return False
    if action == "read":
        return "invoices:read" in user["scopes"]
    if action == "update":
        return "invoices:write" in user["scopes"] and (invoice["owner"] == user["id"] or "invoices:delete" in user["scopes"])
    return False

@app.put("/invoices/{invoice_id}")
def update_invoice(invoice_id: int, amount: int, user: Annotated[dict, Security(current_user, scopes=["invoices:read"])]):
    invoice = get_visible_invoice(invoice_id, user)
    if not can(user, "update", invoice):
        raise HTTPException(403, "you cannot change this invoice")
    invoice["amount"] = amount
    return invoice

cases = [("ada", "editor", "acme", 1, 200), ("ada", "editor", "acme", 2, 403), ("ad", "admin", "acme", 2, 200),
         ("ada", "editor", "acme", 3, 404), ("vi", "viewer", "acme", 1, 403)]
print([client.put(f"/invoices/{i}?amount=1", headers=auth(u, r, o)).status_code for u, r, o, i, _ in cases])
print([expected for *_, expected in cases])
```

```text {filename="Output"}
invoices:read invoices:write
401
[1, 2]
{'detail': 'missing scope: invoices:write'}
201
403 204
vulnerable leaks other org: {'id': 3, 'org': 'globex', 'owner': 'cy', 'amount': 900}
safe: 404 100
[200, 403, 200, 404, 403]
[200, 403, 200, 404, 403]
```

### Read the results

- Without a token the route answered 401. With the wrong scope it answered 403, with the missing scope named. The viewer could read but not create.
- The vulnerable route returned an invoice from another organization. The safe route answered 404 for it, so a caller cannot even learn that invoice 3 exists.
- The table of cases ran every combination of user, role and record, and the statuses match the expectations.

{{< part "ops" "Authorization that survives refactors" >}}

- **Deny by default.** Add the authentication dependency at the router or app level (`APIRouter(dependencies=[Depends(...)])`), and make public routes the explicit exception, for example a separate router named `public`.
- **Put the tenant in every query.** A repository method such as `get_invoice(org_id, invoice_id)` cannot be called without the organization. This is much safer than checking after the fetch. For PostgreSQL, **row-level security** adds a second layer that holds even if code forgets.
- **Use unguessable ids where they are public.** UUIDs hide the number of records, but they do **not** replace authorization checks.
- **403 or 404?** Return 404 when revealing existence is a leak (invoices, accounts). Return 403 when the caller already knows the resource and lacks the right.
- **Test the matrix.** Keep a table of (role, resource owner, action, expected status) as a test, like the one above. Run it in CI, so a new route without a check shows up as a failing or missing row.
- **Keep scopes small and stable.** Scopes become part of your public contract. Do not encode user ids in them. Issue only the scopes a client needs (least privilege).
- **Log authorization failures.** A user who triggers many 403 and 404 responses is probing. Log the user, the route and the resource id, never the token.
- **Check again on writes that change ownership.** Moving a record between tenants, or setting `owner`, needs its own rule.

| Symptom | Likely cause | First action |
|---|---|---|
| Users read each other's records | Lookup by id only (BOLA) | Add the owner or tenant to the query |
| New route is open to everyone | Dependency added per route, forgotten once | Router-level dependency, deny by default |
| Scopes in docs but not enforced | Scope names in `OAuth2PasswordBearer` only | Require them with `Security(..., scopes=[...])` |
| Admin power leaks to editors | Role checks scattered over routes | One `can()` policy and a test matrix |

{{< part "impact" "What you can do now" >}}

- Separate authentication from authorization and implement scopes with `Security` and `SecurityScopes`.
- Find and fix BOLA with tenant-aware queries, and choose between 403 and 404.
- Express record-level rules in one policy function and test them as a matrix.
- Apply deny-by-default and least privilege to routers and tokens.

{{< callout type="exercise" title="Exercise: Documents shared with a team" >}}
Write `GET /docs/{doc_id}` and `DELETE /docs/{doc_id}`. A document has `owner` and `team` fields. A user (from a bearer token as above, with claims `sub` and `team`) may **read** a document if it is in their team, and may **delete** it only if they own it. Others get 404 if the document is in another team, and 403 if it is in their team but they are not the owner (for delete). Write a table of cases and check the statuses.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import time
from typing import Annotated
import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import OAuth2PasswordBearer
from fastapi.testclient import TestClient

SECRET = "t" * 40
DOCS = {1: {"owner": "ada", "team": "blue"}, 2: {"owner": "bo", "team": "blue"}, 3: {"owner": "cy", "team": "red"}}
oauth2 = OAuth2PasswordBearer(tokenUrl="token")

def user_from(token: Annotated[str, Depends(oauth2)]) -> dict:
    try:
        claims = jwt.decode(token, SECRET, algorithms=["HS256"])
    except jwt.InvalidTokenError:
        raise HTTPException(401, "invalid token")
    return {"id": claims["sub"], "team": claims["team"]}

User = Annotated[dict, Depends(user_from)]
app = FastAPI()

def visible_doc(doc_id: int, user: dict) -> dict:
    doc = DOCS.get(doc_id)
    if doc is None or doc["team"] != user["team"]:
        raise HTTPException(404, "document not found")
    return doc

@app.get("/docs/{doc_id}")
def read_doc(doc_id: int, user: User):
    return visible_doc(doc_id, user)

@app.delete("/docs/{doc_id}", status_code=204)
def delete_doc(doc_id: int, user: User):
    doc = visible_doc(doc_id, user)
    if doc["owner"] != user["id"]:
        raise HTTPException(403, "only the owner may delete")
    DOCS.pop(doc_id)

def headers(user, team):
    now = int(time.time())
    return {"Authorization": "Bearer " + jwt.encode({"sub": user, "team": team, "exp": now + 60}, SECRET, algorithm="HS256")}

client = TestClient(app)
assert client.get("/docs/1").status_code == 401
assert client.get("/docs/1", headers=headers("bo", "blue")).status_code == 200
assert client.get("/docs/3", headers=headers("bo", "blue")).status_code == 404
assert client.get("/docs/99", headers=headers("bo", "blue")).status_code == 404
assert client.delete("/docs/1", headers=headers("bo", "blue")).status_code == 403
assert client.delete("/docs/3", headers=headers("bo", "blue")).status_code == 404
assert client.delete("/docs/2", headers=headers("bo", "blue")).status_code == 204
assert client.get("/docs/2", headers=headers("bo", "blue")).status_code == 404
```

</details>

{{< quiz id="fa18a" q="What is Broken Object Level Authorization?" options="A caller can access records that belong to someone else by changing an id|A token that has expired|A password that is stored in plain text" answer="0" explain="The API checks that the caller is logged in, but not that the requested object is theirs. Put the owner or tenant in the lookup." >}}

{{< quiz id="fa18b" q="Why return 404 instead of 403 for another tenant's record?" options="403 would confirm that the record exists|404 is faster|403 is not an HTTP status" answer="0" explain="A 403 tells the caller the resource exists but is forbidden. For private resources a 404 reveals nothing." >}}

**Further reading**

- [OWASP API Security Top 10 (2023): API1 Broken Object Level Authorization](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/)
- [FastAPI: OAuth2 scopes](https://fastapi.tiangolo.com/advanced/security/oauth2-scopes/)
- [OWASP: Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)
- [PostgreSQL: Row security policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
- Neil Madden, *API Security in Action* (Manning, 2020), the chapters on authorization and access control.
- Andrew Hoffman, *Web Application Security* (O'Reilly, 2020).
