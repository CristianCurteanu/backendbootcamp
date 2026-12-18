---
title: "Permissions, Throttling and Pagination"
linkTitle: "Permissions, Throttling and Pagination"
description: "Protect and shape a DRF API: API key authentication, object permissions, rate limits with Retry-After, and the trade-offs of page, offset and cursor pagination."
weight: 3
---

{{< part "concept" "Three questions every list endpoint must answer" >}}

Any API that is open to the internet has to answer three questions before it can be trusted with real traffic: **who is calling, what may they do, and how much may they do?** And any endpoint that returns a collection has a fourth one: **how much do we return at once?** DRF has a class-based answer for each.

**Authentication classes** turn a request into a user. DRF tries them in order: `SessionAuthentication` for browsers (it enforces CSRF), `TokenAuthentication`, third-party JWT packages, or your own class with an `authenticate()` method that returns `(user, credentials)`, `None` (not my scheme, try the next) or raises `AuthenticationFailed`. The first class's `authenticate_header()` decides whether failures answer **401** with `WWW-Authenticate` (token schemes) or **403** (session scheme).

**Permission classes** decide on access, in two steps: `has_permission(request, view)` runs before the view and answers "may this caller use this endpoint?", and `has_object_permission(request, view, obj)` runs inside `get_object()` and answers "may they touch this row?" Classes compose with `&`, `|` and `~`. Remember the lesson from the previous module: scoping in `get_queryset()` hides rows, while object permissions explain a refusal (403) for rows the caller is allowed to know about.

**Throttling** limits request rates per user, per IP or per scope, to protect capacity and slow down abuse (credential stuffing, scraping). DRF keeps counters in the Django cache and answers **429 Too Many Requests** with a `Retry-After` header. The counters live in your cache backend, so with several processes you need a shared one (Redis), or each process gets its own allowance.

**Pagination** bounds the size of a response, and the choice has consequences:

- **Page number** (`?page=3`) is simple and gives a total count, but the `COUNT(*)` can be expensive and rows shift between requests.
- **Limit and offset** (`?limit=20&offset=40`) is flexible, but `OFFSET n` makes the database walk past n rows, so deep pages get slower, and rows can be duplicated or skipped when data is inserted.
- **Cursor** pagination (`?cursor=...`) continues after the last row seen, using an indexed ordering. It stays fast at any depth and stable under inserts, at the cost of no random access and no total count.

```mermaid
flowchart LR
  R["Request"] --> AU["Authentication: who?"] --> PM["Permission: may they?"] --> TH["Throttle: how often?"] --> V["View: object permission"] --> PG["Pagination: how much?"] --> RS["Response"]
```

{{< part "code" "Keys, limits and pages" >}}

### The project

The API has items owned by users, an API key model (only the hash of the key is stored), and a custom authentication class. Three list endpoints use the three pagination styles, and a ping endpoint has a scoped rate limit of 3 requests per minute.

