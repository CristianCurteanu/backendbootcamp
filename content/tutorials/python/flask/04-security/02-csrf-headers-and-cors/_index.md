---
title: "CSRF, Security Headers and CORS"
linkTitle: "CSRF, Headers and CORS"
description: "Defend a Flask app in the browser: CSRF tokens and SameSite, CSP with nonces, security headers, CORS allow-lists, trusted hosts and safe redirects."
weight: 2
---

{{< part "concept" "The browser is part of your attack surface" >}}

Browsers attach cookies automatically to every request for a site, whoever caused the request. That is the root of **cross-site request forgery (CSRF)**: a page on `evil.example` can submit a hidden form to `bank.example/transfer`, and the browser sends your session cookie with it. The server sees a valid, authenticated request. Defences work by proving that the request came from **your own pages**:

- **`SameSite` cookies** (`Lax` or `Strict`) stop the browser from sending the session cookie on most cross-site POSTs. It is the first layer, and is on by default in modern browsers, but it is not a complete defence (sibling subdomains are "same site", and old browsers differ).
- **CSRF tokens** (the *synchronizer token* pattern): the server puts a random token in the session and in every form or request header, and rejects unsafe requests (`POST`, `PUT`, `PATCH`, `DELETE`) whose token is missing or wrong. An attacker's page cannot read your token because of the browser's same-origin policy. **Flask-WTF** provides `CSRFProtect`, and the mechanism is simple enough to build, as this lesson does.
- Never change state on `GET`, because links and images trigger GETs freely.

Other browser-side protections are HTTP **headers** that tell the browser how strict to be:

- **`Content-Security-Policy` (CSP)** restricts where scripts, styles, frames and connections may come from. A policy with `script-src 'nonce-...'` and no `unsafe-inline` turns most XSS bugs into harmless text, because injected scripts have no matching nonce. A *nonce* is a random value generated for **each response** and placed on your own `<script>` tags.
- **`X-Content-Type-Options: nosniff`**, **`Referrer-Policy`**, **`Permissions-Policy`**, **`Strict-Transport-Security`** (HTTPS only) and **`frame-ancestors`** (clickjacking) are cheap and should be on everywhere.
- **CORS** (Cross-Origin Resource Sharing) is the opposite: it is how a server *relaxes* the same-origin policy for specific origins. A **preflight** `OPTIONS` request asks permission before a non-simple request. The dangerous mistake is reflecting any `Origin` together with `Access-Control-Allow-Credentials: true`, which lets any website call your API as the logged-in user. Use an explicit **allow-list**.

Two last details complete the surface: validate the **`Host` header** (`TRUSTED_HOSTS`, Flask 3.1), so that poisoned `Host` values cannot make you generate password reset links for an attacker's domain, and only redirect to **safe, relative** `next` URLs, or you have an **open redirect** for phishing.

```mermaid
flowchart LR
  E["evil.example form"] -->|"cookie sent automatically"| S["POST /transfer"]
  S --> C{"CSRF token valid?"}
  C -->|"no"| R["400 rejected"]
  C -->|"yes"| A["state change allowed"]
  P["your page"] -->|"token in form or header"| S
```

{{< part "code" "Attack it, then defend it" >}}

### A vulnerable endpoint

The app trusts the session cookie alone. The test client plays an attacker's page: it has the victim's cookie (as a browser would send it) but no knowledge of any token. The transfer succeeds.

```python {output=auto}
import hmac
import secrets

from flask import Flask, abort, g, jsonify, make_response, redirect, render_template_string, request, session, url_for
from urllib.parse import urljoin, urlparse

BALANCES = {"ada": 100}
naive = Flask("naive")
naive.config["SECRET_KEY"] = "demo-key-for-the-lesson"

@naive.post("/login")
def naive_login():
    session["user"] = "ada"
    return {"ok": True}

@naive.post("/transfer")
def naive_transfer():
    if session.get("user") != "ada":
        abort(401)
    BALANCES["ada"] -= int(request.form["amount"])
    return {"balance": BALANCES["ada"]}

victim = naive.test_client()
victim.post("/login")
# the attacker's page makes the victim's browser send this form post, cookie included
print(victim.post("/transfer", data={"amount": "60"}).get_json())
```

