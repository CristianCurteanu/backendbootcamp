---
title: 'HTTP state management'
description: 'Build and parse HTTP cookies with http.cookies. Set Secure, HttpOnly and SameSite attributes to protect session cookies.'
linkTitle: 'HTTP state management'
weight: 19
---

{{< part "concept" "Why http.cookies" >}}

A **cookie** is a small value that the server asks the browser to store, using the `Set-Cookie` header. Browsers send it back with every request. Sessions and logins depend on it. The **http.cookies** module builds `Set-Cookie` headers and parses the `Cookie` header.

Web frameworks do this for you, but you must know the **security attributes**.

{{< part "code" "Create and read cookies" >}}

```python {output=auto}
from http.cookies import SimpleCookie

cookie = SimpleCookie()
cookie["session"] = "abc123"
cookie["session"]["path"] = "/"
cookie["session"]["httponly"] = True
cookie["session"]["secure"] = True
cookie["session"]["samesite"] = "Lax"
cookie["session"]["max-age"] = 3600
print(cookie.output())

incoming = SimpleCookie("theme=dark; session=abc123")
print({name: morsel.value for name, morsel in incoming.items()})
```

```text {filename="Output"}
Set-Cookie: session=abc123; HttpOnly; Max-Age=3600; Path=/; SameSite=Lax; Secure
{'theme': 'dark', 'session': 'abc123'}
```

- `cookie.output()` returns the `Set-Cookie:` header line.
- `SimpleCookie(text)` parses the value of a `Cookie` header.
- Each cookie is a **Morsel**. Use `.value` for its content.

{{< part "ops" "Pitfalls and checks" >}}

| Attribute | What it does | Use for |
|---|---|---|
| `Secure` | Send only over HTTPS | Always, for session cookies |
| `HttpOnly` | Hide from JavaScript | Session and login cookies, to reduce XSS damage |
| `SameSite=Lax` | Not sent on most cross-site requests | Helps prevent CSRF |
| `Max-Age` | Lifetime in seconds | Set a limit, do not keep sessions forever |

- Never store secrets or personal data in the cookie value. Store a random **session ID** (see `secrets`), and keep the data on the server.
- `samesite` needs Python 3.8 or newer.
- Cookie names and values have limits (about 4 KB). Large data does not fit.
- The browser, not Python, decides if it keeps a cookie. Test in a real browser.

```python {output=auto}
from http.cookies import SimpleCookie

bad = SimpleCookie()
try:
    bad["bad name"] = "x"
except Exception as error:
    print(type(error).__name__)
```

```text {filename="Output"}
CookieError
```

{{< part "impact" "What you can do now" >}}

- Create a safe `Set-Cookie` header.
- Parse a `Cookie` header.
- Explain `Secure`, `HttpOnly` and `SameSite`.

{{< quiz id="ck1" q="Which attribute hides a cookie from JavaScript?" options="Secure|HttpOnly|SameSite" answer="2" explain="`HttpOnly` blocks reading the cookie through `document.cookie`." >}}