```python {output=auto}
import os
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "catalog" / "migrations").mkdir(parents=True)
for name in ("catalog/__init__.py", "catalog/migrations/__init__.py"):
    (project / name).write_text("")

def write(name, source):
    (project / name).write_text(textwrap.dedent(source))

write("settings.py", """
    SECRET_KEY = "demo"
    USE_TZ = True
    ALLOWED_HOSTS = ["testserver"]
    ROOT_URLCONF = "urls"
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "rest_framework", "catalog"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    REST_FRAMEWORK = {
        "DEFAULT_AUTHENTICATION_CLASSES": ["catalog.auth.ApiKeyAuthentication"],
        "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
        "DEFAULT_THROTTLE_RATES": {"burst": "3/min"},
    }
""")
write("catalog/models.py", """
    from django.conf import settings
    from django.db import models

    class Item(models.Model):
        owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
        title = models.CharField(max_length=80)

    class ApiKey(models.Model):
        user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
        key_hash = models.CharField(max_length=64, unique=True)       # only the hash is stored
        revoked = models.BooleanField(default=False)
""")
write("catalog/auth.py", """
    import hashlib

    from rest_framework.authentication import BaseAuthentication, get_authorization_header
    from rest_framework.exceptions import AuthenticationFailed
    from catalog.models import ApiKey

    class ApiKeyAuthentication(BaseAuthentication):
        keyword = b"api-key"

        def authenticate(self, request):
            parts = get_authorization_header(request).split()
            if not parts or parts[0].lower() != self.keyword:
                return None                                       # not our scheme: let the next class try
            if len(parts) != 2:
                raise AuthenticationFailed("Invalid Api-Key header.")
            digest = hashlib.sha256(parts[1]).hexdigest()
            try:
                key = ApiKey.objects.select_related("user").get(key_hash=digest, revoked=False)
            except ApiKey.DoesNotExist:
                raise AuthenticationFailed("Invalid API key.")
            return key.user, key

        def authenticate_header(self, request):
            return "Api-Key"                                      # makes failures answer 401 with WWW-Authenticate
""")
write("catalog/views.py", """
    from rest_framework import permissions, serializers, viewsets
    from rest_framework.pagination import CursorPagination, LimitOffsetPagination, PageNumberPagination
    from rest_framework.response import Response
    from rest_framework.throttling import ScopedRateThrottle
    from rest_framework.views import APIView
    from catalog.models import Item

    class ItemSerializer(serializers.ModelSerializer):
        class Meta:
            model = Item
            fields = ["id", "title"]

    class IsOwnerOrReadOnly(permissions.BasePermission):
        def has_object_permission(self, request, view, obj):
            return request.method in permissions.SAFE_METHODS or obj.owner_id == request.user.pk

    class ItemViewSet(viewsets.ModelViewSet):
        queryset = Item.objects.order_by("-id")
        serializer_class = ItemSerializer
        permission_classes = [permissions.IsAuthenticated & IsOwnerOrReadOnly]
        pagination_class = type("Pages", (PageNumberPagination,), {"page_size": 10, "max_page_size": 50, "page_size_query_param": "size"})

        def perform_create(self, serializer):
            serializer.save(owner=self.request.user)

    class OffsetItems(viewsets.ReadOnlyModelViewSet):
        queryset = Item.objects.order_by("-id")
        serializer_class = ItemSerializer
        pagination_class = type("Offset", (LimitOffsetPagination,), {"default_limit": 5, "max_limit": 100})

    class CursorItems(viewsets.ReadOnlyModelViewSet):
        queryset = Item.objects.all()
        serializer_class = ItemSerializer
        pagination_class = type("Cursor", (CursorPagination,), {"page_size": 5, "ordering": "-id"})

    class Ping(APIView):
        throttle_classes = [ScopedRateThrottle]
        throttle_scope = "burst"

        def get(self, request):
            return Response({"pong": True})
""")
write("urls.py", """
    from django.urls import include, path
    from rest_framework.routers import SimpleRouter
    from catalog import views

    router = SimpleRouter()
    router.register("items", views.ItemViewSet, basename="item")
    router.register("offset", views.OffsetItems, basename="offset")
    router.register("cursor", views.CursorItems, basename="cursor")
    urlpatterns = [path("api/", include(router.urls)), path("api/ping/", views.Ping.as_view())]
""")

sys.path.insert(0, str(project))
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
import django
django.setup()
from django.core.management import call_command
call_command("makemigrations", "catalog", verbosity=0)
call_command("migrate", verbosity=0)

import hashlib
import secrets
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from catalog.models import ApiKey, Item

User = get_user_model()
alice, bob = User.objects.create_user("alice", password="x"), User.objects.create_user("bob", password="x")

def issue_key(user):
    raw = secrets.token_urlsafe(32)                               # shown to the user once
    ApiKey.objects.create(user=user, key_hash=hashlib.sha256(raw.encode()).hexdigest())
    return raw

alice_key, bob_key = issue_key(alice), issue_key(bob)
print(len(alice_key) > 40, ApiKey.objects.count(), alice_key not in ApiKey.objects.first().key_hash)
```

