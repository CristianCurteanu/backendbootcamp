---
title: "The Request Lifecycle"
linkTitle: "The Request Lifecycle"
description: "Follow a request through Django: WSGI and ASGI entry points, the middleware onion, URL resolution, views, exceptions, and RequestFactory versus Client."
weight: 1
---

{{< part "concept" "What happens between the socket and your view" >}}

Django is a framework that turns an HTTP request into an `HttpRequest` object, passes it through a fixed pipeline, and turns the result back into an `HttpResponse`. Knowing the pipeline is what lets you debug a surprising 404, place a piece of logic in the right layer, and understand why a bug in one middleware affects every route.

The pipeline has these stages:

1. **The server** (Gunicorn or uWSGI for WSGI, Uvicorn or Daphne for ASGI) accepts the connection and calls your application object, which Django exposes in `wsgi.py` and `asgi.py`. WSGI handles one request per call, synchronously. ASGI supports async views, WebSockets and long-lived connections.
2. **The handler** (`WSGIHandler` or `ASGIHandler`) builds an `HttpRequest` and loads the **middleware chain** once at startup.
3. **Middleware** wraps the view like the layers of an onion. A request goes in through the first listed middleware to the last, and the response comes back out in reverse order. A middleware can also short-circuit by returning a response without calling the next layer.
4. **URL resolution** matches the path against `ROOT_URLCONF` and finds a view and its keyword arguments. No match raises `Resolver404`.
5. **The view** runs, with optional hooks around it: `process_view` before and `process_exception` and `process_template_response` after.
6. **Exceptions** raised by a view are converted into responses: `Http404` into a 404 page, `PermissionDenied` into 403, `SuspiciousOperation` into 400, and any other exception into a 500 (after being logged to the `django.request` logger).

Two ideas to keep in mind. First, **everything is a function from request to response**, and middleware, decorators and views compose because of that. Second, **database connections are tied to the request**: Django opens a connection lazily and closes (or returns to the pool) when the request finishes, so work that outlives the request needs its own plan.

```mermaid
flowchart LR
  S["Server: WSGI or ASGI"] --> H["Handler builds HttpRequest"] --> M1["Middleware 1"] --> M2["Middleware 2"] --> U["URL resolver"] --> V["View"]
  V --> M2b["Middleware 2 (response)"] --> M1b["Middleware 1 (response)"] --> S2["Response to server"]
```

{{< part "code" "Tracing a request through the stack" >}}

### Configure Django in a script

A script can configure settings in code, call `django.setup()`, and use the real machinery. `ROOT_URLCONF=__name__` makes this file act as the URL configuration, and the middleware are named by import path.

```python {output=auto}
import django
from django.conf import settings

settings.configure(
    DEBUG=False,
    SECRET_KEY="demo-only",
    ALLOWED_HOSTS=["testserver"],
    ROOT_URLCONF=__name__,
    MIDDLEWARE=["__main__.Outer", "__main__.Inner"],
    USE_TZ=True,
)
django.setup()

from django.http import HttpResponse, JsonResponse
from django.urls import path

calls: list[str] = []

class Outer:
    def __init__(self, get_response):
        self.get_response = get_response            # called once, when the chain is built

    def __call__(self, request):
        calls.append("Outer: before view")
        response = self.get_response(request)
        calls.append("Outer: after view")
        response["X-Outer"] = "1"
        return response

class Inner:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        calls.append("Inner: before view")
        response = self.get_response(request)
        calls.append("Inner: after view")
        return response

    json_errors = False                            # switched on later in the lesson

    def process_view(self, request, view_func, view_args, view_kwargs):
        calls.append(f"Inner: process_view {view_func.__name__} {view_kwargs}")

    def process_exception(self, request, exception):
        if self.json_errors:                       # returning None lets Django handle the error as usual
            return JsonResponse({"error": type(exception).__name__}, status=500)

def archive(request, year):
    calls.append("view")
    return JsonResponse({"year": year, "method": request.method})

urlpatterns = [path("articles/<int:year>/", archive, name="archive")]
```

### Send a request and read the order

The test `Client` runs the whole stack in the same process.

```python {cont=true}
from django.test import Client

client = Client()
response = client.get("/articles/2024/")
print(response.status_code, response.json(), response["X-Outer"])
print("\n".join(calls))
```

### Resolve and reverse URLs

`resolve()` is what the handler does with the path. `reverse()` goes the other way, so templates and code never hard-code paths.

