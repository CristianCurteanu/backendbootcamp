---
title: "Serializers"
linkTitle: "Serializers"
description: "Use DRF serializers as the validation and shaping layer of an API: field and object validation, nested writes, N+1 traps, and separate input and output models."
weight: 1
---

{{< part "concept" "The serializer is the contract of your API" >}}

Django REST framework (DRF) adds the pieces of an HTTP API on top of Django: serializers, API views and viewsets, authentication and permission classes, throttling, pagination and content negotiation. The center of it all is the **serializer**. It does for JSON what a form does for HTML: it converts incoming data into validated Python values (**deserialization**) and converts model instances into plain data for the response (**serialization**).

A serializer is the **public contract** of the API, so treat it that way:

- It decides which fields exist, their types, which are read-only, which are write-only and which are required. A field that is not declared is not exposed and not writable.
- It validates in layers, in a fixed order: the field's type and options, then validators (`UniqueValidator`, `MinValueValidator`), then `validate_<field>()` methods, and finally `validate()` for rules across fields. Errors are collected and returned in a predictable shape: `{"field": ["message"], "non_field_errors": [...]}`.
- It transforms data in both directions with `to_internal_value()` and `to_representation()`, and it creates or updates models in `create()` and `update()`.

`ModelSerializer` generates fields and validators from a model, including unique constraints, `max_length` and choices, which keeps the API and the database consistent with less code. It is a good default. Three habits keep it safe: list `fields` explicitly (never `"__all__"` for input), mark server-controlled fields `read_only` (`owner`, `created_at`, `status`), and keep **writable nested serializers** explicit, because DRF refuses to guess how to save related objects.

The common failure is performance. A serializer runs per object, so any field that touches a relation (`SerializerMethodField` calling `obj.books.count()`, a nested serializer, `source="author.name"`) runs queries per row unless the view prepares the queryset. Another is mixing roles: one serializer used for create, update and read often has conditional fields and surprises. Many teams use a small **input** serializer for each write operation and an **output** serializer for the response.

```mermaid
flowchart LR
  J["JSON body"] -->|"to_internal_value + validators + validate_x + validate"| V["validated_data"]
  V -->|"create / update (transaction)"| M["Model instance"]
  M -->|"to_representation"| O["JSON response"]
```

{{< part "code" "From validation to nested writes" >}}

### A project with a serializers module

The example writes a small `library` app and a `serializers.py`, migrates it and imports it. The serializers module is shown here in pieces, because the file is written in the next steps.

```python {output=auto}
import os
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "library" / "migrations").mkdir(parents=True)
for name in ("library/__init__.py", "library/migrations/__init__.py"):
    (project / name).write_text("")

def write(name, source):
    (project / name).write_text(textwrap.dedent(source))

write("settings.py", """
    SECRET_KEY = "demo"
    USE_TZ = True
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "rest_framework", "library"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
""")
write("library/models.py", """
    from django.db import models

    class Author(models.Model):
        name = models.CharField(max_length=60)

    class Book(models.Model):
        author = models.ForeignKey(Author, on_delete=models.CASCADE, related_name="books")
        title = models.CharField(max_length=100)
        isbn = models.CharField(max_length=13, unique=True)
        price_cents = models.PositiveIntegerField()
        published_year = models.PositiveSmallIntegerField()
""")
write("library/serializers.py", """
    import datetime

    from django.db import transaction
    from rest_framework import serializers
    from library.models import Author, Book

    class BookSerializer(serializers.ModelSerializer):
        class Meta:
            model = Book
            fields = ["id", "title", "isbn", "price_cents", "published_year"]       # explicit, never "__all__"
            extra_kwargs = {"price_cents": {"min_value": 1}}

        def validate_isbn(self, value):
            if not value.isdigit() or len(value) not in (10, 13):
                raise serializers.ValidationError("ISBN must be 10 or 13 digits.")
            return value

        def validate(self, attrs):
            year = attrs.get("published_year", getattr(self.instance, "published_year", None))
            if year is not None and year > datetime.date.today().year:
                raise serializers.ValidationError({"published_year": "A book cannot be published in the future."})
            return attrs

    class AuthorSerializer(serializers.ModelSerializer):
        books = BookSerializer(many=True, required=False)

        class Meta:
            model = Author
            fields = ["id", "name", "books"]

        def create(self, validated_data):                       # writable nested data must be saved by hand
            books = validated_data.pop("books", [])
            with transaction.atomic():
                author = Author.objects.create(**validated_data)
                Book.objects.bulk_create([Book(author=author, **book) for book in books])
            return author
""")
sys.path.insert(0, str(project))
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
import django
django.setup()
from django.core.management import call_command
call_command("makemigrations", "library", verbosity=0)
call_command("migrate", verbosity=0)

from library.models import Author, Book
from library.serializers import AuthorSerializer, BookSerializer

ada = Author.objects.create(name="Ada")
print(Author.objects.count(), sorted(BookSerializer().fields))
```