### Authenticate with an API key

A missing or wrong key is refused with 401 and a `WWW-Authenticate` header that names the scheme. With a valid key the user is known, and the key can be revoked in the database.

```python {cont=true}
client = APIClient()
none = client.get("/api/items/")
print(none.status_code, none["WWW-Authenticate"])
print(client.get("/api/items/", HTTP_AUTHORIZATION="Api-Key wrong").json())
good = client.get("/api/items/", HTTP_AUTHORIZATION=f"Api-Key {alice_key}")
print(good.status_code, good.json()["count"])
ApiKey.objects.filter(user=bob).update(revoked=True)
print("revoked:", client.get("/api/items/", HTTP_AUTHORIZATION=f"Api-Key {bob_key}").status_code)
ApiKey.objects.filter(user=bob).update(revoked=False)
```

### Object permissions

Anyone authenticated may read any item, and only the owner may change it. The permission classes are combined with `&`. Bob gets 403, because the item exists and he is allowed to know about it.

```python {cont=true}
def call(method, url, key, **kwargs):
    return getattr(client, method)(url, HTTP_AUTHORIZATION=f"Api-Key {key}", **kwargs)

created = call("post", "/api/items/", alice_key, data={"title": "Alice's item"}, format="json")
print(created.status_code, created.json())
pk = created.json()["id"]
print("bob reads:", call("get", f"/api/items/{pk}/", bob_key).status_code)
print("bob edits:", call("patch", f"/api/items/{pk}/", bob_key, data={"title": "x"}, format="json").status_code)
print("alice edits:", call("patch", f"/api/items/{pk}/", alice_key, data={"title": "Renamed"}, format="json").json())
```

### Rate limits with a controlled clock

The throttle reads a timer, which the example replaces with a variable, so the demonstration needs no sleeping. The fourth request in a minute gets 429 with `Retry-After`, another user has their own allowance, and a minute later the counter is free again.

```python {cont=true}
from django.core.cache import cache
from rest_framework.throttling import SimpleRateThrottle

clock = [1000.0]
SimpleRateThrottle.timer = staticmethod(lambda: clock[0])
cache.clear()

statuses = [call("get", "/api/ping/", alice_key).status_code for _ in range(4)]
blocked = call("get", "/api/ping/", alice_key)
print(statuses, blocked.status_code, blocked["Retry-After"], blocked.json())
print("bob has his own bucket:", call("get", "/api/ping/", bob_key).status_code)
clock[0] += 61
print("after a minute:", call("get", "/api/ping/", alice_key).status_code)
```

### Pagination: page number

The default page style returns a count and links. Clients can ask for a size, up to a maximum, so a request for 500 is capped at 50 (all 25 items fit here).

```python {cont=true}
Item.objects.all().delete()
Item.objects.bulk_create([Item(owner=alice, title=f"Item {i}") for i in range(1, 26)])
first = call("get", "/api/items/", alice_key).json()
print(first["count"], len(first["results"]), first["next"].split("?")[-1], first["previous"])
print(len(call("get", "/api/items/?size=500", alice_key).json()["results"]))
```

### Offset versus cursor when data changes

Both styles read the first page of 5. Then a new item is inserted at the top, and the second page is read. The offset page repeats a row that moved down, while the cursor continues after the last row it returned.

```python {cont=true}
offset_page1 = [r["title"] for r in call("get", "/api/offset/?limit=5", alice_key).json()["results"]]
cursor_first = call("get", "/api/cursor/", alice_key).json()
cursor_page1 = [r["title"] for r in cursor_first["results"]]

Item.objects.create(owner=alice, title="Item 26 (new)")

offset_page2 = [r["title"] for r in call("get", "/api/offset/?limit=5&offset=5", alice_key).json()["results"]]
cursor_page2 = [r["title"] for r in call("get", cursor_first["next"], alice_key).json()["results"]]
print(offset_page1, offset_page2)
print(cursor_page1, cursor_page2)
print("offset repeats:", set(offset_page1) & set(offset_page2), "| cursor repeats:", set(cursor_page1) & set(cursor_page2))
print("cursor has count:", "count" in cursor_first)
```