### Add token verification

The protected app registers all its hooks before it serves a request (Flask forbids changes afterwards). A `before_request` hook rejects unsafe methods without a valid token. The token comes from a header (for fetch calls) or a form field, and `hmac.compare_digest` compares in constant time. The login route is exempt, because no session exists yet.

```python {cont=true}
app = Flask(__name__)
app.config.update(SECRET_KEY="demo-key-for-the-lesson", TRUSTED_HOSTS=["localhost"], SESSION_COOKIE_SAMESITE="Lax")
BALANCES["ada"] = 100

@app.post("/login")
def login():
    session.clear()
    session["user"] = "ada"
    session["csrf"] = secrets.token_urlsafe(24)
    return {"csrf_token": session["csrf"]}

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_EXEMPT = {"login"}

@app.before_request
def csrf_protect():
    if request.method in SAFE_METHODS or request.endpoint in CSRF_EXEMPT:
        return
    expected = session.get("csrf", "")
    supplied = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
    if not expected or not hmac.compare_digest(expected, supplied):
        abort(400, description="CSRF token missing or invalid")

@app.post("/transfer")
def transfer():
    if session.get("user") != "ada":
        abort(401)
    BALANCES["ada"] -= int(request.form["amount"])
    return {"balance": BALANCES["ada"]}

```

### A Content Security Policy with a nonce

Every response gets a fresh nonce. The page's own inline script carries it, and the policy allows only scripts with that nonce. The headers are added in `after_request`, together with the other cheap protections. That hook also runs for requests that an earlier hook rejected, so it must not assume that `before_request` set the nonce.

```python {cont=true}
@app.before_request
def make_nonce():
    g.csp_nonce = secrets.token_urlsafe(16)

@app.after_request
def security_headers(response):
    nonce = g.get("csp_nonce") or secrets.token_urlsafe(16)        # a rejected request may skip make_nonce
    response.headers["Content-Security-Policy"] = (
        f"default-src 'self'; script-src 'self' 'nonce-{nonce}'; style-src 'self'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
    if request.is_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

@app.get("/page")
def page():
    return render_template_string('<h1>Hi</h1><script nonce="{{ nonce }}">console.log("ok")</script>', nonce=g.csp_nonce)

```

### CORS with an allow-list

Only listed origins get CORS headers, and `Vary: Origin` keeps caches from mixing responses. The preflight request answers with the allowed methods and headers. An unknown origin gets no CORS headers at all, so the browser blocks the response.

```python {cont=true}
ALLOWED_ORIGINS = {"https://app.example.com"}

@app.after_request
def cors(response):
    origin = request.headers.get("Origin")
    response.vary.add("Origin")
    if origin in ALLOWED_ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        if request.method == "OPTIONS":
            response.headers["Access-Control-Allow-Methods"] = "GET, POST"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-CSRF-Token"
            response.headers["Access-Control-Max-Age"] = "600"
    return response

@app.get("/api/ping")
def ping():
    return {"pong": True}

```

### Trusted hosts and safe redirects

An unknown `Host` is rejected before any view runs. A `next` parameter is only followed when it stays on the same host.

```python {cont=true}
def is_safe_redirect(target):
    ref, test = urlparse(request.host_url), urlparse(urljoin(request.host_url, target))
    return test.scheme in {"http", "https"} and ref.netloc == test.netloc

@app.get("/go")
def go():
    target = request.args.get("next", "/")
    return redirect(target if is_safe_redirect(target) else url_for("page"))

```

### Run the attacks against the protected app

The same client plays the victim and the attacker. All lines below use the app that was fully configured above.