### Validation layers and the error shape

A bad payload collects errors from every layer: types and limits from the model, the field method, and the object-level rule. Nothing is saved until `is_valid()` succeeds.

```python {cont=true}
bad = BookSerializer(data={"title": "", "isbn": "12-ab", "price_cents": 0, "published_year": 3000})
print(bad.is_valid())
for field, messages in bad.errors.items():
    print(field, [str(message) for message in messages])

good = BookSerializer(data={"title": "Notes", "isbn": "9780000000001", "price_cents": 1500, "published_year": 2020})
print(good.is_valid(), dict(good.validated_data))
```

### Unique constraints come from the model

`ModelSerializer` adds a `UniqueValidator` for `isbn`, so a duplicate becomes a field error and not an `IntegrityError`. The database constraint still guards against races.

```python {cont=true}
Book.objects.create(author=ada, title="First", isbn="9780000000001", price_cents=1000, published_year=2019)
duplicate = BookSerializer(data={"title": "Again", "isbn": "9780000000001", "price_cents": 900, "published_year": 2020})
print(duplicate.is_valid(), {k: [str(m) for m in v] for k, v in duplicate.errors.items()})
```

### Create, update and partial update

`save()` calls `create()` or `update()` depending on whether an instance was passed. `partial=True` validates only the fields that are present, which is how `PATCH` works.

```python {cont=true}
book = Book.objects.get(isbn="9780000000001")
update = BookSerializer(book, data={"price_cents": 1250}, partial=True)
update.is_valid(raise_exception=True)
update.save()
print(Book.objects.get(pk=book.pk).price_cents, update.data["title"])
put = BookSerializer(book, data={"title": "Only title"})
print(put.is_valid(), sorted(put.errors))
```

### Writable nested data

An author and their books are created together. The nested `create()` runs in one transaction, so a failure in any book leaves nothing behind. An invalid nested book is reported with its position.

```python {cont=true}
payload = {"name": "Grace", "books": [
    {"title": "Compilers", "isbn": "9780000000002", "price_cents": 3000, "published_year": 1999},
    {"title": "Languages", "isbn": "9780000000003", "price_cents": 2000, "published_year": 2005}]}
nested = AuthorSerializer(data=payload)
nested.is_valid(raise_exception=True)
grace = nested.save()
print(grace.name, grace.books.count(), AuthorSerializer(grace).data["books"][0]["title"])

invalid = AuthorSerializer(data={"name": "Linus", "books": [payload["books"][0], {"title": "X", "isbn": "bad", "price_cents": 5, "published_year": 2000}]})
print(invalid.is_valid(), {k: v for k, v in invalid.errors.items()}["books"][1]["isbn"][0])
```

### The N+1 trap in a serializer

A method field that calls `obj.books.count()` runs a query per author. An annotation computed in the view's queryset moves the work into one query.

```python {cont=true}
from django.db import connection
from django.db.models import Count
from django.test.utils import CaptureQueriesContext
from rest_framework import serializers

for i in range(4):
    Author.objects.create(name=f"Author {i}")

class SlowAuthorSerializer(serializers.ModelSerializer):
    book_count = serializers.SerializerMethodField()

    class Meta:
        model = Author
        fields = ["id", "name", "book_count"]

    def get_book_count(self, obj):
        return obj.books.count()                     # one query per author

class FastAuthorSerializer(serializers.ModelSerializer):
    book_count = serializers.IntegerField(read_only=True)       # comes from the queryset annotation

    class Meta:
        model = Author
        fields = ["id", "name", "book_count"]

with CaptureQueriesContext(connection) as slow:
    SlowAuthorSerializer(Author.objects.all(), many=True).data
with CaptureQueriesContext(connection) as fast:
    rows = FastAuthorSerializer(Author.objects.annotate(book_count=Count("books")), many=True).data
print(len(slow), len(fast), rows[1])
```

