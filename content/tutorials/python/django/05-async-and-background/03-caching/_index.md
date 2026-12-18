---
title: "Caching"
linkTitle: "Caching"
description: "Cache with cache-aside, invalidate with TTLs, versions and commits, stop stampedes with a lock, avoid leaking private pages, and use HTTP caching and ETags."
weight: 3
---

{{< part "concept" "A cache trades freshness for speed, and you choose the exchange rate" >}}

A cache stores the result of expensive work so that the next request can skip it. The result is fast pages and a database that survives traffic spikes. The price is that data can be **stale**, and that **invalidation**, deciding when a cached value is no longer valid, is a source of subtle bugs. Phil Karlton's joke, that there are only two hard things in computer science (cache invalidation and naming things), is a joke because it is true.

Django's cache framework has several layers, which can be combined:

- **The low-level API** (`cache.get`, `cache.set`, `cache.add`, `cache.get_or_set`, `cache.incr`, `cache.delete`) gives you full control. The usual pattern is **cache-aside**: check the cache, on a miss compute the value and store it with a **TTL** (time to live), and delete or update the key when the underlying data changes.
- **Per-view and template-fragment caching** (`cache_page`, `{% cache 300 name %}`) caches whole responses or pieces of pages.
- **HTTP caching** moves caching to browsers, CDNs and proxies with `Cache-Control`, `Vary`, `ETag` and `Last-Modified` headers. A conditional request (`If-None-Match`) lets the server answer `304 Not Modified` without a body.

Backends decide where the data lives. `LocMemCache` is per process (good for tests and single-process tools, wrong for production because each worker has its own copy), while **Redis** (built in since Django 4.0) and Memcached are shared. The choice matters for correctness, not only speed: with a per-process cache, invalidating a key in one worker leaves stale copies in the others.

Three problems appear in every serious use:

1. **Invalidation.** Strategies, from simplest: a short TTL and accept staleness; delete the key after the write commits (`on_commit`); include a **version** in the key (`products:v7`) and bump the version to invalidate a whole group at once.
2. **Cache stampede** (thundering herd). When a popular key expires, many requests miss at the same moment and all recompute it, which is the very load the cache was protecting you from. Fix it with a **lock** (`cache.add` as a mutex so one request recomputes while others wait or serve the stale value), or by refreshing before expiry.
3. **Leaking private data.** A page cached without regard to the user can be served to someone else. Caches key on the URL and the headers listed in `Vary`. Responses that depend on the user need `Vary: Cookie` (or must not be shared: `Cache-Control: private`, or `no-store` for sensitive data).

```mermaid
flowchart LR
  R["Request"] --> C{"Cache hit?"}
  C -->|"yes"| H["Return cached value"]
  C -->|"no"| L{"Got the lock?"}
  L -->|"yes"| W["Compute, store with TTL, release"]
  L -->|"no"| S["Wait briefly or serve stale"]
  W --> H
  WR["Write transaction commits"] -->|"on_commit: delete key or bump version"| C
```

{{< part "code" "Cache-aside, stampedes and HTTP caching" >}}

### The cache API

A local-memory backend is enough to show the API, with a key prefix and a default timeout. `add` stores only if the key is missing, `incr` is atomic, and a `version` is part of the key.

```python {output=auto}
import django
from django.conf import settings

settings.configure(
    SECRET_KEY="demo", ALLOWED_HOSTS=["testserver"], ROOT_URLCONF=__name__,
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "KEY_PREFIX": "shop", "TIMEOUT": 300}},
)
django.setup()

from django.core.cache import cache

cache.set("greeting", "hello", timeout=60)
print(cache.get("greeting"), cache.get("missing"), cache.get("missing", "default"))
print(cache.add("greeting", "other"), cache.add("fresh", 1), cache.get("greeting"))
cache.set("hits", 0)
print(cache.incr("hits"), cache.incr("hits", 5))
print(cache.get_or_set("computed", lambda: 6 * 7), cache.get_many(["greeting", "computed", "nope"]))
cache.set("config", "old", version=1)
cache.set("config", "new", version=2)
print(cache.get("config", version=1), cache.get("config", version=2))
cache.delete_many(["greeting", "hits"])
print(cache.get("greeting"))
```

