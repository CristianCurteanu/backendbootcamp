---
title: "Filtering and Query Performance"
linkTitle: "Filtering and Query Performance"
description: "Filter, search and sort a list endpoint safely with django-filter, allow-listed ordering and validation, then keep it fast with prefetching and indexes."
weight: 4
---

{{< part "concept" "A list endpoint is a query builder exposed to the internet" >}}

Every `GET /products/?...` request lets a stranger shape a database query: which rows, in which order, and how many. That is a feature, and it needs the same care as any other input. Two things go wrong in practice. **Unvalidated or unbounded input** produces 500 errors, filters on columns that should be private, or sorts by columns that have no index and bring the database down. And **forgotten performance work** makes an endpoint that was fast with 100 rows crawl with 1,000,000.

The DRF toolbox for list endpoints is the **filter backend**: a class that takes the base queryset and the request and returns a narrower queryset. Three are worth knowing:

- **`DjangoFilterBackend`** (from the `django-filter` package) maps query parameters to ORM lookups through a **`FilterSet`**: `min_price` to `price_cents__gte`, `category` to a foreign key, `in_stock` to a boolean. The FilterSet validates every value with the same form machinery you saw earlier, so `?min_price=abc` is a 400 and never reaches the database. You define exactly which filters exist, so clients cannot filter on columns you did not list.
- **`SearchFilter`** implements `?search=word` over the fields you declare in `search_fields`, with prefixes that control the lookup: `^` starts-with (can use an index), `=` exact, `@` full-text (PostgreSQL), and the default `icontains` (a scan).
- **`OrderingFilter`** implements `?ordering=-price_cents` and, with `ordering_fields` set, **allows only the fields you list**. Never leave it open: sorting by an unindexed column is an easy way to overload a database, and sorting by a hidden column can leak information.

Performance work has a fixed order. First **make the number of queries constant** with `select_related` and `prefetch_related` in `get_queryset()`, and lock it with a test. Then **make each query cheap**: indexes that match the filters and the ordering, a bounded page size, and a count that does not scan the whole table. Use `qs.explain()` to see whether the database searches an index or scans the table. Finally, **avoid doing the work at all**, with caching and conditional requests (`ETag` and `If-None-Match`), which the caching lesson covers.

```mermaid
flowchart LR
  Q["?category=2&min_price=500&ordering=-price_cents&page=1"] --> F["FilterSet: validate + map to lookups"] --> S["SearchFilter"] --> O["OrderingFilter: allow-list"] --> P["Paginator: LIMIT"] --> DB[("Index lookup")]
```

{{< part "code" "A product catalog API" >}}

### The project

The `Product` model has an index on category and price, which matches the main filter and order of the endpoint. A `FilterSet` defines the allowed filters, and the viewset adds search and ordering with allow-lists. The serializer reads the category name, which needs a join.