```python {cont=true}
from django.urls import resolve, reverse
from django.urls.exceptions import Resolver404

match = resolve("/articles/2024/")
print(match.func.__name__, match.kwargs, match.url_name, match.route)
print(reverse("archive", kwargs={"year": 1999}))
try:
    resolve("/articles/last-year/")           # <int:year> does not match text
except Resolver404:
    print("Resolver404")
```

### Exceptions become responses

A view can raise `Http404` or `PermissionDenied`, and Django picks the response. An unexpected exception becomes a 500. The `process_exception` hook can turn it into a custom response before the default handling. Hooks are discovered when the middleware chain is built, on the first request, so the class defines `process_exception` from the start and a flag switches it on.

```python {cont=true}
from django.core.exceptions import PermissionDenied
from django.http import Http404

def boom(request, kind):
    if kind == "missing":
        raise Http404("no such thing")
    if kind == "forbidden":
        raise PermissionDenied
    raise ValueError("unexpected")

urlpatterns.append(path("boom/<str:kind>/", boom))

safe = Client(raise_request_exception=False)       # return the 500 instead of re-raising in tests
for kind in ("missing", "forbidden", "bug"):
    print(kind, safe.get(f"/boom/{kind}/").status_code)

Inner.json_errors = True
print(safe.get("/boom/bug/").json(), safe.get("/boom/missing/").status_code)
```

### A request without the stack: RequestFactory

`RequestFactory` builds a request object only. Calling the view with it skips middleware and URL routing, which makes it good for unit tests of one view, and the wrong tool for testing behavior that middleware adds.

```python {cont=true}
from django.test import RequestFactory

calls.clear()
request = RequestFactory().get("/anything/", {"q": "django", "tag": ["a", "b"]}, headers={"X-Trace": "t1"})
response = archive(request, year=2020)
print(response.status_code, calls)
print(request.method, request.path, request.GET["q"], request.GET.getlist("tag"), request.headers["x-trace"])
```

### The WSGI entry point is a plain callable

A WSGI server calls `application(environ, start_response)`. Django's handler is exactly that, so you can call it by hand with a test environ.

```python {cont=true}
from wsgiref.util import setup_testing_defaults
from django.core.handlers.wsgi import WSGIHandler

application = WSGIHandler()
environ = {"PATH_INFO": "/articles/2030/", "REQUEST_METHOD": "GET", "HTTP_HOST": "testserver"}
setup_testing_defaults(environ)
captured = {}

def start_response(status, headers, exc_info=None):
    captured["status"] = status

body = b"".join(application(environ, start_response))
print(captured["status"], body)
```

```text {filename="Output"}
200 {'year': 2024, 'method': 'GET'} 1
Outer: before view
Inner: before view
Inner: process_view archive {'year': 2024}
view
Inner: after view
Outer: after view
archive {'year': 2024} archive articles/<int:year>/
/articles/1999/
Resolver404
missing 404
forbidden 403
bug 500
{'error': 'ValueError'} 500
200 ['view']
GET /anything/ django ['a', 'b'] t1
200 OK b'{"year": 2030, "method": "GET"}'
```

### Read the results

- The order was `Outer` before, `Inner` before, `process_view` (with the resolved keyword arguments), the view, `Inner` after, `Outer` after. The response header set on the way out was visible to the client.
- `resolve()` returned the view, its arguments and the route name, and a path that does not match `<int:year>` raised `Resolver404`.
- `Http404` gave 404, `PermissionDenied` gave 403 and an unexpected `ValueError` gave 500, until `process_exception` turned it into a JSON body. The hook also received the `Http404`, which became a 500 as well: `process_exception` sees every exception from the view, so a real hook must check the exception type and return `None` for the ones Django should handle.
- `RequestFactory` called the view without any middleware, so `calls` only shows `view`.
- The raw WSGI call returned a status line and bytes, which is all a server needs.

{{< part "ops" "Debugging the pipeline" >}}