### Cache-aside with invalidation on write

A function reads a product total through the cache and counts how often the expensive query ran. A write deletes the key after the commit. A version number invalidates a whole family of keys, here the cached lists, with one `incr`.

```python {cont=true}
calls = {"total": 0, "list": 0}
price_db = {1: 100, 2: 250}

def product_total(product_id):
    key = f"product-total:{product_id}"
    value = cache.get(key)
    if value is None:
        calls["total"] += 1                              # the expensive query
        value = price_db[product_id] * 2
        cache.set(key, value, timeout=120)
    return value

print(product_total(1), product_total(1), product_total(1), calls)
price_db[1] = 500
print("stale until invalidated:", product_total(1))
cache.delete("product-total:1")                          # in a view, do this in transaction.on_commit
print("fresh:", product_total(1), calls)

cache.set("list-version", 1)

def product_list(category):
    key = f"product-list:v{cache.get('list-version')}:{category}"
    value = cache.get(key)
    if value is None:
        calls["list"] += 1
        value = sorted(price_db)
        cache.set(key, value, timeout=600)
    return value

product_list("books"); product_list("books"); product_list("games")
print("list queries before:", calls["list"])
cache.incr("list-version")                               # every cached list becomes unreachable at once
product_list("books"); product_list("games")
print("list queries after the version bump:", calls["list"])
```

### A cache stampede, and a lock that prevents it

Eight threads ask for an expired key at the same moment. Without protection all of them recompute. With `cache.add` as a lock, one computes and the others wait for the value.

```python {cont=true}
import threading
import time

def run_threads(function, count=8):
    barrier = threading.Barrier(count)

    def worker():
        barrier.wait()
        function()

    threads = [threading.Thread(target=worker) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

computations = {"naive": 0, "locked": 0}

def expensive(label):
    computations[label] += 1
    time.sleep(0.2)
    return "report"

def naive():
    if cache.get("naive-report") is None:
        cache.set("naive-report", expensive("naive"), timeout=60)

def locked():
    while cache.get("locked-report") is None:
        if cache.add("locked-report:lock", 1, timeout=10):          # the winner computes
            try:
                cache.set("locked-report", expensive("locked"), timeout=60)
            finally:
                cache.delete("locked-report:lock")
        else:
            time.sleep(0.02)                                         # the others wait and re-check

run_threads(naive)
run_threads(locked)
print(computations)
```

### Page caching and privacy

`cache_page` caches the full response for the URL. A view whose output depends on the user's cookie must say so with `vary_on_cookie` (Django also adds `Vary: Cookie` automatically when a view reads the session), and then different cookies get different cache entries. A page that should never be stored uses `never_cache`.

```python {cont=true}
from django.http import HttpResponse
from django.test import Client
from django.urls import path
from django.views.decorators.cache import cache_control, cache_page, never_cache
from django.views.decorators.vary import vary_on_cookie

renders = {"public": 0, "account": 0}

@cache_page(60)
def public_page(request):
    renders["public"] += 1
    return HttpResponse(f"public render {renders['public']}")

@cache_page(60)
@vary_on_cookie                                                       # the output depends on the cookie
def account_page(request):
    renders["account"] += 1
    return HttpResponse(f"hello {request.COOKIES.get('user', 'anonymous')}")

@never_cache
def balance(request):
    return HttpResponse("secret balance")

@cache_control(private=True, max_age=30)
def profile(request):
    return HttpResponse("profile")

urlpatterns = [path("public/", public_page), path("account/", account_page), path("balance/", balance), path("profile/", profile)]
client = Client()
print(client.get("/public/").content, client.get("/public/").content, renders["public"])
print(client.get("/public/")["Cache-Control"])

ada, grace = Client(), Client()
ada.cookies["user"], grace.cookies["user"] = "ada", "grace"
print(ada.get("/account/").content, grace.get("/account/").content, renders["account"], "| Vary:", ada.get("/account/")["Vary"])
print(client.get("/balance/")["Cache-Control"], "|", client.get("/profile/")["Cache-Control"])
```

