---
title: "Sessions, Passwords and Login"
linkTitle: "Sessions, Passwords and Login"
description: "Build a safe login flow: hashed passwords, signed cookie sessions and their limits, cookie flags, fixation, timed tokens, key rotation and brute-force limits."
weight: 1
---

{{< part "concept" "A cookie session is signed, not secret" >}}

Flask's default `session` is a **client-side session**: the data is serialized into a cookie, and signed with `SECRET_KEY` using `itsdangerous`. Two consequences define how you can use it:

- **It is tamper-proof, not private.** The server rejects a cookie whose signature does not match, so a client cannot change `session["user_id"]`. But the payload is only base64-encoded, so anyone who has the cookie can **read** it. Never put secrets or personal data in it.
- **It cannot be revoked by the server alone.** There is no server-side record to delete. Logging out clears the cookie in that browser, but a copied cookie stays valid until it expires. If you need immediate revocation (a stolen device, a password change), store a **session version or id** server-side and compare it on every request, or use a server-side session store such as Redis through an extension (Flask-Session).

Authentication has more parts than "compare the password":

- **Password storage.** Store a slow, salted hash, never the password. Werkzeug's `generate_password_hash` uses **scrypt** by default, and it embeds the algorithm, parameters and salt in the stored string, so you can raise the cost later and re-hash on the next successful login.
- **Session fixation.** When privileges change (login, logout, role change) start a **new** session (`session.clear()` and set the new values), so an identifier planted before login does not become an authenticated one.
- **Cookie flags.** `SESSION_COOKIE_HTTPONLY` (JavaScript cannot read it, on by default), `SESSION_COOKIE_SECURE` (sent only over HTTPS), and `SESSION_COOKIE_SAMESITE="Lax"` (not sent on cross-site POSTs, which blocks most CSRF) are the baseline. `PERMANENT_SESSION_LIFETIME` sets the expiry.
- **Enumeration and brute force.** Return the **same message and about the same time** whether the user exists or not, and limit attempts per account and per IP. Otherwise an attacker learns valid usernames and guesses passwords without hindrance.
- **One-time tokens** (password reset, e-mail confirmation) are signed, **timed** and **purpose-bound** values (`URLSafeTimedSerializer` with a `salt`), and are verified together with current server state, for example that the password has not changed since.

Libraries such as **Flask-Login** (session handling and `@login_required`) and **Authlib** (OAuth and OpenID Connect) implement much of this. You still need to understand it, because the security properties come from these details.

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Flask
  B->>S: POST /login (user, password)
  S->>S: verify scrypt hash, same time for unknown user
  S->>S: session.clear(), session["uid"] = id
  S-->>B: Set-Cookie: session=signed; HttpOnly; Secure; SameSite=Lax
  B->>S: GET /me (cookie)
  S->>S: verify signature, load user
  S-->>B: 200 profile
```

{{< part "code" "A login flow, attacked step by step" >}}

### Hash passwords

`generate_password_hash` produces a self-describing string with a random salt. Hashing the same password twice gives different values, and `check_password_hash` reads the parameters back from the stored value.

```python {output=auto}
from werkzeug.security import check_password_hash, generate_password_hash

stored = generate_password_hash("correct horse battery staple")
print(stored.split("$")[0], "|", len(stored), "chars")
print(stored != generate_password_hash("correct horse battery staple"))
print(check_password_hash(stored, "correct horse battery staple"), check_password_hash(stored, "wrong"))

weak = generate_password_hash("secret", method="pbkdf2:sha256:1000")
print(weak.split("$")[0], "| still verifies:", check_password_hash(weak, "secret"))
```

### The login, logout and profile routes

The login route clears the old session before it stores the new identity, treats unknown users and wrong passwords alike, and spends the same work on a dummy hash when the user does not exist.

```python {cont=true}
from flask import Flask, abort, g, jsonify, request, session

app = Flask(__name__)
app.config.update(SECRET_KEY="a-long-random-secret-for-the-demo-only", SESSION_COOKIE_SECURE=True, SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=3600)
USERS = {"ada": {"id": 1, "hash": generate_password_hash("analytical-engine"), "session_version": 1}}
DUMMY_HASH = generate_password_hash("not-a-real-password")