```python {output=auto}
import os
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "store" / "migrations").mkdir(parents=True)
for name in ("store/__init__.py", "store/migrations/__init__.py"):
    (project / name).write_text("")

def write(name, source):
    (project / name).write_text(textwrap.dedent(source))

write("settings.py", """
    SECRET_KEY = "demo"
    USE_TZ = True
    ALLOWED_HOSTS = ["testserver"]
    ROOT_URLCONF = "urls"
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "rest_framework", "django_filters", "store"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    REST_FRAMEWORK = {
        "DEFAULT_AUTHENTICATION_CLASSES": [], "DEFAULT_PERMISSION_CLASSES": [],
        "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination", "PAGE_SIZE": 10,
    }
""")
write("store/models.py", """
    from django.db import models

    class Category(models.Model):
        name = models.CharField(max_length=40)

    class Product(models.Model):
        category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="products")
        name = models.CharField(max_length=80)
        price_cents = models.PositiveIntegerField()
        in_stock = models.BooleanField(default=True)
        note = models.CharField(max_length=50, default="")        # private, never exposed or filterable

        class Meta:
            indexes = [models.Index(fields=["category", "price_cents"], name="product_category_price_idx")]
""")
write("store/filters.py", """
    import django_filters
    from store.models import Product

    class ProductFilter(django_filters.FilterSet):
        min_price = django_filters.NumberFilter(field_name="price_cents", lookup_expr="gte")
        max_price = django_filters.NumberFilter(field_name="price_cents", lookup_expr="lte")

        class Meta:
            model = Product
            fields = ["category", "in_stock"]                      # an explicit allow-list of filterable fields
""")
write("store/views.py", """
    from django_filters.rest_framework import DjangoFilterBackend
    from rest_framework import filters, serializers, viewsets
    from store.filters import ProductFilter
    from store.models import Product

    class ProductSerializer(serializers.ModelSerializer):
        category_name = serializers.CharField(source="category.name", read_only=True)

        class Meta:
            model = Product
            fields = ["id", "name", "price_cents", "in_stock", "category_name"]

    class ProductViewSet(viewsets.ReadOnlyModelViewSet):
        serializer_class = ProductSerializer
        filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
        filterset_class = ProductFilter
        search_fields = ["^name"]                                  # starts-with, can use an index
        ordering_fields = ["price_cents", "name"]                  # only these may be used for sorting
        ordering = ["id"]
        optimize = True                                            # switched off later to show the cost

        def get_queryset(self):
            queryset = Product.objects.all()
            return queryset.select_related("category") if self.optimize else queryset
""")
write("urls.py", """
    from django.urls import include, path
    from rest_framework.routers import SimpleRouter
    from store.views import ProductViewSet

    router = SimpleRouter()
    router.register("products", ProductViewSet, basename="product")
    urlpatterns = [path("api/", include(router.urls))]
""")

sys.path.insert(0, str(project))
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
import django
django.setup()
from django.core.management import call_command
call_command("makemigrations", "store", verbosity=0)
call_command("migrate", verbosity=0)

from rest_framework.test import APIClient
from store.models import Category, Product

categories = [Category.objects.create(name=n) for n in ("Books", "Games", "Music")]
Product.objects.bulk_create([
    Product(category=categories[i % 3], name=f"{('Alpha', 'Beta', 'Gamma')[i % 3]} {i}", price_cents=100 * (i + 1), in_stock=i % 4 != 0, note="internal")
    for i in range(30)])
api = APIClient()
body = api.get("/api/products/").json()
print(body["count"], len(body["results"]), sorted(body["results"][0]))
```

### Filters, search and ordering

Each parameter maps to a lookup that the FilterSet allows. Filters combine with AND, and ordering applies after filtering.

```python {cont=true}
def names(query):
    response = api.get("/api/products/" + query)
    return response.status_code, [row["name"] for row in response.json().get("results", [])]

print(names(f"?category={categories[1].pk}&max_price=1000"))
print(names("?min_price=2500&in_stock=true&ordering=-price_cents"))
print(names("?search=Gamma&ordering=name"))
```

### Bad input and fields that do not exist

A malformed value is a 400 with an explanation. A parameter that is not in the FilterSet, such as the private `note`, is ignored, and an ordering field outside the allow-list is dropped, so the sort falls back to the default.

```python {cont=true}
bad = api.get("/api/products/?min_price=cheap")
print(bad.status_code, bad.json())
print(names("?note=internal")[1][:2], "| all rows, filter ignored:", api.get("/api/products/?note=internal").json()["count"])
print(names("?ordering=note")[1][:3], "| sorted by id because 'note' is not allowed")
print(names("?ordering=-price_cents")[1][:3])
```

### Make the number of queries constant

A `ProductSerializer` reads `category.name` for every row. Without `select_related` the page costs one query per product. The helper counts the queries for one page of 10 products, with and without the optimization.

```python {cont=true}
from django.db import connection
from django.test.utils import CaptureQueriesContext
from store.views import ProductViewSet

def page_queries():
    with CaptureQueriesContext(connection) as ctx:
        api.get("/api/products/?page=1")
    return len(ctx)

ProductViewSet.optimize = False
slow = page_queries()
ProductViewSet.optimize = True
fast = page_queries()
print("without select_related:", slow, "| with:", fast)
```

### Look at the query plan

`explain()` shows whether the database uses an index. The filter on category and price matches the composite index, and the filter on `in_stock` has no index and scans the table.

```python {cont=true}
indexed = Product.objects.filter(category=categories[0], price_cents__gte=500).explain()
scanning = Product.objects.filter(in_stock=False).explain()
print(indexed.splitlines()[-1].split(None, 3)[-1])
print(scanning.splitlines()[-1].split(None, 3)[-1])
```