### Separate input and output serializers

The input serializer accepts only what a client may send. The output serializer shapes the response, including values that the server computed. They can differ without conditionals.

```python {cont=true}
class BookCreate(serializers.Serializer):
    title = serializers.CharField(max_length=100)
    isbn = serializers.RegexField(r"^\d{13}$")
    price_cents = serializers.IntegerField(min_value=1)

class BookOut(serializers.ModelSerializer):
    author = serializers.CharField(source="author.name", read_only=True)
    price = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = ["id", "title", "author", "price"]

    def get_price(self, obj):
        return f"{obj.price_cents / 100:.2f}"

incoming = BookCreate(data={"title": "Shaped", "isbn": "9780000000009", "price_cents": 1999})
incoming.is_valid(raise_exception=True)
created = Book.objects.create(author=ada, published_year=2024, **incoming.validated_data)
print(dict(BookOut(Book.objects.select_related("author").get(pk=created.pk)).data))
```

```text {filename="Output"}
1 ['id', 'isbn', 'price_cents', 'published_year', 'title']
False
title ['This field may not be blank.']
isbn ['ISBN must be 10 or 13 digits.']
price_cents ['Ensure this value is greater than or equal to 1.']
True {'title': 'Notes', 'isbn': '9780000000001', 'price_cents': 1500, 'published_year': 2020}
False {'isbn': ['book with this isbn already exists.']}
1250 First
False ['isbn', 'price_cents', 'published_year']
Grace 2 Compilers
False ISBN must be 10 or 13 digits.
7 1 {'id': 2, 'name': 'Grace', 'book_count': 2}
{'id': 4, 'title': 'Shaped', 'author': 'Ada', 'price': '19.99'}
```

### Read the results

- The invalid payload collected field errors from several layers: a blank title, the ISBN rule and the price below 1, each under its own field name. The future year was not reported, because the object-level `validate()` runs only after every field is valid. Fix the field errors and the next response can show the object-level one, which is why tests should cover both layers.
- The duplicate ISBN was reported as a field error from the model's unique constraint, and the partial update changed only the price, while a `PUT` without the required fields was rejected.
- The nested create saved Grace and two books in one transaction. For the invalid second book the error was reported inside `books[1]`.
- The method field ran 7 queries (one for the list and one for each of the six authors), and the annotated field ran 1.
- The input serializer accepted three fields, and the output serializer added the author name and a formatted price that the client cannot write.

{{< part "ops" "Serializers in production" >}}

