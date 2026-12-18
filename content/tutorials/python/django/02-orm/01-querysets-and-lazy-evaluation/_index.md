---
title: "Querysets and Lazy Evaluation"
linkTitle: "Querysets and Lazy Evaluation"
description: "Understand when a queryset hits the database, build filters with Q and F, read and write in bulk, avoid lost updates, and package queries in custom querysets."
weight: 1
---

{{< part "concept" "A queryset is a recipe, not a list" >}}

`Article.objects.filter(status="published")` does not touch the database. It returns a **QuerySet**, an object that holds the description of a query. Django builds the SQL and runs it only when you need the data: when you iterate, call `len()` or `list()`, test it for truth, or index a single item. The result is then stored in the queryset's **result cache**, so a second iteration of the same object does not run the query again. Methods that return a new queryset (`filter`, `exclude`, `order_by`, `annotate`, slicing) are lazy and **chainable**, each returning a new object and leaving the old one unchanged.

This design has consequences you should hold in your head:

- **Evaluation points decide performance.** `len(qs)` loads all rows to count them. `qs.count()` runs `SELECT COUNT(*)`. `if qs:` loads everything to check emptiness, while `qs.exists()` asks for one row. Use the method that matches what you need.
- **Queries are built in the database's language.** `filter(price__gte=10)` becomes `WHERE price >= 10`. Prefer database operations (filters, `F` expressions, aggregates) to Python loops over loaded objects.
- **Memory is your limit.** Iterating a big table loads every row into the cache. `iterator(chunk_size=...)` streams rows in chunks and skips the cache, which fits batch jobs.
- **Writes can be set-based or object-based.** `save()` writes one object after loading it. `update()`, `bulk_create()` and `bulk_update()` run one statement for many rows, but they skip `save()`, model signals and `auto_now` fields, so they are for deliberate use.

Two query tools are worth learning early. **`Q` objects** combine conditions with `&`, `|` and `~`, which plain keyword filters cannot express (OR and NOT). **`F` expressions** refer to a column inside the query: `F("views") + 1` makes the database do the increment, which avoids the **lost update** problem of reading a value into Python, adding one and saving, when two requests do it at the same time.

```mermaid
flowchart LR
  A["Article.objects"] --> B[".filter(...)  (new QuerySet, no SQL)"] --> C[".order_by(...)  (new QuerySet)"] --> D["list(), len(), for, bool, [i]"]
  D --> E["SQL runs once, rows cached on the queryset"]
```

{{< part "code" "Seeing exactly when SQL runs" >}}

### Set up a model and a query counter

`CaptureQueriesContext` records every SQL statement run inside its block. The helper makes it easy to print the number of queries for an expression.

```python {output=auto}
import django
from django.conf import settings

settings.configure(
    SECRET_KEY="demo", USE_TZ=True, INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import connection, models
from django.test.utils import CaptureQueriesContext

class Article(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft"
        PUBLISHED = "published"

    title = models.CharField(max_length=100)
    status = models.CharField(max_length=10, choices=Status, default=Status.DRAFT)
    views = models.PositiveIntegerField(default=0)
    score = models.IntegerField(default=0)

    class Meta:
        app_label = "news"

with connection.schema_editor() as editor:
    editor.create_model(Article)

Article.objects.bulk_create([
    Article(title=title, status=status, views=views, score=score)
    for title, status, views, score in [
        ("Intro", "published", 120, 90), ("Deep dive", "published", 40, 70),
        ("Draft idea", "draft", 0, 10), ("Release notes", "published", 300, 300), ("Rant", "draft", 5, 2),
    ]
])

def run(label, function):
    with CaptureQueriesContext(connection) as ctx:
        result = function()
    print(f"{label:<28} queries={len(ctx)} result={result}")
    return ctx

print(Article.objects.count())
```

### Nothing runs until you ask for data

Building and chaining a queryset runs no SQL. Reading it runs one query, and reading it again uses the cache. A new chained queryset is a new query.

