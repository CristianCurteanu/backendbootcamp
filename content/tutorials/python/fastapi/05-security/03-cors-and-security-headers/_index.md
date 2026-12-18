---
title: "CORS and Security Headers"
linkTitle: "CORS and Security Headers"
description: "Configure CORS correctly, validate hosts, add security headers, and protect cookie-based sessions from CSRF in a FastAPI service."
weight: 3
---

{{< part "concept" "The browser enforces rules the server must set up" >}}

Browsers protect users with the **same-origin policy**: a script on `https://app.example.com` may not read responses from `https://api.example.com`, because the **origin** (scheme, host and port) differs. **CORS** (Cross-Origin Resource Sharing) is how a server **relaxes** that rule for chosen origins, by sending headers such as `Access-Control-Allow-Origin`.

Four facts clear up most confusion:

- **CORS is enforced by browsers only.** `curl`, mobile apps and other servers ignore it. It protects users from malicious *pages*, not your API from attackers. It is **not authentication**.
- **Simple requests go straight through; others trigger a preflight.** A request with a JSON body, a custom header or a method such as `PUT` or `DELETE` is preceded by an `OPTIONS` request that asks permission. The browser sends the real request only if the answer allows it.
- **Credentials change the rules.** If the page sends cookies (`credentials: "include"`), the server must answer with an exact origin, never `*`, and send `Access-Control-Allow-Credentials: true`.
- **A CORS error often hides a server error.** If your API returns a 500 without CORS headers, the browser reports a CORS failure. Check the real response in the network tab.

Beyond CORS, a handful of **response headers** switch on browser protections at almost no cost: `Strict-Transport-Security` (always use HTTPS), `X-Content-Type-Options: nosniff` (do not guess content types), `Content-Security-Policy` (limit what the page may load) and `Referrer-Policy`. And when authentication uses **cookies**, the browser attaches them automatically to any request to your site, so a hostile page can trigger actions in a logged-in user's name: **CSRF** (cross-site request forgery). Cookies need `SameSite` and a server-side check.

```mermaid
sequenceDiagram
  participant B as Browser (app.example.com)
  participant A as API (api.example.com)
  B->>A: OPTIONS /items (Origin, Access-Control-Request-Method)
  A-->>B: 200 + Allow-Origin, Allow-Methods, Allow-Headers
  B->>A: PUT /items (Origin)
  A-->>B: 200 + Allow-Origin
```

{{< part "code" "CORS, hosts, headers and CSRF" >}}

### Allow specific origins

List the exact origins that may call the API. The middleware answers preflights itself and adds headers to real responses.

```python {output=auto}
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://app.example.com"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["ETag"],
    max_age=600,
)

@app.get("/items")
def items():
    return [1, 2, 3]

client = TestClient(app)
preflight = client.options("/items", headers={
    "Origin": "https://app.example.com",
    "Access-Control-Request-Method": "PUT",
    "Access-Control-Request-Headers": "authorization",
})
print(preflight.status_code, preflight.headers["access-control-allow-origin"], preflight.headers["access-control-max-age"])
print(preflight.headers["access-control-allow-methods"])
```

### What a disallowed origin gets

A request from another origin gets no CORS headers, so the browser refuses to expose the response. A disallowed preflight fails with 400.

```python {cont=true}
good = client.get("/items", headers={"Origin": "https://app.example.com"})
evil = client.get("/items", headers={"Origin": "https://evil.example.net"})
print(good.headers.get("access-control-allow-origin"), good.headers.get("access-control-allow-credentials"))
print(evil.status_code, evil.headers.get("access-control-allow-origin"))
bad_preflight = client.options("/items", headers={
    "Origin": "https://evil.example.net", "Access-Control-Request-Method": "GET"})
print(bad_preflight.status_code)
```

### Validate the Host header

Without a check, a forged `Host` header can poison links and caches. `TrustedHostMiddleware` rejects hosts you do not serve.

```python {cont=true}
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from starlette.middleware import Middleware

# Middleware must be set up before the first request, so this step builds its own app.
host_app = FastAPI(middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["api.example.com"])])

@host_app.get("/items")
def host_items():
    return [1]

print(TestClient(host_app, base_url="https://api.example.com").get("/items").status_code)
print(TestClient(host_app, base_url="https://attacker.example").get("/items").status_code)
```

