---
title: "Web Security and Hardening"
linkTitle: "Web Security and Hardening"
description: "Harden a Django deployment: check --deploy, HTTPS and security headers, CSP, SQL injection and XSS boundaries, safe redirects, host validation and proxies."
weight: 3
---

{{< part "concept" "Secure by default, unless you opt out" >}}

Django has a good security record because many protections are on by default: the ORM parameterizes queries, templates escape output, `CsrfViewMiddleware` checks tokens, sessions use random ids, and passwords are hashed. Production security then comes down to three activities: **not turning these protections off**, **configuring the settings that depend on your deployment** (HTTPS, cookies, hosts), and **knowing where the boundary of each protection lies**, since every one of them has a way around, usually raw SQL, `|safe` and trusted headers.

The settings and middleware that matter most:

- **HTTPS everywhere.** `SECURE_SSL_REDIRECT` sends HTTP to HTTPS. `SECURE_HSTS_SECONDS` (with `INCLUDE_SUBDOMAINS` and `PRELOAD` after you are sure) tells browsers to use HTTPS only. `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` keep cookies off plain HTTP. Behind a TLS-terminating proxy, `SECURE_PROXY_SSL_HEADER` tells Django how to know a request was HTTPS, and it must only be used when the proxy overwrites that header.
- **Security headers.** `SecurityMiddleware` adds `X-Content-Type-Options: nosniff`, `Referrer-Policy` and `Cross-Origin-Opener-Policy`. `XFrameOptionsMiddleware` blocks clickjacking with `X-Frame-Options`. Since Django 6.0, `ContentSecurityPolicyMiddleware` and the `SECURE_CSP` setting build a **Content Security Policy**, which tells the browser which sources of scripts, styles and frames are allowed and is the strongest defense against XSS after escaping.
- **Host validation.** `ALLOWED_HOSTS` stops the `Host` header from being used to poison password-reset links and caches.
- **`DEBUG = False`** in production, with errors going to logs, because debug pages leak settings and source code. And a long, random `SECRET_KEY` from the environment, used for signing sessions, tokens and password-reset links. `SECRET_KEY_FALLBACKS` lets you rotate it without logging everyone out.
- **The audit command.** `python manage.py check --deploy` lists weak settings with ids such as `security.W004`. Run it in CI against the production settings.

The boundaries to remember: **SQL** is safe through the ORM and through `raw()` and `cursor.execute()` **only when you pass parameters** instead of formatting strings. **HTML** is safe through templates **until** you use `|safe`, `mark_safe` or write HTML in Python. **Redirects** are safe only for URLs you validated. **Headers** such as `X-Forwarded-*` and `Host` come from the client unless a trusted proxy controls them.

```mermaid
flowchart LR
  C["Client"] -->|"HTTPS + HSTS"| P["Proxy: TLS, strips X-Forwarded-*"]
  P --> S["SecurityMiddleware: redirect, headers"] --> X["CSRF, clickjacking, CSP"] --> V["View: ORM params, escaped templates"]
  A["check --deploy"] -.->|"audits"| S
```

{{< part "code" "Audit, harden and attack your own app" >}}

### Run the deployment audit on weak settings

`run_checks(include_deployment_checks=True)` is what `check --deploy` calls. A development-style configuration produces many findings, each with an id that you can look up in the documentation.

```python {output=auto}
import re
import django
from django.conf import settings

settings.configure(
    DEBUG=True, SECRET_KEY="django-insecure-short", ALLOWED_HOSTS=[], ROOT_URLCONF=__name__, USE_TZ=True,
    INSTALLED_APPS=["django.contrib.contenttypes"], MIDDLEWARE=[],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    TEMPLATES=[{"BACKEND": "django.template.backends.django.DjangoTemplates", "OPTIONS": {
        "context_processors": ["django.template.context_processors.csp"],      # makes {{ csp_nonce }} available
        "loaders": [("django.template.loaders.locmem.Loader", {"page.html": '<script nonce="{{ csp_nonce }}">1</script>'})]}}],
)
django.setup()

from django.core import checks
from django.http import HttpResponse
from django.shortcuts import render
from django.test import Client, override_settings
from django.urls import path

def home(request):
    return HttpResponse("hello")

urlpatterns = [path("", home), path("secure/", lambda r: HttpResponse(str(r.is_secure()))),
               path("page/", lambda r: render(r, "page.html"))]

def audit():
    return sorted(message.id for message in checks.run_checks(include_deployment_checks=True) if message.id.startswith("security."))

print("weak:", audit())
```