### Conditional requests with an ETag

When the client already has the current version, the server answers `304 Not Modified` with no body. The `condition` decorator evaluates the ETag first and skips the view body entirely when it matches.

```python {cont=true}
from django.views.decorators.http import condition

version = {"value": "v1"}
body_builds = [0]

def article_etag(request, *args, **kwargs):
    return version["value"]

@condition(etag_func=article_etag)
def article(request):
    body_builds[0] += 1                                  # the expensive rendering
    return HttpResponse(f"article {version['value']}")

urlpatterns.append(path("article/", article))
from django.urls import clear_url_caches
clear_url_caches()

first = client.get("/article/")
etag = first["ETag"]
second = client.get("/article/", headers={"if-none-match": etag})
print(first.status_code, etag, second.status_code, repr(second.content), body_builds[0])
version["value"] = "v2"
third = client.get("/article/", headers={"if-none-match": etag})
print(third.status_code, third["ETag"], third.content, body_builds[0])
```

```text {filename="Output"}
hello None default
False True hello
1 6
42 {'greeting': 'hello', 'computed': 42}
old new
None
200 200 200 {'total': 1, 'list': 0}
stale until invalidated: 200
fresh: 1000 {'total': 2, 'list': 0}
list queries before: 2
list queries after the version bump: 4
{'naive': 8, 'locked': 1}
b'public render 1' b'public render 1' 1
max-age=60
b'hello ada' b'hello grace' 2 | Vary: Cookie
max-age=0, no-cache, no-store, must-revalidate, private | private, max-age=30
200 "v1" 304 b'' 1
200 "v2" b'article v2' 2
```

### Read the results

- The API stored, read and defaulted values, `add` refused to overwrite, `incr` was atomic, versions kept two values for the same key, and `delete_many` removed keys.
- The expensive total was computed once for three reads. After a price change the cache stayed stale until the key was deleted. A version bump made both cached lists miss at once.
- Eight threads recomputed the report 8 times without a lock, and once with the `add` lock.
- The public page rendered once for two requests and carried `max-age=60`. Two users with different cookies each got their own cached copy, and the response was marked `Vary: Cookie`. `never_cache` and `private` set the headers that keep shared caches away.
- The first article request returned 200 with an ETag, the conditional request returned 304 with an empty body and without running the view, and a changed version returned 200 with a new ETag.

{{< part "ops" "Caching without regrets" >}}

- **Use a shared cache in production.** Redis (`django.core.cache.backends.redis.RedisCache`) or Memcached, with a `KEY_PREFIX` per environment and per application. Set connection timeouts and decide what to do when the cache is down (the application should keep working, only slower). Never rely on the cache for data that exists nowhere else.
- **Give every key a TTL.** Even with active invalidation, a TTL limits the damage of a missed invalidation. Add jitter to TTLs of many keys that are created at the same time, so that they do not all expire together.
- **Invalidate after the commit.** Delete or version keys in `transaction.on_commit`. Deleting before the commit lets a concurrent request re-cache the old value, and the stale value then stays for the whole TTL.
- **Protect hot keys.** Use a lock as shown, refresh in the background before expiry, or serve slightly stale data while one request refreshes. Monitor hit ratio, evictions and memory, because a cache with a low hit ratio is only extra latency.
- **Never cache private data under a shared key.** For per-user responses use `Vary: Cookie` or `Authorization`, `Cache-Control: private`, or `no-store`. Test it: request the same URL as two users and check that the content differs. Be careful with `cache_page` on views that use sessions or CSRF tokens, because the cached page can contain another user's token.
- **Cache the right thing.** Cache results of expensive, read-heavy, slowly changing computations. Do not cache what is cheap to compute, what must always be fresh (balances, stock at checkout), or large objects that cost more to transfer than to rebuild.
- **Use compact, versioned values.** Store plain data (numbers, dicts) rather than pickled model instances with relations. A code change can make old pickles unreadable, so include a schema version in the key.
- **Let the edge help.** For public content, set `Cache-Control: public, max-age=..., stale-while-revalidate=...` and let the CDN absorb traffic. Use ETags for large responses, and static file hashing (`ManifestStaticFilesStorage`) for assets.
- **Be able to flush safely.** Know how to clear one key family without wiping the whole cache, and what load a full flush sends to the database.

