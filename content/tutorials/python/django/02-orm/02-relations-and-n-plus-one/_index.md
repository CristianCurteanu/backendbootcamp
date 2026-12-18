---
title: "Relations and the N+1 Problem"
linkTitle: "Relations and the N+1 Problem"
description: "Spot and fix N+1 queries with select_related and prefetch_related, use Prefetch with custom querysets, and lock query counts into tests."
weight: 2
---

{{< part "concept" "Relations are lazy too, and that is where performance goes to die" >}}

When a model has a foreign key, Django loads the related object **on first access** and caches it on the instance. That is convenient and dangerous: a loop over 100 books that prints `book.author.name` runs one query for the books and then 100 more, one per author. This is the **N+1 query problem**. It is invisible in a small development database and becomes a page that takes seconds in production. It is the most common cause of slow Django views.

Django has two tools, and they work in different ways:

- **`select_related("author")`** follows a **forward foreign key or one-to-one** relation with a SQL `JOIN`, and fills the related objects in the same query. It is best when each row has one related row. The result set grows by the columns of the joined table, not by rows.
- **`prefetch_related("tags", "reviews")`** runs a **separate query per relation** (`WHERE book_id IN (...)`) and joins the results in Python. It works for **many-to-many and reverse foreign keys**, where a JOIN would multiply rows, and it also works for forward keys when you need a custom queryset. Cost: one extra query per relation, regardless of the number of parents.

A few rules cover most cases. Use `select_related` for "to-one" relations and `prefetch_related` for "to-many". Use a **`Prefetch` object** when you need to filter, order or annotate the related rows, and `to_attr` to store the result in a list without hiding the full relation. Remember that the cache only helps if you use it: `book.reviews.all()` uses the prefetched rows, while `book.reviews.filter(...)`, `.count()` after a different filter, `.order_by()` and `.exists()` create new queries and ignore the cache.

Finally, treat the number of queries as part of a view's contract. A test that asserts the count (`assertNumQueries`) turns a silent performance regression into a failing build.

```mermaid
flowchart LR
  B["Books (1 query)"] -->|"select_related: JOIN"| A["author columns in the same row"]
  B -->|"prefetch_related: IN (ids)"| T["tags / reviews (1 extra query each)"]
```

{{< part "code" "From 1 + N queries to 2" >}}

### Models and sample data

A book has one author (foreign key), many tags (many-to-many) and many reviews (reverse foreign key). Django finds reverse relations only through installed apps, so the script registers itself as the app `library`, which models name in `Meta.app_label`. In a real project, models live in an app that is listed in `INSTALLED_APPS`.

```python {output=auto}
import sys

import django
from django.conf import settings

sys.modules["library"] = sys.modules[__name__]     # this script acts as the installed app "library"
settings.configure(
    SECRET_KEY="demo", USE_TZ=True, INSTALLED_APPS=["django.contrib.contenttypes", "library"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import connection, models
from django.test.utils import CaptureQueriesContext

class Author(models.Model):
    name = models.CharField(max_length=50)

    class Meta:
        app_label = "library"

class Tag(models.Model):
    name = models.CharField(max_length=30)

    class Meta:
        app_label = "library"

class Book(models.Model):
    title = models.CharField(max_length=80)
    author = models.ForeignKey(Author, on_delete=models.CASCADE, related_name="books")
    tags = models.ManyToManyField(Tag, related_name="books")

    class Meta:
        app_label = "library"

class Review(models.Model):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="reviews")
    stars = models.PositiveSmallIntegerField()

    class Meta:
        app_label = "library"

with connection.schema_editor() as editor:
    for model in (Author, Tag, Book, Review):
        editor.create_model(model)

authors = [Author.objects.create(name=n) for n in ("Ada", "Grace", "Linus")]
tags = [Tag.objects.create(name=n) for n in ("python", "go", "sql")]
for i in range(6):
    book = Book.objects.create(title=f"Book {i}", author=authors[i % 3])
    book.tags.add(tags[i % 3], tags[(i + 1) % 3])
    for stars in (3 + i % 3, 5):
        Review.objects.create(book=book, stars=stars)

def count(label, function):
    with CaptureQueriesContext(connection) as ctx:
        result = function()
    print(f"{label:<34} queries={len(ctx)}")
    return result
```

### The N+1 problem

Reading `book.author` inside a loop fires one query per book.

```python {cont=true}
def naive():
    return [(book.title, book.author.name) for book in Book.objects.all()]

rows = count("naive loop over 6 books", naive)
print(rows[:2])
```

### select_related: one JOIN

The author columns come in the same query. The SQL shows the join.

```python {cont=true}
def with_join():
    return [(book.title, book.author.name) for book in Book.objects.select_related("author")]

count("select_related('author')", with_join)
print(str(Book.objects.select_related("author").query)[-95:])
```

### prefetch_related: one query per relation