```python {cont=true}
published = Article.objects.filter(status="published").order_by("-views")      # no SQL yet
run("build only", lambda: None)
run("first iteration", lambda: [a.title for a in published])
run("second iteration (cached)", lambda: [a.title for a in published])
run("chained = new query", lambda: [a.title for a in published.filter(views__gt=100)])
print(str(published.query))
```

### Choose the evaluation that fits the question

`len()` loads everything. `count()` asks the database. `exists()` stops at the first row. `bool()` of a queryset loads all rows.

```python {cont=true}
run("len(qs)", lambda: len(Article.objects.all()))
run("qs.count()", lambda: Article.objects.count())
run("bool(qs)", lambda: bool(Article.objects.filter(views__gt=1000)))
run("qs.exists()", lambda: Article.objects.filter(views__gt=1000).exists())
ctx = run("qs[:2] (LIMIT)", lambda: [a.title for a in Article.objects.order_by("id")[:2]])
print(ctx.captured_queries[0]["sql"][-34:])
```

### Q and F expressions

`Q` builds OR and NOT conditions. `F` compares one column with another inside the database, and the same expression updates a column without reading it first.

```python {cont=true}
from django.db.models import F, Q

popular_or_strong = Article.objects.filter(Q(views__gte=100) | Q(score__gte=70)).exclude(status="draft")
print(sorted(a.title for a in popular_or_strong))
print(sorted(a.title for a in Article.objects.filter(~Q(status="draft"), score__gt=F("views"))))   # score above views

Article.objects.filter(title="Intro").update(views=F("views") + 1)        # one UPDATE, safe against races
print(Article.objects.get(title="Intro").views)
```

### Read less: columns, chunks and lookups

`values_list` skips model instances, `only` and `defer` load fewer columns, `iterator()` streams rows and `in_bulk()` fetches by id in one query.

```python {cont=true}
print(list(Article.objects.order_by("id").values_list("title", flat=True)[:3]))
ctx = run("only('title')", lambda: [a.title for a in Article.objects.only("title")])
print(ctx.captured_queries[0]["sql"][:60])
run("iterator(chunk_size=2)", lambda: sum(1 for _ in Article.objects.iterator(chunk_size=2)))
by_id = Article.objects.in_bulk([1, 2, 999])
print(sorted(by_id), by_id[1].title)
```

### Write in bulk and understand what it skips

`bulk_update` sends one statement for many objects. `update_or_create` and `get_or_create` do not remove the race between two callers unless a unique constraint exists, so give the lookup a constraint.

```python {cont=true}
articles = list(Article.objects.filter(status="draft"))
for article in articles:
    article.score += 5
ctx = run("bulk_update", lambda: Article.objects.bulk_update(articles, ["score"]))
print(sorted(Article.objects.filter(status="draft").values_list("title", "score")))
created = Article.objects.update_or_create(title="Intro", defaults={"score": 91})
print(created[1], Article.objects.get(title="Intro").score, Article.objects.filter(title="Intro").count())
```

### Package queries in a custom QuerySet

A custom queryset puts business-meaningful filters in one place and keeps them chainable. `as_manager()` makes it the `objects` manager.

```python {cont=true}
class ArticleQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status="published")

    def popular(self, threshold=100):
        return self.filter(views__gte=threshold)

class Post(models.Model):
    title = models.CharField(max_length=50)
    status = models.CharField(max_length=10, default="draft")
    views = models.PositiveIntegerField(default=0)
    objects = ArticleQuerySet.as_manager()

    class Meta:
        app_label = "news"

with connection.schema_editor() as editor:
    editor.create_model(Post)
Post.objects.bulk_create([Post(title="a", status="published", views=500), Post(title="b", status="published", views=5),
                          Post(title="c", views=900)])
print(list(Post.objects.published().popular().values_list("title", flat=True)))
print(Post.objects.published().popular(1).count())
```