```python {cont=true}
victim = app.test_client()
token = victim.post("/login").get_json()["csrf_token"]
print("no token      :", victim.post("/transfer", data={"amount": "10"}).status_code)
print("wrong token   :", victim.post("/transfer", data={"amount": "10", "csrf_token": "guess"}).status_code)
print("form token    :", victim.post("/transfer", data={"amount": "10", "csrf_token": token}).get_json())
print("header token  :", victim.post("/transfer", data={"amount": "5"}, headers={"X-CSRF-Token": token}).get_json())
print("GET stays open:", victim.get("/nothing").status_code)

first = victim.get("/page", base_url="https://localhost")
second = victim.get("/page", base_url="https://localhost")
policy = first.headers["Content-Security-Policy"]
nonce = policy.split("'nonce-")[1].split("'")[0]
print("nonce in header equals nonce in HTML:", f'nonce="{nonce}"' in first.get_data(as_text=True))
print("nonce changes per response:", nonce != second.headers["Content-Security-Policy"].split("'nonce-")[1].split("'")[0])
print({name: first.headers[name] for name in ("X-Content-Type-Options", "Referrer-Policy", "Strict-Transport-Security")})
print("HSTS absent on http:", "Strict-Transport-Security" not in victim.get("/page").headers)

good = victim.get("/api/ping", headers={"Origin": "https://app.example.com"})
bad = victim.get("/api/ping", headers={"Origin": "https://evil.example"})
pre = victim.options("/api/ping", headers={"Origin": "https://app.example.com", "Access-Control-Request-Method": "POST"})
print(good.headers.get("Access-Control-Allow-Origin"), "|", bad.headers.get("Access-Control-Allow-Origin"), "|", good.headers["Vary"])
print(pre.status_code, pre.headers["Access-Control-Allow-Methods"], "|", pre.headers["Access-Control-Allow-Headers"])

print("bad host:", victim.get("/page", base_url="http://evil.test").status_code)
for target in ("/account", "https://evil.example/phish", "//evil.example/x", "javascript:alert(1)"):
    print(f"{target:28} ->", victim.get("/go", query_string={"next": target}).headers["Location"])
```

```text {filename="Output"}
{'balance': 40}
no token      : 400
wrong token   : 400
form token    : {'balance': 90}
header token  : {'balance': 85}
GET stays open: 404
nonce in header equals nonce in HTML: True
nonce changes per response: True
{'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'strict-origin-when-cross-origin', 'Strict-Transport-Security': 'max-age=31536000; includeSubDomains'}
HSTS absent on http: True
https://app.example.com | None | Origin
200 GET, POST | Content-Type, X-CSRF-Token
bad host: 400
/account                     -> /account
https://evil.example/phish   -> /page
//evil.example/x             -> /page
javascript:alert(1)          -> /page
```

### Read the results

- The unprotected transfer ran with nothing but the cookie, so a cross-site form could drain the account. Without a token and with a wrong token the protected route answered `400` (and still carried the security headers), and with the right token (form field or header) it worked. A `GET` was not blocked.
- The CSP header carried a fresh nonce on every response, and the inline script had the same nonce, so only that script is allowed to run. A script injected through an XSS bug would not have it. HSTS was only sent on the HTTPS request.
- The CORS handler echoed only the listed origin and `Vary: Origin`, answered the preflight with the allowed methods and headers, and gave nothing to the unknown origin.
- The unknown `Host` got `400`. Same-host paths were kept, while absolute URLs, protocol-relative URLs (`//evil.example`) and `javascript:` URLs were replaced by the default page.

{{< part "ops" "Rolling out browser defences" >}}

- **Start CSP in report-only mode** (`Content-Security-Policy-Report-Only` with a `report-to` endpoint), watch the violations for a week, fix inline scripts and third-party widgets, and then enforce. Avoid `unsafe-inline` and `unsafe-eval` in `script-src`.
- **Use Flask-WTF's `CSRFProtect` or the equivalent** for all session-authenticated, state-changing endpoints. APIs that authenticate with a bearer token in the `Authorization` header (not a cookie) are not CSRF-prone, because browsers do not attach that header automatically.
- **Set cookies defensively**: `Secure`, `HttpOnly`, `SameSite=Lax`, and the `__Host-` prefix for the session cookie when you can (it forces `Secure`, `Path=/`, and no `Domain`).
- **Never combine `Allow-Origin: *` with credentials**, and never reflect an unvalidated `Origin`. Keep the allow-list in configuration, and review it when new front ends are added.
- **Terminate HSTS carefully.** Start with a short `max-age`, add `includeSubDomains` only when all subdomains support HTTPS, and consider preload only when you are ready for it, because it is hard to undo.
- **Test with scanners and the browser.** Mozilla Observatory and `securityheaders.com` grade headers, and the browser console shows CSP violations. Add a CI test that asserts the key headers on a few routes.
- **Configure the proxy as well.** Some headers belong at the edge (HSTS, request size limits, TLS settings). Make sure the proxy sets `X-Forwarded-Proto` and that `ProxyFix` trusts only your proxy.