### Apply the hardened settings

One dictionary holds the production values. After applying it, the audit has nothing left to report. The dictionary is reused in the next steps.

```python {cont=true}
from django.utils.csp import CSP

HARDENED = dict(
    DEBUG=False,
    SECRET_KEY="r4nd0m-" + "k3y-" * 15 + "x9Z",
    ALLOWED_HOSTS=["testserver"],
    MIDDLEWARE=[
        "django.middleware.security.SecurityMiddleware",
        "django.middleware.clickjacking.XFrameOptionsMiddleware",
        "django.middleware.csp.ContentSecurityPolicyMiddleware",
        "django.middleware.common.CommonMiddleware",                 # validates the Host header
        "django.middleware.csrf.CsrfViewMiddleware",
    ],
    SECURE_SSL_REDIRECT=True, SECURE_HSTS_SECONDS=31536000, SECURE_HSTS_INCLUDE_SUBDOMAINS=True, SECURE_HSTS_PRELOAD=True,
    SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True,
    SECURE_CSP={"default-src": [CSP.SELF], "script-src": [CSP.SELF, CSP.NONCE], "frame-ancestors": [CSP.NONE]},
)

with override_settings(**HARDENED):
    print("hardened:", audit())
```

### See the headers a browser receives

A plain HTTP request is redirected, and an HTTPS request carries the protective headers, including a fresh CSP nonce for each response. The nonce is created only when a template uses it, through the `csp` context processor, and the same value appears in the header and in the script tag.

```python {cont=true}
with override_settings(**HARDENED):
    client = Client()
    print(client.get("/").status_code, client.get("/")["Location"])
    first, second = client.get("/page/", secure=True), client.get("/page/", secure=True)
    for header in ("Strict-Transport-Security", "X-Content-Type-Options", "Referrer-Policy",
                   "Cross-Origin-Opener-Policy", "X-Frame-Options", "Content-Security-Policy"):
        shown = re.sub(r"nonce-[^']+", "nonce-…", first[header])
        print(f"{header}: {shown}")
    nonce = re.search(r"nonce-([^']+)", first["Content-Security-Policy"]).group(1)
    print("nonce differs:", first["Content-Security-Policy"] != second["Content-Security-Policy"], "| in page:", nonce in first.content.decode())
```

### Host header and proxy trust

A request with an unknown `Host` is rejected. Behind a proxy, Django sees plain HTTP unless it is told which header to trust. Trusting `X-Forwarded-Proto` is only safe when the proxy removes any value sent by the client.

```python {cont=true}
with override_settings(**{**HARDENED, "SECURE_SSL_REDIRECT": False}):
    print("unknown host:", Client().get("/", secure=True, headers={"host": "evil.test"}).status_code)
    behind_proxy = Client().get("/secure/", headers={"x-forwarded-proto": "https"})
    print("header ignored:", behind_proxy.content)
with override_settings(**{**HARDENED, "SECURE_SSL_REDIRECT": False, "SECURE_PROXY_SSL_HEADER": ("HTTP_X_FORWARDED_PROTO", "https")}):
    print("header trusted:", Client().get("/secure/", headers={"x-forwarded-proto": "https"}).content)
```

### SQL injection: the boundary of the ORM

The ORM and `raw()` with parameters send values separately from the SQL text. Building the SQL with an f-string lets input change the query itself.

```python {cont=true}
from django.db import connection, models

class Note(models.Model):
    title = models.CharField(max_length=50)
    secret = models.BooleanField(default=False)

    class Meta:
        app_label = "notes"

with connection.schema_editor() as editor:
    editor.create_model(Note)
Note.objects.create(title="public")
Note.objects.create(title="private", secret=True)

attack = "x' OR '1'='1"
unsafe = list(Note.objects.raw(f"SELECT * FROM notes_note WHERE title = '{attack}'"))
safe = list(Note.objects.raw("SELECT * FROM notes_note WHERE title = %s", [attack]))
print("f-string:", len(unsafe), "rows | parameters:", len(safe), "rows | ORM:", Note.objects.filter(title=attack).count())
```

### XSS: escape output and pass data to JavaScript safely