```text {filename="Output"}
5
build only                   queries=0 result=None
first iteration              queries=1 result=['Release notes', 'Intro', 'Deep dive']
second iteration (cached)    queries=0 result=['Release notes', 'Intro', 'Deep dive']
chained = new query          queries=1 result=['Release notes', 'Intro']
SELECT "news_article"."id", "news_article"."title", "news_article"."status", "news_article"."views", "news_article"."score" FROM "news_article" WHERE "news_article"."status" = published ORDER BY "news_article"."views" DESC
len(qs)                      queries=1 result=5
qs.count()                   queries=1 result=5
bool(qs)                     queries=1 result=False
qs.exists()                  queries=1 result=False
qs[:2] (LIMIT)               queries=1 result=['Intro', 'Deep dive']
BY "news_article"."id" ASC LIMIT 2
['Deep dive', 'Intro', 'Release notes']
['Deep dive']
121
['Intro', 'Deep dive', 'Draft idea']
only('title')                queries=1 result=['Intro', 'Deep dive', 'Draft idea', 'Release notes', 'Rant']
SELECT "news_article"."id", "news_article"."title" FROM "new
iterator(chunk_size=2)       queries=1 result=5
[1, 2] Intro
bulk_update                  queries=3 result=2
[('Draft idea', 15), ('Rant', 7)]
False 91 1
['a']
2
```

### Read the results

- Building the queryset ran 0 queries. The first iteration ran 1, the second ran 0 from the cache, and the chained `filter` made a new query. The printed SQL shows what Django generated.
- `len()` and `bool()` loaded rows, `count()` and `exists()` asked the database a narrower question, and slicing became `LIMIT 2`.
- The `Q` filter used OR and `exclude`, the `F` comparison used another column, and the `F` update changed `views` in one statement, without reading it.
- `only("title")` selected the `id` and `title` columns only, `iterator()` ran as one streaming query, and `in_bulk` ignored the missing id.
- `bulk_update` updated both drafts with one `UPDATE ... CASE` statement. The counter shows 3 queries because Django wraps it in a transaction with a savepoint and a release, and `update_or_create` updated the existing row without creating a duplicate.
- The custom queryset methods were chained, and the filter logic lives in one place.

{{< part "ops" "Habits that keep queries predictable" >}}

- **Make queries visible.** Use `connection.queries` in tests with `assertNumQueries`, enable the `django.db.backends` logger at `DEBUG` locally, and use a tool such as `django-debug-toolbar` while developing, and an APM or the database's slow query log in production.
- **Read the plan.** `qs.explain()` returns the database's `EXPLAIN` output. Look for sequential scans on big tables where you expected an index.
- **Do not evaluate twice by accident.** Assign `items = list(qs)` when you need the rows in several places, or rely on the cache of one queryset object. Re-running `Model.objects.filter(...)` makes a new query.
- **Page and stream big reads.** Use `iterator(chunk_size=2000)` for batch jobs (note that on PostgreSQL with a pooler in transaction mode you need `DISABLE_SERVER_SIDE_CURSORS`), or paginate with a keyset (`id__gt=last_id`) instead of large `OFFSET` values.
- **Prefer set-based updates.** `update()` with `F` expressions is faster and race-free compared with load, change and `save()`. Remember that it skips `save()`, signals and `auto_now`.
- **Bulk operations have limits.** `bulk_create` does not call `save()` or send `post_save`, and does not set primary keys on every backend unless supported. Batch large inputs with `batch_size`. `bulk_update` needs the field list and also skips signals.
- **Give `get_or_create` a constraint.** Without a unique constraint on the lookup fields, concurrent callers can create duplicates. With one, a losing caller catches `IntegrityError` internally and retries the `get`.
- **Select only what you need.** `values()`, `values_list()` and `only()` reduce transferred data, but accessing a deferred field later runs an extra query per object.
- **Name business filters.** Put them on a custom queryset (`.published()`, `.visible_to(user)`), so the rules live in one place and views stay short.

