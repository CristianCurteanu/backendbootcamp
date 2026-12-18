---
title: "Views, URLs and Templates"
linkTitle: "Views, URLs and Templates"
description: "Design URLs with namespaces and converters, pick function or class-based views, render templates safely with autoescaping, and write tags and filters."
weight: 3
---

{{< part "concept" "URLs are an interface, views are the controllers, templates are the output" >}}

A Django page is built from three layers that you should keep separate:

- **URLs** map paths to views. They are a public interface: users bookmark them and search engines index them. Name every route (`name="detail"`), group them in an app with `app_name` and include them under a prefix, and always build links with `reverse()` or `{% url %}`, so a path change never breaks a link. Path converters (`<int:pk>`, `<slug:slug>`, `<uuid:id>`, or your own) validate and convert parts of the path before the view runs.
- **Views** receive an `HttpRequest` and return an `HttpResponse`. A **function-based view** is the simplest way to say what happens. A **class-based view** (CBV) groups the behavior for each HTTP method, and Django's generic views (`ListView`, `DetailView`, `FormView`, `CreateView`) package the common patterns, so you override small hooks such as `get_queryset()` and `get_context_data()` instead of writing everything. Neither style is better. Use a generic view when your page fits the pattern, and a function when the logic is unusual.
- **Templates** turn a context (a dictionary) into HTML. The Django template language is intentionally limited: no arbitrary Python, so business logic stays in views and models. It supports inheritance (`extends` and `block`), includes, loops, filters (`|date`, `|default`) and custom tags.

Two rules matter for safety and clarity. **Autoescaping** is on by default: `{{ value }}` turns `<` into `&lt;`, which prevents most cross-site scripting (XSS) bugs. Marking text as safe (`|safe`, `mark_safe`) turns that protection off, so it is only for HTML you built yourself, with `format_html` to escape the parts that vary. And **state changes use POST**: a view that changes data answers `POST`, then redirects with a `302` or `303` to a page that shows the result (the **Post/Redirect/Get** pattern), so a browser refresh does not submit the change again.

```mermaid
flowchart LR
  R["Request"] --> U["urls.py: path + converter"] --> V["View: FBV or CBV"]
  V --> Q["ORM query"] --> C["Context dict"] --> T["Template: extends, blocks, filters"] --> H["Escaped HTML"]
```

{{< part "code" "A small catalog: routes, views and templates" >}}

### Set up the data and templates

The templates live in a dictionary loaded by the `locmem` loader, so the example needs no files. A custom template library is registered under the name `shop_tags`, and the `Book` model uses an in-memory SQLite table.

```python {output=auto}
import django
from django.conf import settings

TEMPLATES_SRC = {
    "base.html": "<html><body><h1>{% block title %}Shop{% endblock %}</h1>{% block content %}{% endblock %}</body></html>",
    "book_list.html": (
        '{% extends "base.html" %}{% load shop_tags %}{% block title %}Books{% endblock %}'
        "{% block content %}<ul>{% for book in books %}"
        "<li><a href=\"{% url 'shop:detail' book.pk %}\">{{ book.title }}</a> {{ book.price_cents|money }}</li>"
        "{% empty %}<li>none</li>{% endfor %}</ul>{% endblock %}"
    ),
    "book_detail.html": (
        '{% extends "base.html" %}{% load shop_tags %}{% block title %}{{ book.title }}{% endblock %}'
        "{% block content %}<p>{{ book.price_cents|money }}</p><p>{{ book.blurb }}</p>{% endblock %}"
    ),
}

settings.configure(
    SECRET_KEY="demo", ALLOWED_HOSTS=["testserver"], ROOT_URLCONF=__name__, USE_TZ=True,
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    TEMPLATES=[{"BACKEND": "django.template.backends.django.DjangoTemplates",
                "OPTIONS": {"loaders": [("django.template.loaders.locmem.Loader", TEMPLATES_SRC)],
                            "libraries": {"shop_tags": "__main__"}}}],
)
django.setup()

from django import template
from django.db import connection, models

register = template.Library()

@register.filter
def money(cents):
    return f"${cents / 100:,.2f}"

class Book(models.Model):
    title = models.CharField(max_length=100)
    price_cents = models.PositiveIntegerField()
    blurb = models.TextField(blank=True)

    class Meta:
        app_label = "shop"

with connection.schema_editor() as editor:
    editor.create_model(Book)
Book.objects.create(title="Fluent Python", price_cents=5500)
Book.objects.create(title="<script>alert(1)</script>", price_cents=1999, blurb="<b>bold</b> text")
print(Book.objects.count())
```

### Generic views and namespaced URLs

`ListView` and `DetailView` need only a model and a template name. The routes are grouped in an app namespace and included under `/books/`, and `reverse()` uses the namespace.