Autoescaping covers HTML text. Data for a script needs `json_script`, which escapes characters that could close the script tag. Mark text as safe only when you built the markup.

```python {cont=true}
from django.utils.html import escape, json_script

payload = '</script><script>alert("x")</script>'
print(escape(payload))
print(json_script({"name": payload}, "page-data"))
```

### Open redirects

A login view that redirects to a `next` parameter can send users to a hostile site. `url_has_allowed_host_and_scheme` accepts only same-host and relative URLs.

```python {cont=true}
from django.utils.http import url_has_allowed_host_and_scheme

hosts = {"example.com"}
for target in ("/account/", "https://example.com/a", "https://evil.test/a", "//evil.test/a", "javascript:alert(1)"):
    print(f"{target:<26}{url_has_allowed_host_and_scheme(target, allowed_hosts=hosts, require_https=True)}")
```

```text {filename="Output"}
weak: ['security.W001', 'security.W002', 'security.W003', 'security.W009', 'security.W018', 'security.W020']
hardened: []
301 https://testserver/
Strict-Transport-Security: max-age=31536000; includeSubDomains; preload
X-Content-Type-Options: nosniff
Referrer-Policy: same-origin
Cross-Origin-Opener-Policy: same-origin
X-Frame-Options: DENY
Content-Security-Policy: default-src 'self'; script-src 'self' 'nonce-…'; frame-ancestors 'none'
nonce differs: True | in page: True
unknown host: 400
header ignored: b'False'
header trusted: b'True'
f-string: 2 rows | parameters: 0 rows | ORM: 0
&lt;/script&gt;&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;
<script id="page-data" type="application/json">{"name": "\u003C/script\u003E\u003Cscript\u003Ealert(\"x\")\u003C/script\u003E"}</script>
/account/                 True
https://example.com/a     True
https://evil.test/a       False
//evil.test/a             False
javascript:alert(1)       False
```

### Read the results

- The weak configuration produced six findings: no `SecurityMiddleware` (W001), no clickjacking (W002) or CSRF middleware (W003), a weak secret key (W009), `DEBUG` on (W018) and empty `ALLOWED_HOSTS` (W020). Checks for HSTS, SSL redirect and secure cookies only start once the matching middleware exists, so a clean first audit does not mean a finished one. With the hardened dictionary the audit returned an empty list.
- HTTP was redirected to HTTPS, and the HTTPS response carried HSTS, `nosniff`, a referrer policy, `same-origin` opener policy, `DENY` framing and a CSP whose nonce changed on every response.
- The unknown host got 400, thanks to `CommonMiddleware`, which validates the `Host` header. Django ignored `X-Forwarded-Proto` by default, so the view said `False`, and trusted it only when configured.
- The f-string query returned both rows, including the private one, while the parameterized query and the ORM returned none.
- The script payload was escaped, `json_script` turned `<` into `<`, and the redirect check accepted only the relative path and the same-host HTTPS URL.

{{< part "ops" "Hardening checklist for production" >}}

- **Run `check --deploy` in CI** with the production settings module, and fail the build on new warnings. Treat each id (`security.W004`, `W008`, `W012`, `W016`, `W018`, `W020`) as a ticket.
- **Roll out HSTS in steps.** Start with a short `SECURE_HSTS_SECONDS` (such as 300), watch for mixed content and subdomains without HTTPS, increase to a year, and add `PRELOAD` only when you are ready for the browser preload list, which is hard to leave.
- **Roll out CSP in report-only mode first.** `SECURE_CSP_REPORT_ONLY` sends reports and does not block. Fix inline scripts and third-party sources, then enforce. Use nonces instead of `'unsafe-inline'`.
- **Keep secrets out of the repository.** Read `SECRET_KEY`, database passwords and API keys from the environment or a secret manager, rotate them, and use `SECRET_KEY_FALLBACKS` during a key rotation.
- **Treat `raw()`, `extra()`, `RawSQL` and `cursor.execute()` as review triggers.** Check that user input is passed as parameters, and that identifiers (table or column names) come from a fixed allow-list, because parameters cannot replace identifiers.
- **Search for `|safe`, `mark_safe`, `format_html` misuse and `autoescape off`** in code review. Sanitize user-supplied HTML with a maintained library before storing it.
- **Lock down uploads and downloads.** Serve user files from a separate domain or storage with `Content-Disposition: attachment` where needed, validate content type and size, and never execute or include uploaded files.
- **Keep dependencies patched.** Subscribe to the Django security announcements and the `django-announce` list, pin versions, run `pip-audit` or a similar tool in CI, and upgrade within the supported series. Django publishes security fixes only for supported versions.
- **Limit what errors reveal.** Use a custom 500 page, send exceptions to a tracker such as Sentry, and set `ADMINS` or an alerting integration. Never expose `DEBUG` pages or `/admin/` publicly without extra protection.
- **Add rate limits and monitoring at the edge.** A WAF or reverse proxy rule set reduces noise, but the application must be safe without it.