### Add security headers to every response

A small pure ASGI middleware adds the headers once. For a JSON API, a very strict Content Security Policy is safe.

```python {cont=true}
SECURITY_HEADERS = [
    (b"strict-transport-security", b"max-age=63072000; includeSubDomains"),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
    (b"cache-control", b"no-store"),
]

class SecurityHeaders:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                existing = {name for name, _ in message["headers"]}
                message["headers"] = list(message["headers"]) + [h for h in SECURITY_HEADERS if h[0] not in existing]
            await send(message)

        await self.app(scope, receive, send_with_headers)

secure_app = FastAPI(middleware=[Middleware(SecurityHeaders)])

@secure_app.get("/items")
def secure_items():
    return [1]

response = TestClient(secure_app).get("/items")
print(sorted(k for k in response.headers if k in {h[0].decode() for h in SECURITY_HEADERS}))
```

### Block CSRF on cookie-authenticated writes

When a session cookie authenticates the user, check that unsafe methods come from your own origin. `SameSite=Lax` on the cookie is the first defense, and this check is the second.

```python {cont=true}
from typing import Annotated
from fastapi import Cookie, Depends, HTTPException, Request, Response

TRUSTED_ORIGINS = {"https://app.example.com"}

def csrf_guard(request: Request) -> None:
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin") or request.headers.get("referer", "")
        if not any(origin.startswith(o) for o in TRUSTED_ORIGINS):
            raise HTTPException(403, "cross-site request rejected")

session_app = FastAPI()

@session_app.post("/login")
def login(response: Response):
    response.set_cookie("session", "s-123", httponly=True, secure=True, samesite="lax", max_age=3600, path="/")
    return {"ok": True}

@session_app.post("/transfer", dependencies=[Depends(csrf_guard)])
def transfer(session: Annotated[str | None, Cookie()] = None):
    if session != "s-123":
        raise HTTPException(401, "not logged in")
    return {"moved": True}

web = TestClient(session_app, base_url="https://api.example.com")
cookie = web.post("/login").headers["set-cookie"]
print(cookie.split("; ")[1:])
print(web.post("/transfer", cookies={"session": "s-123"}, headers={"Origin": "https://evil.example.net"}).status_code)
print(web.post("/transfer", cookies={"session": "s-123"}, headers={"Origin": "https://app.example.com"}).json())
```

```text {filename="Output"}
200 https://app.example.com 600
GET, POST, PUT, DELETE
https://app.example.com true
200 None
400
200
400
['cache-control', 'content-security-policy', 'referrer-policy', 'strict-transport-security', 'x-content-type-options']
['HttpOnly', 'Max-Age=3600', 'Path=/', 'SameSite=lax', 'Secure']
403
{'moved': True}
```

### Read the results

- The preflight answered with the allowed origin, the methods and a `max-age`, so the browser caches it for 600 seconds.
- A request from the evil origin got no `access-control-allow-origin` header. A script on that page cannot read the response.
- The forged `Host` got 400, and the allowed host worked.
- Five security headers were added to a response by one middleware.
- The cross-site `POST` with a valid cookie was refused with 403, and the same request from the trusted origin succeeded.

{{< part "ops" "Browser security in production" >}}