@app.post("/login")
def login():
    body = request.get_json()
    user = USERS.get(body.get("username", ""))
    ok = check_password_hash(user["hash"] if user else DUMMY_HASH, body.get("password", ""))
    if not (user and ok):
        return {"error": "invalid username or password"}, 401
    session.clear()                                    # new session: prevents fixation
    session.update(uid=user["id"], name=body["username"], v=user["session_version"])
    session.permanent = True
    return {"ok": True}

@app.before_request
def load_user():
    g.user = None
    uid = session.get("uid")
    if uid is not None:
        user = next((u for u in USERS.values() if u["id"] == uid), None)
        if user and user["session_version"] == session.get("v"):
            g.user = user
        else:
            session.clear()                            # revoked or unknown

@app.get("/me")
def me():
    if g.user is None:
        abort(401)
    return {"id": g.user["id"], "name": session["name"]}

@app.post("/logout")
def logout():
    session.clear()
    return {"ok": True}

client = app.test_client()
print(client.post("/login", json={"username": "ada", "password": "bad"}).status_code, client.post("/login", json={"username": "nobody", "password": "bad"}).get_json())
print(client.get("/me").status_code)
response = client.post("/login", json={"username": "ada", "password": "analytical-engine"}, base_url="https://localhost")
cookie = response.headers["Set-Cookie"]
flags = [flag.strip() for flag in cookie.split(";")[1:]]
print(response.status_code, "Expires set:", any(f.startswith("Expires") for f in flags), [f for f in flags if not f.startswith("Expires")])
print(client.get("/me", base_url="https://localhost").get_json())
```

### Read and tamper with the cookie

The payload is readable by anyone who holds the cookie. A modified payload fails the signature check, and the server treats it as an empty session. Logging out in one browser does not invalidate a copy of the cookie, so the server must also check the `session_version`.

```python {cont=true}
import base64, json

raw = client.get_cookie("session", domain="localhost").value
payload = raw.split(".")[0]
print("readable:", json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))))

forged = base64.urlsafe_b64encode(json.dumps({"uid": 99, "name": "root", "v": 1}).encode()).decode().rstrip("=") + "." + raw.split(".", 1)[1]
attacker = app.test_client()
attacker.set_cookie("session", forged, domain="localhost")
print("forged cookie:", attacker.get("/me", base_url="https://localhost").status_code)

copy = app.test_client()
copy.set_cookie("session", raw, domain="localhost")
client.post("/logout", base_url="https://localhost")
print("after logout, stolen copy still works:", copy.get("/me", base_url="https://localhost").status_code)
USERS["ada"]["session_version"] += 1                 # server-side revocation
print("after version bump:", copy.get("/me", base_url="https://localhost").status_code)
```

### Rotate the secret key

Changing `SECRET_KEY` invalidates every session. `SECRET_KEY_FALLBACKS` lets the old key keep verifying while new cookies are signed with the new key, so users stay logged in during a rotation.

```python {cont=true}
USERS["ada"]["session_version"] = 1
old = Flask("old"); old.config["SECRET_KEY"] = "old-key"
signer = old.session_interface.get_signing_serializer(old)
old_cookie = signer.dumps({"uid": 1, "name": "ada", "v": 1})

for label, config in [("new key only", {"SECRET_KEY": "new-key"}), ("with fallback", {"SECRET_KEY": "new-key", "SECRET_KEY_FALLBACKS": ["old-key"]})]:
    app.config.update(config)
    probe = app.test_client()
    probe.set_cookie("session", old_cookie, domain="localhost")
    print(label, "->", probe.get("/me", base_url="https://localhost").status_code)
```

### Timed, purpose-bound tokens

A password reset link carries a signed token that expires, only works for its purpose (the `salt`) and is tied to the current password hash, so using it once invalidates it.

```python {cont=true}
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

serializer = URLSafeTimedSerializer("reset-secret", salt="password-reset")

def make_reset_token(user_id, password_hash):
    return serializer.dumps({"uid": user_id, "ph": password_hash[-12:]})

def read_reset_token(token, current_hash, max_age=900):
    data = serializer.loads(token, max_age=max_age)
    if data["ph"] != current_hash[-12:]:
        raise BadSignature("token already used")
    return data["uid"]