```text {filename="Output"}
True 2 True
401 Api-Key
{'detail': 'Invalid API key.'}
200 0
revoked: 401
201 {'id': 1, 'title': "Alice's item"}
bob reads: 200
bob edits: 403
alice edits: {'id': 1, 'title': 'Renamed'}
[200, 200, 200, 429] 429 60 {'detail': 'Request was throttled. Expected available in 60 seconds.'}
bob has his own bucket: 200
after a minute: 200
25 10 page=2 None
25
['Item 25', 'Item 24', 'Item 23', 'Item 22', 'Item 21'] ['Item 21', 'Item 20', 'Item 19', 'Item 18', 'Item 17']
['Item 25', 'Item 24', 'Item 23', 'Item 22', 'Item 21'] ['Item 20', 'Item 19', 'Item 18', 'Item 17', 'Item 16']
offset repeats: {'Item 21'} | cursor repeats: set()
cursor has count: False
```

### Read the results

- The key was never stored in clear text: only the SHA-256 digest is in the table. A missing key returned 401 with `WWW-Authenticate: Api-Key`, a wrong key was explained, and a revoked key stopped working.
- Reading was open to any authenticated user, but only the owner could change the item. Bob got 403 for editing and 200 for reading.
- The throttle allowed three requests, answered the fourth with 429 and a `Retry-After` of 60 seconds, kept a separate bucket for Bob, and recovered after a minute.
- The page-number endpoint returned the total count, 10 results, a `next` link and capped the requested size at 50.
- After an insert, the offset pages repeated `Item 21`, and the cursor pages did not. The cursor response has no total count.

{{< part "ops" "Protecting and scaling the API" >}}

- **Hash API keys and show them once.** Store a digest (SHA-256 is enough for high-entropy random keys, a slow hash is for passwords), store a short prefix to help users identify keys, support rotation and revocation, and log the key id, not the key.
- **Prefer short-lived tokens for user sessions.** JWT access tokens with refresh tokens, or opaque tokens, with rotation and revocation lists. A leaked long-lived key is a long-lived breach.
- **Set a safe default and open exceptions.** Use `IsAuthenticated` globally and mark public endpoints with `AllowAny` explicitly, so a forgotten setting fails closed.
- **Throttle at more than one layer.** DRF throttles protect the application, and your proxy or gateway protects the network. Use a shared cache (Redis) for DRF counters, remember that `X-Forwarded-For` must come from a trusted proxy (`NUM_PROXIES`) or clients can spoof their identity, and throttle sensitive endpoints (login, password reset, signup) more strictly.
- **Return useful 429s.** Always include `Retry-After`, and document the limits. Clients should back off with jitter.
- **Choose the pagination style on purpose.** Use cursor pagination for feeds and large tables, page numbers where users jump to pages and tables are small, and avoid exposing `COUNT(*)` for huge tables. Always cap `page_size`/`limit`, and make sure the ordering is deterministic (add `id` as a tie-breaker) and indexed.
- **Index the pagination ordering.** Cursor pagination needs an index on the ordering field, otherwise each page sorts the table. Check with `EXPLAIN`.
- **Test the negative paths.** Missing credentials, a revoked key, another user's object and the first request over the limit are the cases that break in production.

| Symptom | Likely cause | First action |
|---|---|---|
| 403 for anonymous users where 401 is expected | The first authentication class has no `authenticate_header` | Return a scheme name from `authenticate_header()` |
| Throttle does not limit with several workers | Each process has its own local-memory cache | Use a shared cache backend such as Redis |
| Everyone shares one limit behind the proxy | Client address is the proxy's | Configure `NUM_PROXIES` and trusted proxy headers correctly |
| Deep pages are slow, rows repeat between pages | Offset pagination on a growing table | Cursor pagination on an indexed ordering |

{{< part "impact" "What you can do now" >}}