```text {filename="Output"}
30 10 ['category_name', 'id', 'in_stock', 'name', 'price_cents']
(200, ['Beta 1', 'Beta 4', 'Beta 7'])
(200, ['Gamma 29', 'Alpha 27', 'Gamma 26', 'Beta 25'])
(200, ['Gamma 11', 'Gamma 14', 'Gamma 17', 'Gamma 2', 'Gamma 20', 'Gamma 23', 'Gamma 26', 'Gamma 29', 'Gamma 5', 'Gamma 8'])
400 {'min_price': ['Enter a number.']}
['Alpha 0', 'Beta 1'] | all rows, filter ignored: 30
['Alpha 0', 'Beta 1', 'Gamma 2'] | sorted by id because 'note' is not allowed
['Gamma 29', 'Beta 28', 'Alpha 27']
without select_related: 12 | with: 2
SEARCH store_product USING INDEX product_category_price_idx (category_id=? AND price_cents>?)
SCAN store_product
```

### Read the results

- The list response exposed only five fields. It never showed the private `note`, and the result was paged by 10 with a count of 30.
- The category filter, the price range, the boolean, the search and the ordering combined as expected.
- `min_price=cheap` returned 400 with a message, `note=internal` was ignored (the count stayed 30), and `ordering=note` was dropped, so the order fell back to the default.
- Without `select_related` the page needed one query for the count, one for the page and one for each of the 10 products, 12 in all. With it, there were 2 queries (the count and the page with the category joined), whatever the number of rows on the page.
- The plan for category and price used the composite index (`SEARCH ... USING INDEX`), and the plan for `in_stock` scanned the table.

{{< part "ops" "Keeping list endpoints fast and safe" >}}

- **Allow-list everything.** `filterset_class` with explicit fields, `ordering_fields` and `search_fields` define the public query language of the API. Treat a new entry as an API change that needs an index review.
- **Index what you filter and order by.** Put equality columns first and the range or order column last in a composite index, as in `(category, price_cents)`. Verify with `explain()` on realistic data and on the production database engine, because SQLite and PostgreSQL choose different plans.
- **Beware of `icontains` and `ordering` on big tables.** A leading wildcard cannot use a normal index. Use prefix search, PostgreSQL trigram or full-text indexes (`pg_trgm`, `SearchVector`), or an external search engine.
- **Keep the count cheap.** `PageNumberPagination` runs `COUNT(*)` on every list request. On large tables use cursor pagination, a cached or approximate count, or drop the count.
- **Pin the query budget in tests.** Assert that the list endpoint runs a fixed number of queries for 3 rows and for 30 rows. A relation added to the serializer then breaks the test and not production.
- **Use `only()` or a lean list serializer** for wide tables, and avoid returning large text columns in lists.
- **Cap the page size and the time.** Set `max_page_size`, and set a statement timeout for the API database role (`SET statement_timeout`, or `OPTIONS` in `DATABASES`), so one bad query cannot hold the database.
- **Return stable results.** Always add a unique tie-breaker (`id`) to the ordering, so pages do not repeat or skip rows with equal sort values.
- **Cache and use conditional requests** for heavy, popular lists, and invalidate on writes. The caching lesson shows the patterns.

| Symptom | Likely cause | First action |
|---|---|---|
| Endpoint returns 500 on a strange filter value | The filter is not validated, or a custom backend parses by hand | Use `FilterSet` fields, which validate and return 400 |
| List gets slower as the table grows | Missing index, large `COUNT`, or `OFFSET` | `explain()`, add the index, use cursor pagination |
| Query count changes with the page size | A relation read per row in the serializer | `select_related` or `prefetch_related` in `get_queryset()` |
| Clients sort by columns you did not expect | `OrderingFilter` without `ordering_fields` | Set an explicit allow-list |

{{< part "impact" "What you can do now" >}}

- Build a filterable, searchable and sortable endpoint with explicit allow-lists and validated input.
- Keep the query count constant, and protect it with a test.
- Read a query plan, and design indexes for the filters and the ordering of an endpoint.
- Explain the cost of counts, offsets and unindexed sorts, and choose alternatives.

{{< callout type="exercise" title="Exercise: Add a date-range filter and prove the query count" >}}
Using a small project with a `Post(author, title, published_on)` model and a read-only viewset, add a `FilterSet` with `published_after` and `published_before` (date filters on `published_on` with `gte` and `lte`), and make the serializer return the author's username. Check with the API client: the date filters select the right posts, an invalid date gives 400, and the list runs the same number of queries for 3 posts and for 12 posts.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "blog" / "migrations").mkdir(parents=True)
for name in ("blog/__init__.py", "blog/migrations/__init__.py"):
    (project / name).write_text("")