token = make_reset_token(1, USERS["ada"]["hash"])
print("valid:", read_reset_token(token, USERS["ada"]["hash"]))
for label, call in [("expired", lambda: read_reset_token(token, USERS["ada"]["hash"], max_age=-1)),
                    ("wrong purpose", lambda: URLSafeTimedSerializer("reset-secret", salt="email-confirm").loads(token, max_age=900)),
                    ("after password change", lambda: read_reset_token(token, generate_password_hash("new-password")))]:
    try:
        call()
    except (SignatureExpired, BadSignature) as error:
        print(label, "->", type(error).__name__)
```

### Slow down guessing

A small per-account limiter with an injectable clock locks an account for a period after repeated failures. In production use a shared store (Redis) or Flask-Limiter, because in-process counters are per worker.

```python {cont=true}
class LoginThrottle:
    def __init__(self, limit=3, window=300, clock=None):
        import time
        self.limit, self.window, self.clock = limit, window, clock or time.monotonic
        self.failures = {}

    def blocked(self, key):
        now = self.clock()
        recent = [t for t in self.failures.get(key, []) if now - t < self.window]
        self.failures[key] = recent
        return len(recent) >= self.limit

    def record_failure(self, key):
        self.failures.setdefault(key, []).append(self.clock())

now = [0.0]
throttle = LoginThrottle(clock=lambda: now[0])
attempts = []
for _ in range(5):
    if throttle.blocked("ada"):
        attempts.append("blocked")
    else:
        throttle.record_failure("ada")
        attempts.append("failed")
now[0] = 301
print(attempts, "| after the window:", "blocked" if throttle.blocked("ada") else "allowed")
```

```text {filename="Output"}
scrypt:32768:8:1 | 162 chars
True
True False
pbkdf2:sha256:1000 | still verifies: True
401 {'error': 'invalid username or password'}
401
200 Expires set: True ['Secure', 'HttpOnly', 'Path=/', 'SameSite=Lax']
{'id': 1, 'name': 'ada'}
readable: {'_permanent': True, 'name': 'ada', 'uid': 1, 'v': 1}
forged cookie: 401
after logout, stolen copy still works: 200
after version bump: 401
new key only -> 401
with fallback -> 200
valid: 1
expired -> SignatureExpired
wrong purpose -> BadTimeSignature
after password change -> BadSignature
['failed', 'failed', 'failed', 'blocked', 'blocked'] | after the window: allowed
```

### Read the results

- The scrypt hash string starts with the algorithm and its parameters, and two hashes of the same password differ because of the random salt. An older `pbkdf2` hash still verifies, which is how you can upgrade the algorithm over time by re-hashing on login.
- Wrong passwords and unknown users produced the same `401` and message. A successful login set a cookie with `HttpOnly`, `Secure` and `SameSite=Lax` and an expiry.
- The cookie payload could be read by decoding it. A forged copy with a different `uid` failed the signature check and got `401`. A stolen copy kept working after logout until the server-side `session_version` changed, which shows why a purely client-side session cannot be revoked.
- A rotation with only the new key logged everyone out (`401`), while `SECRET_KEY_FALLBACKS` kept the old cookie valid.
- The reset token worked once, failed when expired, failed for another purpose, and failed after the password changed.
- The throttle allowed three failures, blocked the next two attempts, and allowed attempts again after the window passed.

{{< part "ops" "Hardening authentication in production" >}}

- **Always serve over HTTPS**, set `SESSION_COOKIE_SECURE=True`, send `Strict-Transport-Security`, and redirect HTTP to HTTPS at the proxy. Behind a proxy, make Flask see the right scheme with `ProxyFix`.
- **Manage the secret key like a credential.** Generate it with `secrets.token_hex(32)`, keep it in a secret manager, never commit it, and rotate it with `SECRET_KEY_FALLBACKS`. A leaked key lets an attacker forge any session.
- **Choose the session design on purpose.** Client-side sessions are simple and stateless but cannot be revoked and are limited to about 4 KB. Use server-side sessions (Redis) when you need revocation, a "log out everywhere" button, or large session data.
- **Use a password policy that helps users.** Require length (at least 12), check against breached passwords (the Pwned Passwords range API with k-anonymity), allow password managers, and avoid forced periodic changes. Follow NIST SP 800-63B.
- **Add multi-factor authentication** for privileged users (TOTP or WebAuthn, for example with `pyotp` or `webauthn`), and log security events: logins, failures, password changes and resets, with IP and user agent.
- **Throttle and monitor.** Rate-limit login, reset and registration per account and per IP (Flask-Limiter with Redis), alert on spikes of failures, and consider a CAPTCHA only after repeated failures.
- **Expire what you issue.** Short lifetimes for reset tokens and e-mail links, an idle timeout for sessions, and an absolute maximum. Invalidate sessions after a password change.
- **Do not roll your own crypto.** Use Werkzeug, `itsdangerous`, `cryptography` and established libraries. Be cautious with homemade JWT code, and prefer server-side sessions for browser apps.

| Symptom | Likely cause | First action |
|---|---|---|
| Users logged out after every deploy | `SECRET_KEY` generated at start-up, or different per worker | Load one stable key from the environment |
| Session cookie missing on the HTTPS site | `SESSION_COOKIE_SECURE` with the proxy hiding HTTPS | Configure `ProxyFix` so Flask sees `https` |
| Stolen session still works after logout | Client-side session without a server-side check | Add a session version or move to a server-side store |
| Attackers enumerate usernames | Different messages or timing for unknown users | Return one message and hash a dummy value |

{{< part "impact" "What you can do now" >}}

- Store passwords with scrypt and upgrade hashes over time.
- Explain what a signed cookie does and does not protect, and design revocation.
- Set cookie flags, prevent fixation, rotate keys and issue timed one-time tokens.
- Add throttling and uniform responses to resist guessing and enumeration.

{{< callout type="exercise" title="Exercise: A one-time e-mail confirmation token" >}}
Write `make_token(email)` and `confirm(token, max_age=3600)` using `URLSafeTimedSerializer("key", salt="email-confirm")`. `confirm` must return the e-mail for a fresh token, raise `SignatureExpired` for an expired one (use `max_age=-1`), and raise `BadSignature` for a token signed with a different salt or a tampered one (change the last character). Also keep a set `USED` and make `confirm` raise `BadSignature` the second time the same token is used.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

serializer = URLSafeTimedSerializer("key", salt="email-confirm")
USED = set()

def make_token(email):
    return serializer.dumps(email)

def confirm(token, max_age=3600):
    email = serializer.loads(token, max_age=max_age)
    if token in USED:
        raise BadSignature("token already used")
    USED.add(token)
    return email

token = make_token("ada@example.com")
assert confirm(token) == "ada@example.com"

try:
    confirm(token)
except BadSignature:
    pass
else:
    raise AssertionError("token reused")

fresh = make_token("grace@example.com")
try:
    confirm(fresh, max_age=-1)
except SignatureExpired:
    pass
else:
    raise AssertionError("expired token accepted")

other = URLSafeTimedSerializer("key", salt="password-reset").dumps("x")
tampered = fresh[:-1] + ("A" if fresh[-1] != "A" else "B")
for bad in (other, tampered):
    try:
        confirm(bad)
    except BadSignature:
        pass
    else:
        raise AssertionError("bad token accepted")
```