| Symptom | Likely cause | First action |
|---|---|---|
| Endless redirects after enabling `SECURE_SSL_REDIRECT` | Proxy terminates TLS and Django sees HTTP | Set `SECURE_PROXY_SSL_HEADER` (and make the proxy set it), or exempt the health check path |
| Pages broken after enabling CSP | Inline scripts and styles, third-party hosts | Use report-only mode, add nonces, allow the specific sources |
| 400 `Invalid HTTP_HOST header` | Missing host in `ALLOWED_HOSTS` or a health checker with an IP host | Add the host, or give the checker a proper `Host` header |
| Password-reset emails link to the wrong domain | Host header trusted, or the `Sites` domain is wrong | Restrict `ALLOWED_HOSTS` and set the domain explicitly |

{{< part "impact" "What you can do now" >}}

- Audit a Django deployment with `check --deploy` and fix what it finds.
- Configure HTTPS, HSTS, cookies, security headers and a Content Security Policy.
- Explain where the ORM, templates and redirects stop being safe, and write the safe version.
- Handle `Host` and `X-Forwarded-*` headers correctly behind a proxy.

{{< callout type="exercise" title="Exercise: Safe next redirect" >}}
Write a view `after_login(request)` that reads `next` from the query string and redirects there only if `url_has_allowed_host_and_scheme` approves it (allowed host `testserver`, HTTPS not required), and otherwise redirects to `/home/`. Check with the test client: `/after/?next=/account/` redirects to `/account/`, `/after/?next=https://evil.test/` redirects to `/home/`, and a missing `next` redirects to `/home/`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import django
from django.conf import settings

settings.configure(SECRET_KEY="demo", ALLOWED_HOSTS=["testserver"], ROOT_URLCONF=__name__)
django.setup()

from django.http import HttpResponseRedirect
from django.test import Client
from django.urls import path
from django.utils.http import url_has_allowed_host_and_scheme

def after_login(request):
    target = request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        target = "/home/"
    return HttpResponseRedirect(target)

urlpatterns = [path("after/", after_login)]
client = Client()
assert client.get("/after/", {"next": "/account/"})["Location"] == "/account/"
assert client.get("/after/", {"next": "https://evil.test/"})["Location"] == "/home/"
assert client.get("/after/")["Location"] == "/home/"
```

</details>

{{< quiz id="dj33a" q="When is raw SQL with user input safe?" options="When the input is passed as parameters and not formatted into the string|When the string is built with an f-string and quotes are added|When DEBUG is False" answer="0" explain="Parameters travel separately from the SQL text, so input cannot change the query. String formatting lets input become part of the SQL." >}}

{{< quiz id="dj33b" q="When may you set SECURE_PROXY_SSL_HEADER?" options="Only if the proxy always overwrites the header|Always, it is harmless|Only in development" answer="0" explain="Any client can send X-Forwarded-Proto. If the proxy does not replace it, an attacker can make Django treat plain HTTP as HTTPS." >}}

**Further reading**

- [Django documentation: Security in Django](https://docs.djangoproject.com/en/stable/topics/security/), [Deployment checklist](https://docs.djangoproject.com/en/stable/howto/deployment/checklist/) and [Content Security Policy](https://docs.djangoproject.com/en/stable/ref/csp/)
- [Django security releases and policy](https://docs.djangoproject.com/en/stable/internals/security/)
- [OWASP Top 10](https://owasp.org/www-project-top-ten/) and the [OWASP Cheat Sheet Series](https://cheatsheetseries.owasp.org/)
- [MDN: HTTP security headers and CSP](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CSP)
- Dafydd Stuttard and Marcus Pinto, *The Web Application Hacker's Handbook*, 2nd edition (Wiley, 2011).
- Adam Shostack, *Threat Modeling: Designing for Security* (Wiley, 2014).