- **Never combine `*` with credentials.** Browsers reject it, and the workaround of echoing the `Origin` header back is a vulnerability. Keep an allow-list in settings, per environment.
- **`allow_origin_regex` needs care.** An unanchored pattern such as `.*example.com` also matches `evil-example.com`. Prefer an explicit list.
- **Add `Vary: Origin`.** If the CORS answer depends on the `Origin` header, caches must know it. Starlette's middleware does this when origins are restricted.
- **Terminate TLS properly.** Use HTTPS only, redirect HTTP at the proxy, and enable HSTS once you are sure. Start with a small `max-age` and increase it, because HSTS cannot easily be undone.
- **Mind CSP on `/docs`.** Swagger UI loads scripts and styles from a CDN. A strict `default-src 'none'` breaks it. Apply the strict policy to API routes, and relax it for the docs path, or disable the docs in production.
- **Add middleware at startup.** Starlette builds the middleware stack on the first request, and `add_middleware` after that raises `RuntimeError`. Pass `middleware=[...]` to the constructor, or add it in the app factory.
- **Cookie flags are not optional.** Use `HttpOnly`, `Secure`, `SameSite=Lax` (or `Strict`), a narrow `Path` and the shortest life you can accept. Prefix with `__Host-` for strong binding to the origin.
- **Bearer tokens in headers are not sent automatically**, so pure header-token APIs are not vulnerable to classic CSRF. Cookies are, so protect them as above.
- **Scan your headers.** Run Mozilla Observatory or `securityheaders.com` against staging, and make the check part of releases.
- **CORS is not a firewall.** Authenticate and authorize every request on the server, whatever the origin.

| Symptom | Likely cause | First action |
|---|---|---|
| Browser says "blocked by CORS", server log shows 500 | The error response has no CORS headers | Fix the server error, check the network tab |
| Cookies not sent cross-site | Missing `credentials: "include"` or `SameSite=None; Secure` | Set both sides, use HTTPS |
| Preflight fails for `Authorization` header | Header not in `allow_headers` | Add it to the list |
| `/docs` is blank after adding CSP | Policy blocks the CDN assets | Relax CSP for the docs path only |

{{< part "impact" "What you can do now" >}}

- Configure CORS with exact origins, credentials and preflight caching, and debug "CORS errors" correctly.
- Reject forged hosts and add the standard security headers with one middleware.
- Defend cookie sessions with flags, `SameSite` and an Origin check.
- Explain what CORS protects and what it does not.

{{< callout type="exercise" title="Exercise: A strict CORS policy by environment" >}}
Write `create_app(allowed_origins: list[str])` that builds a FastAPI app with CORS limited to the given origins (credentials allowed). Add `GET /ping`. Check with the test client that (1) an allowed origin gets its own origin back in `access-control-allow-origin`, (2) a disallowed origin gets no such header, (3) with `allowed_origins=[]` no origin is ever allowed, and (4) the response varies on `Origin` (check that `vary` contains `Origin`).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

def create_app(allowed_origins: list[str]) -> FastAPI:
    app = FastAPI()
    app.add_middleware(CORSMiddleware, allow_origins=allowed_origins, allow_credentials=True,
                       allow_methods=["GET"], allow_headers=["Authorization"])

    @app.get("/ping")
    def ping():
        return {"pong": True}

    return app

client = TestClient(create_app(["https://app.example.com"]))
ok = client.get("/ping", headers={"Origin": "https://app.example.com"})
assert ok.headers["access-control-allow-origin"] == "https://app.example.com"
assert "Origin" in ok.headers.get("vary", "")
no = client.get("/ping", headers={"Origin": "https://evil.example.net"})
assert "access-control-allow-origin" not in no.headers
empty = TestClient(create_app([]))
assert "access-control-allow-origin" not in empty.get("/ping", headers={"Origin": "https://app.example.com"}).headers
```

</details>

{{< quiz id="fa19a" q="Does CORS stop a script such as curl from calling your API?" options="No, CORS is enforced by browsers only|Yes, it blocks all clients|Only for POST requests" answer="0" explain="CORS tells browsers which pages may read responses. Other clients ignore it, so the server must still authenticate and authorize." >}}

{{< quiz id="fa19b" q="A page sends cookies to your API. What must the Allow-Origin header be?" options="The exact origin, not *|Always *|Empty" answer="0" explain="With credentials, browsers refuse a wildcard. The server must name the exact origin and send Allow-Credentials: true." >}}

**Further reading**

- [MDN: Cross-Origin Resource Sharing (CORS)](https://developer.mozilla.org/en-US/docs/Web/HTTP/CORS)
- [FastAPI: CORS (Cross-Origin Resource Sharing)](https://fastapi.tiangolo.com/tutorial/cors/)
- [OWASP: CSRF Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
- [OWASP: HTTP Headers Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html)
- [MDN: Content Security Policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/CSP)
- Andrew Hoffman, *Web Application Security* (O'Reilly, 2020).