</details>

{{< quiz id="fl41a" q="What can someone who copies a Flask session cookie do?" options="Read its contents, and replay it until it expires|Nothing, it is encrypted|Change the user id inside it" answer="0" explain="The cookie is signed, not encrypted. It cannot be modified without the key, but it can be read and replayed unless the server also checks revocable state." >}}

{{< quiz id="fl41b" q="Why call session.clear() at login?" options="To prevent session fixation by starting from a fresh session|To save memory|To log the user out" answer="0" explain="Anything an attacker planted in the previous session must not survive the change of privilege." >}}

**Further reading**

- [Flask documentation: Security Considerations](https://flask.palletsprojects.com/en/stable/web-security/) and [Sessions](https://flask.palletsprojects.com/en/stable/api/#sessions)
- [OWASP Cheat Sheet Series: Authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html), [Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) and [Password Storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- [NIST SP 800-63B: Digital Identity Guidelines, Authentication and Lifecycle Management](https://pages.nist.gov/800-63-3/sp800-63b.html)
- [RFC 6265bis: Cookies](https://datatracker.ietf.org/doc/draft-ietf-httpbis-rfc6265bis/) and [RFC 7914: scrypt](https://www.rfc-editor.org/rfc/rfc7914.html)
- Dafydd Stuttard and Marcus Pinto, *The Web Application Hacker's Handbook*, 2nd edition (Wiley, 2011), the chapters on authentication and session management.
- Ross Anderson, *Security Engineering*, 3rd edition (Wiley, 2020), the chapters on passwords and access control.