(project / "settings.py").write_text(textwrap.dedent("""
    SECRET_KEY = "demo"
    ALLOWED_HOSTS = ["testserver"]
    ROOT_URLCONF = "urls"
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "rest_framework", "django_filters", "blog"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    REST_FRAMEWORK = {"DEFAULT_AUTHENTICATION_CLASSES": [], "DEFAULT_PERMISSION_CLASSES": []}
"""))
(project / "blog" / "models.py").write_text(textwrap.dedent("""
    from django.conf import settings
    from django.db import models

    class Post(models.Model):
        author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
        title = models.CharField(max_length=80)
        published_on = models.DateField()
"""))
(project / "blog" / "views.py").write_text(textwrap.dedent("""
    import django_filters
    from django_filters.rest_framework import DjangoFilterBackend
    from rest_framework import serializers, viewsets
    from blog.models import Post

    class PostFilter(django_filters.FilterSet):
        published_after = django_filters.DateFilter(field_name="published_on", lookup_expr="gte")
        published_before = django_filters.DateFilter(field_name="published_on", lookup_expr="lte")

        class Meta:
            model = Post
            fields = []

    class PostSerializer(serializers.ModelSerializer):
        author = serializers.CharField(source="author.username", read_only=True)

        class Meta:
            model = Post
            fields = ["id", "title", "author", "published_on"]

    class PostViewSet(viewsets.ReadOnlyModelViewSet):
        serializer_class = PostSerializer
        filter_backends = [DjangoFilterBackend]
        filterset_class = PostFilter

        def get_queryset(self):
            return Post.objects.select_related("author").order_by("id")
"""))
(project / "urls.py").write_text(textwrap.dedent("""
    from django.urls import include, path
    from rest_framework.routers import SimpleRouter
    from blog.views import PostViewSet

    router = SimpleRouter()
    router.register("posts", PostViewSet, basename="post")
    urlpatterns = [path("", include(router.urls))]
"""))
sys.path.insert(0, str(project))
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
import django
django.setup()
import datetime
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

call_command("makemigrations", "blog", verbosity=0)
call_command("migrate", verbosity=0)
from blog.models import Post

users = [get_user_model().objects.create_user(f"u{i}", password="x") for i in range(3)]
api = APIClient()

def add(count):
    Post.objects.all().delete()
    base = datetime.date(2026, 1, 1)
    Post.objects.bulk_create([Post(author=users[i % 3], title=f"P{i}", published_on=base + datetime.timedelta(days=i)) for i in range(count)])

def queries():
    with CaptureQueriesContext(connection) as ctx:
        assert api.get("/posts/").status_code == 200
    return len(ctx)

add(3)
few = queries()
add(12)
assert queries() == few
selected = api.get("/posts/", {"published_after": "2026-01-05", "published_before": "2026-01-07"}).json()
assert [p["title"] for p in selected] == ["P4", "P5", "P6"]
assert api.get("/posts/", {"published_after": "not-a-date"}).status_code == 400
```

</details>

{{< quiz id="dj44a" q="Why set ordering_fields on an OrderingFilter?" options="So clients can sort only by columns you chose and indexed|To make the sort faster by itself|To enable descending order" answer="0" explain="Without an allow-list, clients can sort by any field, including unindexed or private ones, which can overload the database or leak information." >}}

{{< quiz id="dj44b" q="What does a composite index on (category, price_cents) serve best?" options="Filtering by category and a price range or order|Filtering by price alone|Substring search on the name" answer="0" explain="The equality column comes first and the range or ordering column last. A filter on price alone cannot use the leading column efficiently." >}}

**Further reading**

- [django-filter documentation](https://django-filter.readthedocs.io/) and [Django REST framework: Filtering](https://www.django-rest-framework.org/api-guide/filtering/)
- [Django documentation: QuerySet.explain()](https://docs.djangoproject.com/en/stable/ref/models/querysets/#explain) and [Database access optimization](https://docs.djangoproject.com/en/stable/topics/db/optimization/)
- [Use The Index, Luke](https://use-the-index-luke.com/) by Markus Winand, chapters on composite indexes and pagination.
- Markus Winand, *SQL Performance Explained* (self-published, 2012).
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021).