- **Never use `fields = "__all__"` or `exclude` for writable serializers.** A new model field becomes writable and visible by accident. List fields, and review the serializer when the model changes.
- **Mark server-controlled fields read-only.** Ownership, status, timestamps and totals are set from the request context (`serializer.save(owner=request.user)`) or computed on the server.
- **Keep validation in layers and the database in charge.** Serializer validation gives good messages, and the database constraints protect against races. Handle `IntegrityError` where a race is possible.
- **Prefer small, purpose-built serializers.** Separate list, detail, create and update shapes avoid fields that are present only sometimes. For large lists use a lean list serializer.
- **Control relations.** Nested serializers for reading need `select_related` and `prefetch_related` in the queryset. `depth` is convenient and exposes everything, so avoid it. `PrimaryKeyRelatedField` and `SlugRelatedField` need a `queryset` that limits what the client can link to (for example only the user's own objects).
- **Wrap multi-row writes in a transaction.** Writable nested serializers, bulk operations and any `create()` that touches several tables should use `transaction.atomic()`.
- **Do not leak details in errors.** Field errors are fine. Make sure that custom messages do not reveal other users' data (for example "this email belongs to user 42").
- **Version the shape.** Adding a field is compatible, and renaming or removing one is breaking. See the API evolution lesson of the FastAPI tutorial for the general rules, which apply to any framework.
- **Test serializers directly.** A table of payloads and expected errors is fast, and a query-count assertion on `many=True` output catches N+1.

| Symptom | Likely cause | First action |
|---|---|---|
| A list endpoint is slow | `SerializerMethodField` or nested serializer queries per row | Annotate or prefetch in the view's queryset |
| `AssertionError: The .create() method does not support writable nested fields` | A nested serializer is writable without a custom `create()` | Write `create()` and `update()` explicitly, in a transaction |
| Client set a field they should not | The field is writable on the serializer | `read_only_fields`, or a separate input serializer |
| Duplicate error shows as a 500 | Race between validation and save | Catch `IntegrityError` and return a 409 or a validation error |

{{< part "impact" "What you can do now" >}}

- Describe the layers of serializer validation and the shape of the error response.
- Build ModelSerializers with explicit fields, read-only server fields and partial updates.
- Implement writable nested serializers with transactions, and spot N+1 queries in serializers.
- Separate input and output serializers when one class would need conditionals.

{{< callout type="exercise" title="Exercise: A validated discount code" >}}
Write a serializer `DiscountSerializer` (a plain `Serializer`) with fields `code` (uppercase letters and digits, 4 to 10 characters, converted to uppercase), `percent` (integer from 1 to 90), and optional `starts` and `ends` dates. Add an object-level rule: if both dates are given, `ends` must be after `starts` (error under the field `ends`). Check four payloads: a valid one (the code is normalized to uppercase), a code with a space, a percent of 95, and reversed dates.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import django
from django.conf import settings

settings.configure(SECRET_KEY="demo", INSTALLED_APPS=["django.contrib.contenttypes", "rest_framework"])
django.setup()

from rest_framework import serializers

class DiscountSerializer(serializers.Serializer):
    code = serializers.RegexField(r"^[A-Za-z0-9]{4,10}$")
    percent = serializers.IntegerField(min_value=1, max_value=90)
    starts = serializers.DateField(required=False)
    ends = serializers.DateField(required=False)

    def validate_code(self, value):
        return value.upper()

    def validate(self, attrs):
        if "starts" in attrs and "ends" in attrs and attrs["ends"] <= attrs["starts"]:
            raise serializers.ValidationError({"ends": "Must be after the start date."})
        return attrs

def run(data):
    serializer = DiscountSerializer(data=data)
    return serializer.is_valid(), serializer.errors if serializer.errors else dict(serializer.validated_data)

ok, data = run({"code": "save10", "percent": 10})
assert ok and data["code"] == "SAVE10"
assert "code" in run({"code": "SAVE 10", "percent": 10})[1]
assert "percent" in run({"code": "SAVE10", "percent": 95})[1]
assert "ends" in run({"code": "SAVE10", "percent": 5, "starts": "2026-02-01", "ends": "2026-01-01"})[1]
```

</details>

{{< quiz id="dj41a" q="Why avoid fields = '__all__' on a writable serializer?" options="A new model field becomes writable and visible without a review|It is slower|It disables validation" answer="0" explain="Explicit field lists make every API change deliberate. With __all__, adding a model column silently changes the public contract." >}}

{{< quiz id="dj41b" q="What fixes a SerializerMethodField that calls obj.books.count() for each row?" options="Annotate the count in the queryset and expose it as a read-only field|Increase the page size|Call .all() first" answer="0" explain="An annotation computes the counts in one SQL query, and the serializer only reads the attribute." >}}

**Further reading**

- [Django REST framework: Serializers](https://www.django-rest-framework.org/api-guide/serializers/), [Fields](https://www.django-rest-framework.org/api-guide/fields/) and [Validators](https://www.django-rest-framework.org/api-guide/validators/)
- [Django REST framework: Serializer relations](https://www.django-rest-framework.org/api-guide/relations/)
- Roy Fielding, [Architectural Styles and the Design of Network-based Software Architectures](https://ics.uci.edu/~fielding/pubs/dissertation/top.htm) (doctoral dissertation, 2000), chapter 5 on REST.
- Arnaud Lauret, *The Design of Web APIs*, 2nd edition (Manning, 2024).
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021), the chapters on REST APIs.