| Symptom | Likely cause | First action |
|---|---|---|
| Legitimate forms fail with `400` after enabling CSRF | The token is missing from the form or from AJAX headers | Render `csrf_token` in templates, add the header in the front-end client |
| Inline scripts stop working after CSP | No nonce on the script tags | Add `nonce="{{ csp_nonce }}"`, move scripts to files |
| Browser blocks API calls with a CORS error | The origin is not in the allow-list, or credentials are not allowed | Add the origin, send `Allow-Credentials`, handle `OPTIONS` |
| Password reset links point to an attacker's host | The `Host` header is trusted | Set `TRUSTED_HOSTS` and build absolute URLs from configuration |

{{< part "impact" "What you can do now" >}}

- Explain how CSRF works and defend with SameSite cookies and verified tokens.
- Set a nonce-based CSP and other security headers, and roll them out in report-only mode first.
- Configure CORS with an allow-list, and validate hosts and redirect targets.

{{< callout type="exercise" title="Exercise: Safe redirects" >}}
Write a function `safe_next(target, host)` that returns `target` when it is a relative path starting with a single `/` (not `//`), or an absolute `http` or `https` URL whose host equals `host`, and returns `"/"` for anything else, including backslash tricks such as `/\evil.example`, `javascript:` URLs and empty values. Check that `/account`, `/a?b=1` and `https://app.example.com/x` (with host `app.example.com`) are kept, and that `//evil.example`, `https://evil.example/`, `javascript:alert(1)`, `/\evil.example`, and an empty string become `/`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from urllib.parse import urlparse

def safe_next(target, host):
    if not target or "\\" in target:
        return "/"
    parsed = urlparse(target)
    if not parsed.scheme and not parsed.netloc:
        return target if target.startswith("/") and not target.startswith("//") else "/"
    if parsed.scheme in {"http", "https"} and parsed.netloc == host:
        return target
    return "/"

host = "app.example.com"
for kept in ("/account", "/a?b=1", "https://app.example.com/x"):
    assert safe_next(kept, host) == kept
for bad in ("//evil.example", "https://evil.example/", "javascript:alert(1)", "/\\evil.example", ""):
    assert safe_next(bad, host) == "/"
```

</details>

{{< quiz id="fl42a" q="Why can an attacker's page not read your CSRF token?" options="The same-origin policy blocks cross-origin pages from reading your responses|Tokens are encrypted|Browsers hide cookies" answer="0" explain="The attacker can make the browser send a request but cannot read the response that contains the token, so cannot include a valid one." >}}

{{< quiz id="fl42b" q="What is wrong with reflecting any Origin and sending Allow-Credentials: true?" options="Any website can call your API as the logged-in user|It is slower|Browsers ignore it" answer="0" explain="CORS exists to restrict that. Reflecting every origin with credentials removes the protection of the same-origin policy for your API." >}}

**Further reading**

- [OWASP Cheat Sheet Series: Cross-Site Request Forgery Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) and [Content Security Policy](https://cheatsheetseries.owasp.org/cheatsheets/Content_Security_Policy_Cheat_Sheet.html)
- [MDN Web Docs: Content Security Policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/CSP) and [Cross-Origin Resource Sharing](https://developer.mozilla.org/en-US/docs/Web/HTTP/CORS)
- [Flask-WTF documentation: CSRF Protection](https://flask-wtf.readthedocs.io/en/latest/csrf/)
- [W3C: Content Security Policy Level 3](https://www.w3.org/TR/CSP3/) and [Fetch Standard: CORS protocol](https://fetch.spec.whatwg.org/#http-cors-protocol)
- Michal Zalewski, *The Tangled Web* (No Starch Press, 2011).
- Dafydd Stuttard and Marcus Pinto, *The Web Application Hacker's Handbook*, 2nd edition (Wiley, 2011).