Tags (many-to-many) and reviews (reverse foreign key) are fetched with one extra query each, no matter how many books there are.

```python {cont=true}
def with_prefetch():
    books = Book.objects.select_related("author").prefetch_related("tags", "reviews")
    return [(b.title, b.author.name, sorted(t.name for t in b.tags.all()), [r.stars for r in b.reviews.all()]) for b in books]

rows = count("select_related + prefetch_related", with_prefetch)
print(rows[0])
```

### Use the cache, or you lose it

After a prefetch, `.all()` reads the cache. Anything that changes the query, such as `.filter()`, `.count()` and `.exists()` on a different filter, goes to the database again for every book.

```python {cont=true}
def cache_trap():
    books = Book.objects.prefetch_related("reviews")
    return [b.reviews.filter(stars=5).count() for b in books]

def cache_friendly():
    books = Book.objects.prefetch_related("reviews")
    return [sum(1 for r in b.reviews.all() if r.stars == 5) for b in books]

print(count("filter() on a prefetched relation", cache_trap))
print(count("filter in Python on the cache", cache_friendly))
```

### Prefetch with a custom queryset and to_attr

A `Prefetch` object filters and orders the related rows. `to_attr` puts them in a list attribute, so the full relation stays available.

```python {cont=true}
from django.db.models import Prefetch

def best_reviews():
    good = Prefetch("reviews", queryset=Review.objects.filter(stars__gte=5).order_by("-id"), to_attr="top_reviews")
    books = Book.objects.prefetch_related(good)
    return [(b.title, len(b.top_reviews)) for b in books[:3]]

print(count("Prefetch(queryset, to_attr)", best_reviews))

def nested():
    books = Author.objects.prefetch_related("books__tags")
    return {a.name: sorted({t.name for b in a.books.all() for t in b.tags.all()}) for a in books}

print(count("nested: books__tags", nested))
```

### Pin the count in a test

`assertNumQueries` makes the contract explicit. A new access that triggers extra queries fails the test.

```python {cont=true}
from django.test import TestCase
import unittest

class BookListQueries(TestCase):
    databases = {"default"}

    def test_list_uses_three_queries(self):
        with self.assertNumQueries(3):
            list(Book.objects.select_related("author").prefetch_related("tags", "reviews"))

    def test_naive_would_fail(self):
        with self.assertRaises(AssertionError):
            with self.assertNumQueries(1):
                [b.author.name for b in Book.objects.all()]

suite = unittest.defaultTestLoader.loadTestsFromTestCase(BookListQueries)
result = unittest.TextTestRunner(stream=open("/dev/null", "w")).run(suite)
print(result.testsRun, result.wasSuccessful())
```

```text {filename="Output"}
naive loop over 6 books            queries=7
[('Book 0', 'Ada'), ('Book 1', 'Grace')]
select_related('author')           queries=1
brary_book" INNER JOIN "library_author" ON ("library_book"."author_id" = "library_author"."id")
select_related + prefetch_related  queries=3
('Book 0', 'Ada', ['go', 'python'], [3, 5])
filter() on a prefetched relation  queries=8
[1, 1, 2, 1, 1, 2]
filter in Python on the cache      queries=2
[1, 1, 2, 1, 1, 2]
Prefetch(queryset, to_attr)        queries=2
[('Book 0', 1), ('Book 1', 1), ('Book 2', 2)]
nested: books__tags                queries=3
{'Ada': ['go', 'python'], 'Grace': ['go', 'sql'], 'Linus': ['python', 'sql']}
2 True
```

### Read the results

- The naive loop ran 7 queries for 6 books (1 + N), and `select_related` brought it down to 1 query with a `JOIN` in the SQL.
- Adding `prefetch_related("tags", "reviews")` made 3 queries in total: books with authors, tags and reviews, a number that stays the same when there are 6 books or 6,000.
- Filtering a prefetched relation with `.filter()` ran 8 queries: the prefetch was wasted and every book queried again. Filtering the cached `.all()` in Python ran 2, because the cache was used.
- A `Prefetch` object with its own queryset filtered the related rows and stored them in `top_reviews`. A nested path (`books__tags`) fetched three levels in 3 queries.
- The test pinned the query count of the list to 3, and the naive version failed the test.

{{< part "ops" "Keeping query counts under control" >}}