```python {cont=true}
from django.test import Client
from django.urls import include, path, reverse
from django.views.generic import DetailView, ListView

class BookList(ListView):
    model = Book
    template_name = "book_list.html"
    context_object_name = "books"
    ordering = ["title"]

class BookDetail(DetailView):
    model = Book
    template_name = "book_detail.html"
    context_object_name = "book"

shop_patterns = [
    path("", BookList.as_view(), name="list"),
    path("<int:pk>/", BookDetail.as_view(), name="detail"),
]
urlpatterns = [path("books/", include((shop_patterns, "shop")))]

client = Client()
print(reverse("shop:list"), reverse("shop:detail", kwargs={"pk": 1}))
page = client.get("/books/")
print(page.status_code, page.content.decode()[:120])
print(client.get("/books/999/").status_code)
```

### Autoescaping and when it is switched off

The title contains a script tag, and it came out escaped. The `blurb` is escaped too, so the `<b>` shows as text. `|safe` turns escaping off, which is only acceptable for HTML you produced and trust. `format_html` is the safe way to build such markup.

```python {cont=true}
from django.template import engines
from django.utils.html import format_html

body = client.get("/books/").content.decode()
print("&lt;script&gt;" in body, "<script>" in body)

engine = engines["django"]
unsafe = engine.from_string("{{ text }} | {{ text|safe }}").render({"text": "<b>x</b>"})
print(unsafe)
badge = format_html('<span class="badge">{}</span>', "<i>user input</i>")
print(badge)
```

### Method handling, 405 and Post/Redirect/Get

A decorator restricts the allowed methods and the response carries the `Allow` header. After a successful `POST` the view redirects, so a refresh only repeats the harmless `GET`.

```python {cont=true}
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

@require_POST
def add_book(request):
    book = Book.objects.create(title=request.POST["title"], price_cents=int(request.POST["price"]))
    return redirect("shop:detail", pk=book.pk)

urlpatterns.append(path("add/", add_book, name="add"))

print(client.get("/add/").status_code, client.get("/add/")["Allow"])
created = client.post("/add/", {"title": "Django for APIs", "price": "2500"})
print(created.status_code, created["Location"])
followed = client.post("/add/", {"title": "Two Scoops", "price": "3000"}, follow=True)
print(followed.redirect_chain, "Two Scoops" in followed.content.decode())
```

### A custom path converter and a template tag

A converter validates a segment and returns a Python value, and a template tag puts a small computation next to the template instead of in every view. Here the year in the URL becomes an `int`, and `catalog_total` is a simple tag.

```python {cont=true}
from django.http import HttpResponse
from django.urls import clear_url_caches, register_converter

class YearConverter:
    regex = "[0-9]{4}"

    def to_python(self, value):
        return int(value)

    def to_url(self, value):
        return f"{value:04d}"

register_converter(YearConverter, "year")

def archive(request, year):
    return HttpResponse(f"year={year!r}")

urlpatterns.append(path("archive/<year:year>/", archive, name="archive"))
clear_url_caches()          # the reverse() table is built once, on first use, so rebuild it after adding routes

@register.simple_tag
def catalog_total():
    return Book.objects.count()

print(client.get("/archive/2024/").content, client.get("/archive/24/").status_code, reverse("archive", args=[7]))
print(engine.from_string("{% load shop_tags %}{% catalog_total %} books").render({}))
```

```text {filename="Output"}
2
/books/ /books/1/
200 <html><body><h1>Books</h1><ul><li><a href="/books/2/">&lt;script&gt;alert(1)&lt;/script&gt;</a> $19.99</li><li><a href="
404
True False
&lt;b&gt;x&lt;/b&gt; | <b>x</b>
<span class="badge">&lt;i&gt;user input&lt;/i&gt;</span>
405 POST
302 /books/3/
[('/books/4/', 302)] True
b'year=2024' 404 /archive/0007/
4 books
```

### Read the results

- The two routes were found by name with the namespace, and a missing book gave 404 from `DetailView` without extra code.
- The script tag in the data was escaped in the page, so it could not run. `|safe` printed the raw HTML, and `format_html` escaped the user part while keeping its own markup.
- `GET /add/` returned 405 with `Allow: POST`. The successful `POST` returned a redirect to the new book's page, and following it showed the title: Post/Redirect/Get.
- In a normal project the URL configuration is complete before the first request. Because this example adds routes as it goes, it calls `clear_url_caches()`, as Django caches the reverse table on first use. The converter turned `2024` into the integer `2024`, rejected `24` (a 404) and formatted the number back in `reverse()`. The template tag read the count from the database.

{{< part "ops" "Habits for maintainable views and templates" >}}