- Write an authentication class, compose permission classes, and combine `has_permission` with `has_object_permission`.
- Rate limit with scopes, shared counters and `Retry-After`, and test limits with a controlled clock.
- Compare page, offset and cursor pagination, and choose one for a feed or a table.
- Store API keys safely and support rotation and revocation.

{{< callout type="exercise" title="Exercise: Per-user rate limit with an upgrade" >}}
Write a throttle class `TieredThrottle` (a `SimpleRateThrottle` subclass with scope `tiered`) that gives staff users 10 requests per minute and everyone else 2 requests per minute, using the user id as the cache key. Use a controlled clock as in the example. Check that a normal user gets 429 on the third request, a staff user gets 429 only on the eleventh, and the staff limit does not change the normal user's limit.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import django
from django.conf import settings

settings.configure(SECRET_KEY="demo", ROOT_URLCONF=__name__, ALLOWED_HOSTS=["testserver"],
                   INSTALLED_APPS=["django.contrib.contenttypes", "django.contrib.auth", "rest_framework"],
                   DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
                   CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
                   REST_FRAMEWORK={"DEFAULT_AUTHENTICATION_CLASSES": [], "DEFAULT_PERMISSION_CLASSES": [],
                                   "DEFAULT_THROTTLE_RATES": {"tiered": "2/min"}})
django.setup()

from django.urls import path
from rest_framework.response import Response
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

class TieredThrottle(SimpleRateThrottle):
    scope = "tiered"

    def get_rate(self):
        return "2/min"                                     # the default, used when the throttle is created

    def allow_request(self, request, view):
        rate = "10/min" if request.user.is_staff else "2/min"
        self.num_requests, self.duration = self.parse_rate(rate)       # choose the limit per request
        return super().allow_request(request, view)

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": f"user-{request.user.pk}"}

class Hello(APIView):
    throttle_classes = [TieredThrottle]

    def get(self, request):
        return Response({"hello": True})

urlpatterns = [path("hello/", Hello.as_view())]
clock = [0.0]
SimpleRateThrottle.timer = staticmethod(lambda: clock[0])

class FakeUser:
    is_authenticated = True
    def __init__(self, pk, is_staff):
        self.pk, self.is_staff = pk, is_staff

def statuses(user, count):
    api = APIClient()
    api.force_authenticate(user)
    return [api.get("/hello/").status_code for _ in range(count)]

assert statuses(FakeUser(1, False), 3) == [200, 200, 429]
codes = statuses(FakeUser(2, True), 11)
assert codes[:10] == [200] * 10 and codes[10] == 429
assert statuses(FakeUser(1, False), 1) == [429]
```

</details>

{{< quiz id="dj43a" q="Why does cursor pagination avoid duplicate rows when new data is inserted?" options="It continues after the last row seen, not after a numeric offset|It caches all pages|It sorts by random order" answer="0" explain="A cursor encodes the position of the last returned row in the ordering, so inserts before it do not shift the next page." >}}

{{< quiz id="dj43b" q="What must be true for DRF throttling to work across several server processes?" options="The throttle counters live in a shared cache such as Redis|Each process has its own local-memory cache|Throttling is disabled in production" answer="0" explain="DRF stores counters in the Django cache. With a per-process cache, each process counts separately and the limit is multiplied." >}}

**Further reading**

- [Django REST framework: Authentication](https://www.django-rest-framework.org/api-guide/authentication/), [Permissions](https://www.django-rest-framework.org/api-guide/permissions/), [Throttling](https://www.django-rest-framework.org/api-guide/throttling/) and [Pagination](https://www.django-rest-framework.org/api-guide/pagination/)
- [RFC 6585: Additional HTTP Status Codes (429)](https://www.rfc-editor.org/rfc/rfc6585) and [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110) for `Retry-After`.
- [OWASP API Security Top 10](https://owasp.org/API-Security/)
- Markus Winand, [We need tool support for keyset pagination](https://use-the-index-luke.com/no-offset), on why offset is slow.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017).
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021).