- **Treat N+1 as a bug class.** Review every loop over a queryset that touches a relation. In development, an extension such as `nplusone` or `django-debug-toolbar` flags them, and in tests `assertNumQueries` blocks regressions.
- **Pick the tool by the relation.** To-one relations use `select_related`. To-many relations use `prefetch_related`. A JOIN across a to-many relation multiplies parent rows and wastes bandwidth.
- **Avoid over-fetching.** `select_related` pulls every column of the joined table, so combine it with `only("title", "author__name")` for wide tables, and accept that fetching a deferred field later costs a query.
- **Prefetching is memory.** A prefetch loads all related rows for the page into Python. Use it with pagination, and for very large relations aggregate in the database (see the next lesson) rather than loading rows.
- **`count()` on a relation is a query.** For counts shown in a list, annotate with `Count("reviews")` instead of calling `book.reviews.count()` per row.
- **Use `_id` attributes.** `book.author_id` is already loaded, and `Book.objects.filter(author=author)` does not need the author loaded when you only have the id. Do not fetch an object just to pass it as a filter.
- **Check serializers and templates.** The hidden N+1 is often in a serializer field, a `__str__` method that touches a relation, or a template loop. Admin list pages have the same problem, so use `list_select_related`.
- **Measure with the real shape of data.** A test with 3 rows hides the problem. Check query counts with the number of rows your production pages show.

| Symptom | Likely cause | First action |
|---|---|---|
| Page makes hundreds of queries | Relation accessed in a loop | `select_related` or `prefetch_related` in the view's queryset |
| Prefetch exists but queries still repeat | `.filter()`, `.count()` or `.order_by()` on the relation | Use `.all()` and filter in Python, or a `Prefetch(queryset=...)` |
| Response is big and slow after `select_related` | Joined wide tables or a to-many join | `only()` columns, or switch to `prefetch_related` |
| `AttributeError` on `to_attr` | The attribute is set only on objects from that queryset | Use the same queryset object, and check the `to_attr` name |

{{< part "impact" "What you can do now" >}}

- Recognize an N+1 query from the code and from the query log.
- Choose between `select_related`, `prefetch_related` and `Prefetch(queryset, to_attr)`.
- Keep the prefetch cache useful and avoid per-row `count()` and `filter()` calls.
- Add `assertNumQueries` tests that protect a view's query budget.

{{< callout type="exercise" title="Exercise: Fix a slow report" >}}
Using the models above, write `report()` returning a list of `(author_name, book_title, number_of_reviews)` for every book, ordered by book title. The first version should loop over `Book.objects.all()` and use `book.author.name` and `book.reviews.count()`, and the fixed version should use a fixed number of queries. Check with `CaptureQueriesContext` that the naive version runs `1 + 6 + 6 = 13` queries on 6 books, that the fixed version runs at most 2 queries, and that both return the same rows.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import sys

import django
from django.conf import settings

sys.modules["library"] = sys.modules[__name__]
settings.configure(SECRET_KEY="demo", INSTALLED_APPS=["django.contrib.contenttypes", "library"],
                   DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}})
django.setup()

from django.db import connection, models
from django.db.models import Count
from django.test.utils import CaptureQueriesContext

class Author(models.Model):
    name = models.CharField(max_length=50)

    class Meta:
        app_label = "library"

class Book(models.Model):
    title = models.CharField(max_length=80)
    author = models.ForeignKey(Author, on_delete=models.CASCADE)

    class Meta:
        app_label = "library"

class Review(models.Model):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="reviews")

    class Meta:
        app_label = "library"

with connection.schema_editor() as editor:
    for model in (Author, Book, Review):
        editor.create_model(model)
authors = [Author.objects.create(name=f"A{i}") for i in range(3)]
for i in range(6):
    book = Book.objects.create(title=f"Book {i}", author=authors[i % 3])
    for _ in range(i % 3):
        Review.objects.create(book=book)

def naive():
    return [(b.author.name, b.title, b.reviews.count()) for b in Book.objects.order_by("title")]

def fixed():
    books = Book.objects.select_related("author").annotate(n=Count("reviews")).order_by("title")
    return [(b.author.name, b.title, b.n) for b in books]

with CaptureQueriesContext(connection) as slow:
    expected = naive()
with CaptureQueriesContext(connection) as fast:
    actual = fixed()
assert len(slow) == 13 and len(fast) <= 2 and expected == actual
```

</details>

{{< quiz id="dj22a" q="Which relation should use prefetch_related?" options="A many-to-many or a reverse foreign key|A forward foreign key|A one-to-one in the same table" answer="0" explain="To-many relations would multiply rows in a JOIN. prefetch_related fetches them with one extra query and assembles them in Python." >}}

{{< quiz id="dj22b" q="After prefetch_related('reviews'), which call reuses the prefetched rows?" options="book.reviews.all()|book.reviews.filter(stars=5)|book.reviews.count() with a filter" answer="0" explain="Only .all() reads the prefetch cache. Adding filter, order_by or similar creates a new queryset and runs a new query." >}}

**Further reading**

- [Django documentation: select_related](https://docs.djangoproject.com/en/stable/ref/models/querysets/#select-related), [prefetch_related and Prefetch objects](https://docs.djangoproject.com/en/stable/ref/models/querysets/#prefetch-related)
- [Django documentation: Database access optimization](https://docs.djangoproject.com/en/stable/topics/db/optimization/)
- Markus Winand, *SQL Performance Explained* (self-published, 2012), on joins and indexes.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on data models and query languages.
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021).