- **Keep views thin.** Put queries in model methods or custom querysets and rules in services, so views only translate HTTP to calls. A view that is hard to test is usually doing too much.
- **Name and namespace every route.** Without `app_name`, two apps that both define `detail` collide in `reverse()`. Avoid hard-coded paths in templates, redirects and tests.
- **Never use `|safe` or `mark_safe` on user input.** Review every occurrence in code review. Store plain text, and sanitize rich text on write with a library such as `nh3` or `bleach`.
- **Use `get_object_or_404`** (or a `DetailView`) so a missing row is a 404, not a 500 from `DoesNotExist`. Remember that returning 404 instead of 403 for other users' objects avoids revealing that they exist.
- **Do not query in templates.** `{{ order.customer.name }}` in a loop causes one query per row. Prepare the queryset with `select_related` and `prefetch_related` in the view (see the ORM module).
- **Cache the template loader in production.** Since Django 4.1 the cached loader is enabled by default when `DEBUG` is false and `loaders` is not set. If you set `loaders` yourself, wrap them in `django.template.loaders.cached.Loader`.
- **Make redirects safe.** Validate `next` parameters with `url_has_allowed_host_and_scheme()` before redirecting to them, to avoid open redirects.
- **Choose CBV or FBV on purpose.** Deep inheritance of mixins makes the flow hard to follow. The "Classy Class-Based Views" reference site helps to see the method resolution order of the generic views.
- **Return the right status codes.** 201 and a `Location` header for creation, 204 for no content, 400 for bad input, 404 and 405 where they apply. Clients and monitoring rely on them.

| Symptom | Likely cause | First action |
|---|---|---|
| `NoReverseMatch` | Wrong name, namespace or arguments | Print the pattern list or use `python manage.py show_urls` (django-extensions) |
| `TemplateDoesNotExist` | Wrong name, app not in `INSTALLED_APPS`, or `DIRS` missing | Check the loader order and template path |
| Raw HTML shows up as text | Autoescaping did its job on data containing tags | Store and render as plain text, or sanitize and mark safe on purpose |
| Page is slow with a long list | Queries inside the template loop | Use `select_related`, `prefetch_related`, or measure with `assertNumQueries` |

{{< part "impact" "What you can do now" >}}

- Design named, namespaced URLs with converters, and build links with `reverse()` and `{% url %}`.
- Pick function-based or generic class-based views, and override the right hooks.
- Render safely with autoescaping, `format_html` and the template inheritance system.
- Apply Post/Redirect/Get and correct HTTP status codes.

{{< callout type="exercise" title="Exercise: A tag filter view and a template" >}}
Using the `Book` model with a new field `tag = CharField(max_length=20, default="")`, write a `ListView` called `TaggedBooks` whose URL is `/tag/<slug:tag>/` (name `tagged`), that returns only the books with that tag ordered by title, shows them with the template `tagged.html` (`<ul>` with each title, and an `{% empty %}` item `no books`), and returns a 404 when the tag has no books at all, using `allow_empty = False`. Check the three situations with `Client`: a tag with books, an unknown tag (404), and that a title containing `<` is escaped.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import django
from django.conf import settings

SRC = {"tagged.html": "<ul>{% for b in books %}<li>{{ b.title }}</li>{% empty %}<li>no books</li>{% endfor %}</ul>"}
settings.configure(SECRET_KEY="demo", ALLOWED_HOSTS=["testserver"], ROOT_URLCONF=__name__,
                   INSTALLED_APPS=["django.contrib.contenttypes"],
                   DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
                   TEMPLATES=[{"BACKEND": "django.template.backends.django.DjangoTemplates",
                               "OPTIONS": {"loaders": [("django.template.loaders.locmem.Loader", SRC)]}}])
django.setup()

from django.db import connection, models
from django.test import Client
from django.urls import path
from django.views.generic import ListView

class Book(models.Model):
    title = models.CharField(max_length=100)
    tag = models.CharField(max_length=20, default="")

    class Meta:
        app_label = "shop"

with connection.schema_editor() as editor:
    editor.create_model(Book)
Book.objects.create(title="B <i>", tag="python")
Book.objects.create(title="A", tag="python")
Book.objects.create(title="C", tag="go")

class TaggedBooks(ListView):
    template_name = "tagged.html"
    context_object_name = "books"
    allow_empty = False

    def get_queryset(self):
        return Book.objects.filter(tag=self.kwargs["tag"]).order_by("title")

urlpatterns = [path("tag/<slug:tag>/", TaggedBooks.as_view(), name="tagged")]
client = Client()
body = client.get("/tag/python/").content.decode()
assert body.index("A") < body.index("B") and "&lt;i&gt;" in body
assert client.get("/tag/rust/").status_code == 404
```

</details>

{{< quiz id="dj13a" q="Why redirect after a successful POST?" options="So refreshing the page does not submit the change again|Because browsers cannot render a response to POST|To skip the template engine" answer="0" explain="Post/Redirect/Get turns the final page into a GET, which is safe to repeat and to bookmark." >}}

{{< quiz id="dj13b" q="What does the |safe filter do?" options="Turns off autoescaping for that value|Validates the HTML|Removes script tags" answer="0" explain="It marks the value as already safe HTML, so Django does not escape it. Use it only for markup you control." >}}

**Further reading**

- [Django documentation: URL dispatcher](https://docs.djangoproject.com/en/stable/topics/http/urls/), [Class-based views](https://docs.djangoproject.com/en/stable/topics/class-based-views/) and [The Django template language](https://docs.djangoproject.com/en/stable/ref/templates/language/)
- [Classy Class-Based Views](https://ccbv.co.uk/)
- [OWASP: Cross Site Scripting Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html)
- Antonio Melé, *Django 5 By Example* (Packt, 2024).
- William S. Vincent, *Django for Professionals* (Still Learning, 2022 and later editions).