- **Mind the middleware order.** `SecurityMiddleware` goes first, `SessionMiddleware` before `AuthenticationMiddleware` (which needs `request.session`), and `CommonMiddleware` and `CsrfViewMiddleware` before the view. Putting your own middleware above the session middleware means it cannot use `request.user`.
- **Keep middleware cheap.** It runs on every request, including static files in development and health checks. Avoid database queries in middleware unless you must, and prefer to start them lazily.
- **Do not catch exceptions broadly in middleware.** Let the handler convert them, and use `process_exception` or a logging handler so errors still reach your monitoring.
- **Set `ALLOWED_HOSTS` and a real `SECRET_KEY`.** A request with an unknown `Host` header is rejected with 400 (`DisallowedHost`). In production this is the common first error behind a new load balancer or domain.
- **Know WSGI from ASGI.** A sync view under ASGI runs in a thread pool, and an async view under WSGI runs in an event loop created for the call. Both work, but mixing them costs performance. Choose the server that matches your views.
- **Use the right test tool.** `Client` for behavior across the stack (middleware, URLs, redirects), `RequestFactory` for a single view, and `reverse()` for URLs in both.
- **Log the `django.request` and `django.security` loggers** at `WARNING` or above, and send them to your log pipeline, so 5xx and suspicious requests are visible.
- **Reading the URL matches.** For a surprising 404, run `python manage.py shell` and call `resolve("/path/")`, and check `APPEND_SLASH` and the order of patterns, because the first match wins.

| Symptom | Likely cause | First action |
|---|---|---|
| 400 `Invalid HTTP_HOST header` | Host not in `ALLOWED_HOSTS` | Add the real host, or fix the proxy `Host` header |
| `request.user` is missing in middleware | Middleware ordered before authentication | Move it after `AuthenticationMiddleware` |
| 404 for a route that exists | Another pattern matched first, or a missing slash | `resolve()` the path, check pattern order and `APPEND_SLASH` |
| A view test passes, the real request fails | Test used `RequestFactory` and skipped middleware | Add a `Client` test for the full stack |

{{< part "impact" "What you can do now" >}}

- Describe the path of a request through the handler, middleware, resolver and view, and the way back.
- Place logic in the right layer: middleware, view, decorator or model.
- Use `resolve()` and `reverse()` to debug and to avoid hard-coded paths.
- Choose between `Client` and `RequestFactory`, and call a WSGI application directly.

{{< callout type="exercise" title="Exercise: A middleware that requires a header" >}}
Write a middleware class `RequireApiKey` that returns a JSON response `{"error": "missing api key"}` with status 401 when the request has no `X-Api-Key` header, and otherwise passes the request on and adds the header `X-Checked: yes` to the response. Add one view at `/ping/` returning `{"ok": true}`. Check with `Client` that a request without the header gets 401 and the view is not run, and that a request with the header gets 200 and the `X-Checked` header.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import django
from django.conf import settings

settings.configure(SECRET_KEY="demo", ALLOWED_HOSTS=["testserver"], ROOT_URLCONF=__name__,
                   MIDDLEWARE=["__main__.RequireApiKey"])
django.setup()

from django.http import JsonResponse
from django.test import Client
from django.urls import path

ran = []

class RequireApiKey:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if "X-Api-Key" not in request.headers:
            return JsonResponse({"error": "missing api key"}, status=401)
        response = self.get_response(request)
        response["X-Checked"] = "yes"
        return response

def ping(request):
    ran.append(True)
    return JsonResponse({"ok": True})

urlpatterns = [path("ping/", ping)]
client = Client()
denied = client.get("/ping/")
assert denied.status_code == 401 and denied.json() == {"error": "missing api key"} and ran == []
allowed = client.get("/ping/", headers={"X-Api-Key": "k"})
assert allowed.status_code == 200 and allowed["X-Checked"] == "yes" and ran == [True]
```

</details>

{{< quiz id="dj11a" q="In what order do middleware see the response?" options="In reverse order of the MIDDLEWARE list|In the same order as the list|Alphabetically by class name" answer="0" explain="Middleware form an onion: requests travel from the first to the last, and responses travel back from the last to the first." >}}

{{< quiz id="dj11b" q="Which tool skips middleware and URL routing?" options="RequestFactory with a direct view call|Client|reverse()" answer="0" explain="RequestFactory only builds the request. Calling the view with it bypasses middleware and resolution, while Client runs the full stack." >}}

**Further reading**

- [Django documentation: How Django processes a request](https://docs.djangoproject.com/en/stable/topics/http/urls/#how-django-processes-a-request) and [Middleware](https://docs.djangoproject.com/en/stable/topics/http/middleware/)
- [Django documentation: Deploying with WSGI and ASGI](https://docs.djangoproject.com/en/stable/howto/deployment/)
- [PEP 3333: WSGI](https://peps.python.org/pep-3333/) and the [ASGI specification](https://asgi.readthedocs.io/en/latest/)
- Antonio Melé, *Django 5 By Example* (Packt, 2024).
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021).