| Symptom | Likely cause | First action |
|---|---|---|
| The same query runs many times in one request | A new queryset is built and evaluated each time | Store the result, or restructure to evaluate once |
| Memory spikes on a batch job | Iterating a huge queryset fills the result cache | `iterator(chunk_size=...)` or paginate by id |
| `MultipleObjectsReturned` from `get_or_create` | No unique constraint on the lookup | Add a `UniqueConstraint` and migrate data |
| Counters lose increments under load | Read, add one and `save()` in Python | Use `F("field") + 1` with `update()` |

{{< part "impact" "What you can do now" >}}

- Say exactly when a queryset hits the database, and use `count()`, `exists()` and `iterator()` where they fit.
- Express OR, NOT and column comparisons with `Q` and `F`, and avoid lost updates.
- Use `values_list`, `only`, `in_bulk` and bulk writes, knowing what they skip.
- Build custom querysets that keep query logic in one place.

{{< callout type="exercise" title="Exercise: Count the queries" >}}
Using the `Article` model above (in a fresh script), write a function `top_titles(limit)` that returns the titles of the published articles ordered by `views` descending, using at most one query and without loading any columns other than the title. Then write `bump_views(title)` that adds 1 to the views of the article with that title using one `UPDATE` statement, and returns the number of rows updated. Check the query counts with `CaptureQueriesContext` and check that calling `bump_views` three times adds 3.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import django
from django.conf import settings

settings.configure(SECRET_KEY="demo", INSTALLED_APPS=["django.contrib.contenttypes"],
                   DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}})
django.setup()

from django.db import connection, models
from django.db.models import F
from django.test.utils import CaptureQueriesContext

class Article(models.Model):
    title = models.CharField(max_length=100)
    status = models.CharField(max_length=10, default="draft")
    views = models.PositiveIntegerField(default=0)

    class Meta:
        app_label = "news"

with connection.schema_editor() as editor:
    editor.create_model(Article)
Article.objects.bulk_create([Article(title="a", status="published", views=5), Article(title="b", status="published", views=9),
                             Article(title="c", status="draft", views=99)])

def top_titles(limit):
    return list(Article.objects.filter(status="published").order_by("-views").values_list("title", flat=True)[:limit])

def bump_views(title):
    return Article.objects.filter(title=title).update(views=F("views") + 1)

with CaptureQueriesContext(connection) as ctx:
    assert top_titles(2) == ["b", "a"]
assert len(ctx) == 1 and "views" in ctx[0]["sql"] and '"status"' in ctx[0]["sql"]
with CaptureQueriesContext(connection) as ctx:
    assert [bump_views("a") for _ in range(3)] == [1, 1, 1]
assert len(ctx) == 3 and Article.objects.get(title="a").views == 8
```

</details>

{{< quiz id="dj21a" q="Which is the cheapest way to check that a queryset has at least one row?" options="qs.exists()|bool(qs)|len(qs) > 0" answer="0" explain="exists() runs a query that fetches at most one row. bool() and len() load all the rows into the result cache first." >}}

{{< quiz id="dj21b" q="Why use F('views') + 1 in an update instead of article.views += 1; article.save()?" options="The database does the increment atomically, so concurrent requests do not overwrite each other|It makes save() faster|It triggers the model signals" answer="0" explain="The read-modify-write in Python can lose an increment if two requests run together. The F expression becomes SET views = views + 1 in one statement." >}}

**Further reading**

- [Django documentation: Making queries](https://docs.djangoproject.com/en/stable/topics/db/queries/), [QuerySet API reference](https://docs.djangoproject.com/en/stable/ref/models/querysets/) and [Query expressions](https://docs.djangoproject.com/en/stable/ref/models/expressions/)
- [Django documentation: Database access optimization](https://docs.djangoproject.com/en/stable/topics/db/optimization/)
- Markus Winand, *SQL Performance Explained* (self-published, 2012). Also free at [use-the-index-luke.com](https://use-the-index-luke.com/).
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021), the chapters on the ORM and queries.
