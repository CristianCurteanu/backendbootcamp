---
title: "Password Hashing and JWT Authentication"
linkTitle: "Password Hashing and JWT Authentication"
description: "Store passwords with scrypt, issue and verify signed JWT access tokens, rotate refresh tokens, and avoid the common token pitfalls in FastAPI."
weight: 1
---

{{< part "concept" "Authentication answers one question: who is calling?" >}}

**Authentication** proves identity. **Authorization** decides what that identity may do (next lesson). Mixing them up is the source of many security bugs, so build them as separate steps.

A password flow has two jobs.

**Job 1: store passwords so that a database leak is not a disaster.** Never store passwords, and never use a fast hash such as SHA-256 on its own. Use a **slow, salted, memory-hard** password hash such as **scrypt**, **Argon2id** or **bcrypt**. Each password gets a random **salt**, so identical passwords produce different hashes, and the work factor makes mass guessing expensive. Compare with a **constant-time** function, so that response timing does not leak information.

**Job 2: after login, prove identity on every later request without sending the password.** The server issues a **token**. A **JWT** (JSON Web Token, RFC 7519) is a signed JSON document: header, **claims** (payload) and signature, joined by dots. The common claims are `sub` (the user), `exp` (expiry), `iat` (issued at), `iss` (issuer), `aud` (audience) and `jti` (a unique id). The server verifies the signature and the claims with no database lookup, which makes JWTs easy to scale.

The trade-off is that a JWT cannot be taken back before it expires. So the usual design is:

- A **short-lived access token** (5 to 15 minutes), sent in the `Authorization: Bearer ...` header.
- A **long-lived refresh token** (days), used only to get new access tokens. It is stored on the server so it can be **rotated** (each use gives a new one) and **revoked**.

A JWT is **signed, not encrypted**. Anyone can read its claims. Never put secrets or sensitive personal data in it.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as API
  C->>S: POST /token (username, password)
  S-->>C: access token (15 min) + refresh token
  C->>S: GET /me with Bearer access token
  S-->>C: 200 (signature and claims verified)
  C->>S: POST /refresh with refresh token
  S-->>C: new access token + new refresh token
```

{{< part "code" "Hashing, tokens and the login flow" >}}

### Hash and verify passwords

`hashlib.scrypt` is in the standard library. The stored string holds the parameters and the salt, so you can raise the cost later and still verify old hashes.

```python {output=auto}
import base64
import hashlib
import hmac
import os

N, R, P = 2**14, 8, 1

def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, dklen=32)
    return "scrypt${}${}${}${}${}".format(N, R, P, base64.b64encode(salt).decode(), base64.b64encode(digest).decode())

def verify_password(password: str, stored: str) -> bool:
    _, n, r, p, salt, digest = stored.split("$")
    candidate = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt),
                               n=int(n), r=int(r), p=int(p), dklen=32)
    return hmac.compare_digest(candidate, base64.b64decode(digest))     # constant time

stored = hash_password("correct horse battery")
print(stored.split("$")[:4], len(stored) > 80)
print(verify_password("correct horse battery", stored), verify_password("wrong", stored))
print(hash_password("same") != hash_password("same"))
```

### Create and verify tokens

PyJWT signs the claims. Always **pin the algorithm** when decoding, and require the claims you rely on.

```python {cont=true}
import time
import jwt

SECRET = "change-me-" + "x" * 32          # in real code: from settings, 32+ random bytes
ISSUER, AUDIENCE = "https://api.example.com", "example-clients"

def make_token(subject: str, minutes: int = 15, **extra) -> str:
    now = int(time.time())
    claims = {"sub": subject, "iat": now, "exp": now + minutes * 60,
              "iss": ISSUER, "aud": AUDIENCE, **extra}
    return jwt.encode(claims, SECRET, algorithm="HS256")

def read_token(token: str) -> dict:
    return jwt.decode(token, SECRET, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER,
                      options={"require": ["exp", "sub", "iat"]})

token = make_token("ada", role="admin")
print(token.count("."), read_token(token)["sub"])
print(jwt.get_unverified_header(token))
```

### Reject bad tokens

Expired, tampered, wrong-audience and unsigned (`alg: none`) tokens must all fail. Each failure is a subclass of `InvalidTokenError`.

```python {cont=true}
def outcome(token: str) -> str:
    try:
        read_token(token)
        return "accepted"
    except jwt.InvalidTokenError as error:
        return type(error).__name__

expired = make_token("ada", minutes=-1)
tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
other_audience = jwt.encode({"sub": "ada", "iat": int(time.time()), "exp": int(time.time()) + 60,
                             "iss": ISSUER, "aud": "someone-else"}, SECRET, algorithm="HS256")
unsigned = jwt.encode({"sub": "ada", "iat": 1, "exp": int(time.time()) + 60, "iss": ISSUER, "aud": AUDIENCE},
                      key="", algorithm="none")