| Symptom | Likely cause | First action |
|---|---|---|
| Different workers show different data | Per-process cache (`LocMemCache`) in production | Move to Redis or Memcached |
| Database spikes at regular intervals | Many keys expire together, or a hot key stampedes | TTL jitter, lock or early refresh |
| One user sees another user's data | Shared cache key or missing `Vary` for user-specific content | Add `Vary: Cookie`, `private`, or do not cache the page |
| Old data after an update | Invalidation before commit, or missing for a related key | Invalidate in `on_commit`, use versioned keys |

{{< part "impact" "What you can do now" >}}

- Apply cache-aside with TTLs, and invalidate with deletes, commits and versions.
- Prevent stampedes with a lock and avoid synchronized expiry.
- Use per-view caching, `Vary`, `private` and `no-store` correctly, and avoid leaking user data.
- Serve conditional requests with ETags and `304`.

{{< callout type="exercise" title="Exercise: Cache with jittered expiry and a hit counter" >}}
Write a class `CachedLookup(fetch, ttl)` that wraps a function `fetch(key)`. Its `get(key)` method reads the cache first, calls `fetch` on a miss, and stores the value with a TTL that varies randomly by up to 10 percent (use a seeded `random.Random(1)`, so tests are repeatable). Keep `hits` and `misses` counters. Check that three calls for the same key give one miss and two hits, that a different key gives another miss, and that `invalidate(key)` makes the next call a miss again.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import random

import django
from django.conf import settings

settings.configure(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
django.setup()

from django.core.cache import cache

class CachedLookup:
    def __init__(self, fetch, ttl, seed=1):
        self.fetch, self.ttl, self.random = fetch, ttl, random.Random(seed)
        self.hits = self.misses = 0

    def get(self, key):
        cache_key = f"lookup:{key}"
        value = cache.get(cache_key)
        if value is not None:
            self.hits += 1
            return value
        self.misses += 1
        value = self.fetch(key)
        jitter = self.random.uniform(-0.1, 0.1)
        cache.set(cache_key, value, timeout=self.ttl * (1 + jitter))
        return value

    def invalidate(self, key):
        cache.delete(f"lookup:{key}")

lookup = CachedLookup(lambda key: key.upper(), ttl=100)
assert [lookup.get("a") for _ in range(3)] == ["A", "A", "A"]
assert (lookup.hits, lookup.misses) == (2, 1)
lookup.get("b")
assert lookup.misses == 2
lookup.invalidate("a")
lookup.get("a")
assert lookup.misses == 3
```

</details>

{{< quiz id="dj53a" q="Why delete a cache key inside transaction.on_commit?" options="Deleting earlier lets another request re-cache the old value before the commit|It makes deletion faster|Redis requires it" answer="0" explain="Before the commit other requests still read the old row, so they can repopulate the cache with stale data right after your delete." >}}

{{< quiz id="dj53b" q="What does Vary: Cookie tell a shared cache?" options="Keep a separate copy of the response for each distinct Cookie header|Never store the response|Compress the response" answer="0" explain="Vary lists the request headers that change the response. With Cookie, one user's cached page is not served to another." >}}

**Further reading**

- [Django documentation: Django's cache framework](https://docs.djangoproject.com/en/stable/topics/cache/) and [Conditional view processing](https://docs.djangoproject.com/en/stable/topics/conditional-view-processing/)
- [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111) and [MDN: HTTP caching](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching)
- [Redis documentation: Client-side caching and eviction](https://redis.io/docs/latest/develop/reference/eviction/)
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapters on replication and derived data.
- Alex Xu, *System Design Interview* (self-published, 2020), the chapters on caching and rate limiting.