for name, candidate in [("expired", expired), ("tampered", tampered), ("audience", other_audience), ("alg none", unsigned)]:
    print(name, "->", outcome(candidate))
```

### Login and a protected endpoint

`OAuth2PasswordRequestForm` reads the standard form fields. `OAuth2PasswordBearer` extracts the Bearer token and adds the lock icon to the docs. Verify against a dummy hash for unknown users, so timing does not reveal which usernames exist.

```python {cont=true}
from typing import Annotated
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.testclient import TestClient

USERS = {"ada": {"password_hash": hash_password("lovelace-pass"), "role": "admin"}}
DUMMY_HASH = hash_password("dummy")

app = FastAPI()
oauth2 = OAuth2PasswordBearer(tokenUrl="token")

@app.post("/token")
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()]):
    user = USERS.get(form.username)
    ok = verify_password(form.password, user["password_hash"] if user else DUMMY_HASH)
    if not user or not ok:
        raise HTTPException(401, "incorrect username or password", headers={"WWW-Authenticate": "Bearer"})
    return {"access_token": make_token(form.username, role=user["role"]), "token_type": "bearer"}

def current_user(token: Annotated[str, Depends(oauth2)]) -> dict:
    try:
        claims = read_token(token)
    except jwt.InvalidTokenError:
        raise HTTPException(401, "invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    return {"name": claims["sub"], "role": claims.get("role", "user")}

@app.get("/me")
def me(user: Annotated[dict, Depends(current_user)]):
    return user

client = TestClient(app)
print(client.get("/me").status_code)
print(client.post("/token", data={"username": "ada", "password": "nope"}).status_code)
login_response = client.post("/token", data={"username": "ada", "password": "lovelace-pass"}).json()
print(login_response["token_type"])
print(client.get("/me", headers={"Authorization": f"Bearer {login_response['access_token']}"}).json())
```

### Refresh tokens with rotation

A refresh token is random, stored on the server, and works once. Using it returns a new pair. If an old one is used again, someone copied it, so revoke the whole family.

```python {cont=true}
import secrets

refresh_store: dict[str, dict] = {}      # token -> {"user": ..., "family": ..., "used": bool}

def issue_refresh(user: str, family: str | None = None) -> str:
    token = secrets.token_urlsafe(32)
    refresh_store[token] = {"user": user, "family": family or secrets.token_hex(8), "used": False}
    return token

@app.post("/refresh")
def refresh(refresh_token: str):
    record = refresh_store.get(refresh_token)
    if record is None:
        raise HTTPException(401, "unknown refresh token")
    if record["used"]:                                   # reuse: treat as theft
        for t in [t for t, r in refresh_store.items() if r["family"] == record["family"]]:
            del refresh_store[t]
        raise HTTPException(401, "refresh token reuse detected, session revoked")
    record["used"] = True
    user = USERS[record["user"]]
    return {"access_token": make_token(record["user"], role=user["role"]),
            "refresh_token": issue_refresh(record["user"], record["family"])}

first = issue_refresh("ada")
second = client.post(f"/refresh?refresh_token={first}").json()["refresh_token"]
print(client.post(f"/refresh?refresh_token={first}").json()["detail"])
print(client.post(f"/refresh?refresh_token={second}").status_code)
```

```text {filename="Output"}
['scrypt', '16384', '8', '1'] True
True False
True
2 ada
{'alg': 'HS256', 'typ': 'JWT'}
expired -> ExpiredSignatureError
tampered -> InvalidSignatureError
audience -> InvalidAudienceError
alg none -> InvalidAlgorithmError
401
401
bearer
{'name': 'ada', 'role': 'admin'}
refresh token reuse detected, session revoked
401
```

### Read the results

- The hash string records its parameters and salt. Two hashes of the same password differ, and only the right password verifies.
- Each bad token failed with a different, precise error, including the unsigned `alg: none` token, which the pinned algorithm rejects.
- `/me` answered 401 without a token, and 200 with a valid one. The wrong password and an unknown user both give the same 401.
- Reusing an old refresh token was detected, and it also invalidated the newer token from the same family.

{{< part "ops" "Authentication you can defend" >}}

- **Hash cost is a dial.** Aim for roughly 100 to 500 ms per hash on your production hardware, and re-tune yearly. Because the stored string carries the parameters, you can **rehash on login** when the cost changes. Hashing is CPU and memory heavy, so run it in a thread or process, not on the event loop, and limit login attempts (next lessons).
- **Prefer a vetted library for passwords in new code.** `argon2-cffi` (Argon2id) is the current OWASP first choice. The scrypt example above uses only the standard library so that it runs anywhere.
- **Key management.** Keep the signing key in a secret manager, not in the repository. Use 32 or more random bytes for HS256. With several services that only verify tokens, use an **asymmetric** algorithm (RS256 or EdDSA): the issuer keeps the private key, and others use the public key, which you publish as a JWKS document. Add a `kid` header to rotate keys without downtime.
- **Always pin `algorithms=[...]`.** Accepting whatever the token says is the cause of the "alg none" and key-confusion attacks. Check `exp`, `aud` and `iss` too.
- **Short access tokens.** Revocation is hard, so keep the lifetime small. Where you must cut a session at once, keep a deny list of `jti` values until their expiry, or check a user "token version" in the database.
- **Where tokens live in browsers.** A token in `localStorage` is readable by any injected script. An `HttpOnly`, `Secure`, `SameSite` cookie is not, but it needs CSRF protection. Choose on purpose, and pair either with a strict Content Security Policy.
- **Give no hints.** The same message and status for an unknown user and a wrong password, and similar timing. Log the real reason on the server.
- **Do not log tokens or passwords.** Redact the `Authorization` header and form fields in access logs and error reports.
- **Use TLS everywhere.** Bearer tokens are as good as passwords to anyone who can read them.

| Symptom | Likely cause | First action |
|---|---|---|
| Valid users get 401 after a while | Clock skew between servers, or tokens too short | Allow `leeway` of a few seconds, sync clocks |
| Anyone can forge tokens | Algorithm not pinned, or weak key | Pin algorithms, use a long random key |
| Login endpoint slows the whole API | Hashing on the event loop | Run in a thread, rate limit |
| Stolen refresh token keeps working | No rotation or reuse detection | Rotate and revoke the token family |

{{< part "impact" "What you can do now" >}}

- Store passwords with a salted, memory-hard hash and verify in constant time.
- Issue and verify JWTs with pinned algorithms and required claims, and recognize the classic attacks.
- Build a login flow with a bearer scheme, and a refresh flow with rotation and reuse detection.
- Choose signing keys, lifetimes and storage with their trade-offs in mind.

{{< callout type="exercise" title="Exercise: A token with a version" >}}
Add instant revocation to the token flow. Each user in `USERS` has a `token_version` (integer, starting at 1). Put it in the token as the claim `ver`. In `current_user`, reject (401) a token whose `ver` is lower than the user's current version. Add `POST /logout-everywhere` (authenticated) that increases the user's `token_version`. Check that a token works before logout-everywhere, and gets a 401 afterwards, while a newly issued token works.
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

SECRET = "k" * 40
USERS = {"ada": {"token_version": 1}}

def make_token(name: str) -> str:
    now = int(time.time())
    return jwt.encode({"sub": name, "iat": now, "exp": now + 900, "ver": USERS[name]["token_version"]},
                      SECRET, algorithm="HS256")

app = FastAPI()
oauth2 = OAuth2PasswordBearer(tokenUrl="token")

def current_user(token: Annotated[str, Depends(oauth2)]) -> str:
    try:
        claims = jwt.decode(token, SECRET, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.InvalidTokenError:
        raise HTTPException(401, "invalid token")
    user = USERS.get(claims["sub"])
    if user is None or claims.get("ver", 0) < user["token_version"]:
        raise HTTPException(401, "token revoked")
    return claims["sub"]

@app.get("/me")
def me(name: Annotated[str, Depends(current_user)]):
    return {"name": name}

@app.post("/logout-everywhere")
def logout_everywhere(name: Annotated[str, Depends(current_user)]):
    USERS[name]["token_version"] += 1
    return {"version": USERS[name]["token_version"]}

client = TestClient(app)
old = {"Authorization": f"Bearer {make_token('ada')}"}
assert client.get("/me", headers=old).json() == {"name": "ada"}
assert client.post("/logout-everywhere", headers=old).json() == {"version": 2}
assert client.get("/me", headers=old).status_code == 401
new = {"Authorization": f"Bearer {make_token('ada')}"}
assert client.get("/me", headers=new).status_code == 200
```

</details>

{{< quiz id="fa17a" q="Why must you pass algorithms=[...] when decoding a JWT?" options="Otherwise an attacker may choose a weak or no signature algorithm|It makes decoding faster|PyJWT cannot decode without it" answer="0" explain="If the verifier trusts the algorithm named in the token, attackers can forge tokens with alg none or confuse key types. Pin the algorithm." >}}

{{< quiz id="fa17b" q="What does refresh token rotation with reuse detection protect against?" options="A stolen refresh token being used quietly for a long time|Weak passwords|Slow hashing" answer="0" explain="Each refresh token works once. If an old one appears again, someone copied it, so the whole family is revoked." >}}

**Further reading**

- [RFC 7519: JSON Web Token (JWT)](https://www.rfc-editor.org/rfc/rfc7519.html) and [RFC 8725: JWT Best Current Practices](https://www.rfc-editor.org/rfc/rfc8725.html)
- [RFC 6750: Bearer Token Usage](https://www.rfc-editor.org/rfc/rfc6750.html)
- [OWASP: Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- [FastAPI: Security, OAuth2 with Password and JWT](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)
- [PyJWT documentation](https://pyjwt.readthedocs.io/)
- Neil Madden, *API Security in Action* (Manning, 2020), the chapters on authentication, tokens and JWTs.
