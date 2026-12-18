---
title: "Models and Migrations"
linkTitle: "Models and Migrations"
description: "Describe the schema with models, constraints and indexes, generate and read migrations, write a safe data migration, and reverse a migration."
weight: 2
---

{{< part "concept" "A model is the schema, the validation rules and the API in one class" >}}

A Django **model** is a Python class that describes a table: its columns (fields), its rules (constraints, choices), its indexes and its default ordering. The ORM then gives you a query API for it. Most of the long-term quality of a Django project is decided here, because the database outlives the code.

Three principles help:

- **Let the database enforce the rules.** Python validation (`full_clean`, forms, serializers) protects the user experience, but only a database constraint is true for every writer: a script, a migration, a second service, a race between two requests. Use `UniqueConstraint`, `CheckConstraint`, `NOT NULL` and foreign keys, and treat validators as the friendly layer on top.
- **Choose field types deliberately.** Money is an integer of minor units (cents) or a `DecimalField`, never a float. Time is stored in UTC with `USE_TZ = True`. Status values are `TextChoices` with a `CharField`, not magic strings.
- **Index for the queries you run.** The unique constraint already creates an index. Add composite indexes for the filters and orderings of your hot queries, in the order of selectivity, and verify with `EXPLAIN`.

**Migrations** are the version control of the schema. `makemigrations` compares your models with the state recorded by existing migrations and writes a new file of operations (`CreateModel`, `AddField`, `AlterField`, `AddConstraint`, `RunPython`, `RunSQL`). `migrate` applies the unapplied ones in dependency order and records them in the `django_migrations` table. `sqlmigrate` shows the SQL an operation would run, and `migrate app 0001` can move backward if every operation is reversible.

The key production rule: a migration is **code that runs against a live database**. Changes that take locks or rewrite tables, such as adding a `NOT NULL` column without a default or changing a column type, must be split into steps. The classic pattern is **expand, migrate data, contract**: add the column as nullable, backfill, then add the constraint. The last lesson of this tutorial covers it for zero-downtime releases.

```mermaid
flowchart LR
  M["models.py"] -->|"makemigrations"| F["migration file (reviewed, committed)"]
  F -->|"migrate"| DB[("Database + django_migrations")]
  F -->|"sqlmigrate"| SQL["SQL preview"]
```

{{< part "code" "From a model to a reversible migration history" >}}

### Create a small project on disk

Migrations need a real app package, so the example writes a project into a temporary directory and runs the `django` management commands with `sys.executable -m django`. The model has a status enum, a unique constraint, a check constraint and a composite index.

```python {output=auto}
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "shop" / "migrations").mkdir(parents=True)
(project / "shop" / "__init__.py").write_text("")
(project / "shop" / "migrations" / "__init__.py").write_text("")
(project / "settings.py").write_text(textwrap.dedent("""
    SECRET_KEY = "demo"
    USE_TZ = True
    INSTALLED_APPS = ["shop"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": "db.sqlite3"}}
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
"""))

MODELS = textwrap.dedent('''
    from django.db import models

    class Product(models.Model):
        class Status(models.TextChoices):
            DRAFT = "draft", "Draft"
            ACTIVE = "active", "Active"

        sku = models.CharField(max_length=20)
        name = models.CharField(max_length=100)
        price_cents = models.PositiveIntegerField()
        status = models.CharField(max_length=10, choices=Status, default=Status.DRAFT)
        created_at = models.DateTimeField(auto_now_add=True)
        %s
        class Meta:
            ordering = ["sku"]
            constraints = [
                models.UniqueConstraint(fields=["sku"], name="uniq_product_sku"),
                models.CheckConstraint(condition=models.Q(price_cents__gt=0), name="price_positive"),
            ]
            indexes = [models.Index(fields=["status", "created_at"], name="product_status_created_idx")]
''')

def write_models(extra_field: str = "") -> None:
    (project / "shop" / "models.py").write_text(MODELS % extra_field)

def manage(*args: str, check: bool = True) -> str:
    env = {**os.environ, "PYTHONPATH": str(project), "DJANGO_SETTINGS_MODULE": "settings"}
    result = subprocess.run([sys.executable, "-m", "django", *args], cwd=project, env=env,
                            capture_output=True, text=True)
    if check and result.returncode:
        raise RuntimeError(result.stderr)
    return (result.stdout + result.stderr).strip()

write_models()
print(manage("makemigrations", "shop", "--noinput"))
```

### Read the SQL before you apply it

`sqlmigrate` prints what `migrate` will run. Review it like any other change. Here you can see the table, the constraints and the index.

```python {cont=true}
sql = manage("sqlmigrate", "shop", "0001")
for line in sql.splitlines():
    if line.startswith(("CREATE", "BEGIN", "COMMIT")):
        print(line[:150])
print(manage("migrate", "--noinput").splitlines()[-1])
```

### Let the database refuse bad data

The check and unique constraints work for every writer, with or without the form validation.

```python {cont=true}
script = '''
from django.db import IntegrityError, transaction
from shop.models import Product
Product.objects.create(sku="A-1", name="Pen", price_cents=150)
for sku, price in [("A-1", 10), ("B-2", 0)]:
    try:
        with transaction.atomic():
            Product.objects.create(sku=sku, name="x", price_cents=price)
    except IntegrityError as error:
        print(sku, price, "->", str(error).split(":")[0], "|", str(error).split(":")[-1].strip())
print(Product.objects.count())
'''
print(manage("shell", "-v", "0", "-c", script))
```

### Expand: add a nullable column

Adding `slug` as nullable is cheap and safe for running code. Make the change in the model, generate the migration and look at its SQL.

```python {cont=true}
write_models("slug = models.SlugField(max_length=120, null=True)\n")
print(manage("makemigrations", "shop", "--noinput", "-n", "add_slug"))
print(manage("sqlmigrate", "shop", "0002"))
print(manage("migrate", "--noinput").splitlines()[-1])
```

### Migrate the data, with a reverse

A data migration is a hand-written `RunPython` operation. Give it a reverse function (or `migrations.RunPython.noop`) so the migration stays reversible, and use the historical model from `apps.get_model`, not the current import.

```python {cont=true}
(project / "shop" / "migrations" / "0003_backfill_slug.py").write_text(textwrap.dedent('''
    from django.db import migrations
    from django.utils.text import slugify

    def fill(apps, schema_editor):
        Product = apps.get_model("shop", "Product")      # the model as of this migration
        for product in Product.objects.filter(slug__isnull=True).iterator():
            product.slug = slugify(product.name)
            product.save(update_fields=["slug"])

    class Migration(migrations.Migration):
        dependencies = [("shop", "0002_add_slug")]
        operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
'''))
print(manage("migrate", "--noinput").splitlines()[-1])
print(manage("shell", "-v", "0", "-c", "from shop.models import Product; print(list(Product.objects.values_list('sku', 'slug')))"))
```

### Contract: make the column required and unique

After every row is filled, tighten the schema. Because there is no default, Django prints a warning that the column has no default to fill with. That is expected here, because the previous step already filled every row, and it is the signal to check that the backfill is complete. Django generates an `AlterField`, and on SQLite it rebuilds the table, which `sqlmigrate` makes visible. On PostgreSQL the same change is a lock-taking `ALTER`, which is why the next steps matter in production.

```python {cont=true}
write_models('slug = models.SlugField(max_length=120, unique=True)\n')
print(manage("makemigrations", "shop", "--noinput", "-n", "slug_required"))
sql = manage("sqlmigrate", "shop", "0004")
print([line[:60] for line in sql.splitlines() if line.startswith(("CREATE", "INSERT", "DROP", "ALTER"))])
print(manage("migrate", "--noinput").splitlines()[-1])
```

### Go backward, and check for drift

Reversible migrations can be unapplied. `makemigrations --check` exits with a non-zero code if the models and the migrations disagree, which is the check to run in CI.

```python {cont=true}
print(manage("migrate", "shop", "0002", "--noinput").splitlines()[-2:])
print(manage("showmigrations", "shop"))
manage("migrate", "--noinput")
print(manage("makemigrations", "--check", "--dry-run", check=False))
```

```text {filename="Output"}
Migrations for 'shop':
  shop/migrations/0001_initial.py
    + Create model Product
BEGIN;
CREATE TABLE "shop_product" ("id" integer NOT NULL PRIMARY KEY AUTOINCREMENT, "sku" varchar(20) NOT NULL, "name" varchar(100) NOT NULL, "price_cents" 
CREATE INDEX "product_status_created_idx" ON "shop_product" ("status", "created_at");
COMMIT;
  Applying shop.0001_initial... OK
A-1 10 -> UNIQUE constraint failed | shop_product.sku
B-2 0 -> CHECK constraint failed | price_positive
1
Migrations for 'shop':
  shop/migrations/0002_add_slug.py
    + Add field slug to product
BEGIN;
--
-- Add field slug to product
--
ALTER TABLE "shop_product" ADD COLUMN "slug" varchar(120) NULL;
CREATE INDEX "shop_product_slug_30bd2d5d" ON "shop_product" ("slug");
COMMIT;
  Applying shop.0002_add_slug... OK
  Applying shop.0003_backfill_slug... OK
[('A-1', 'pen')]
Field 'slug' on model 'product' given a default of NOT PROVIDED and must be corrected.
Migrations for 'shop':
  shop/migrations/0004_slug_required.py
    ~ Alter field slug on product
['CREATE TABLE "new__shop_product" ("id" integer NOT NULL PRIM', 'INSERT INTO "new__shop_product" ("id", "sku", "name", "price', 'DROP TABLE "shop_product";', 'ALTER TABLE "new__shop_product" RENAME TO "shop_product";', 'CREATE INDEX "product_status_created_idx" ON "shop_product" ']
  Applying shop.0004_slug_required... OK
['  Unapplying shop.0004_slug_required... OK', '  Unapplying shop.0003_backfill_slug... OK']
shop
 [X] 0001_initial
 [X] 0002_add_slug
 [ ] 0003_backfill_slug
 [ ] 0004_slug_required
No changes detected
```

### Read the results

- The first migration created the table with the unique and check constraints and the composite index. Reading `sqlmigrate` first shows exactly what will reach the database.
- The duplicate `sku` and the zero price were refused by the database with `IntegrityError`, so only the first row exists.
- The expand-migrate-contract sequence produced four migrations: `0002` adds a nullable column (a metadata-only change on most databases), `0003` fills it with a reversible `RunPython`, and `0004` makes it unique and required.
- Rolling back to `0002` unapplied `0004` and `0003`, and `showmigrations` marked them as not applied. The final check printed `No changes detected`, so models and migrations agree.

{{< part "ops" "Keeping migrations safe" >}}

- **Commit migrations, review them, and never edit an applied one.** An applied migration is history. Fix a mistake with a new migration. If a migration was never applied outside your machine, you can regenerate it.
- **Run `makemigrations --check` in CI** so that a model change cannot merge without its migration.
- **Know what locks.** On PostgreSQL, adding a column with a constant default is fast, but adding `NOT NULL` with a table scan, creating a plain index on a big table, adding a foreign key or changing a type can block writes. Use `AddIndexConcurrently` (in `django.contrib.postgres.operations`, with `atomic = False`), add constraints as `NOT VALID` and validate later, and test migrations on a production-sized copy.
- **Keep schema and data migrations separate.** Data migrations can run long and should not share a transaction with locking schema changes. Batch large updates (`iterator()`, chunks of a few thousand rows) and make them idempotent, so a retry is safe.
- **Do not import your real models in a migration.** Use `apps.get_model()`. The real model may later change, and the migration would break on a fresh database.
- **Squash with care.** `squashmigrations` shortens a long history, but keep the originals until every environment is past them.
- **Back up before irreversible steps.** `RemoveField`, `DeleteModel` and data migrations without a real reverse cannot be undone by `migrate` alone.
- **Watch for drift.** If someone changed the database by hand, `migrate` can fail or `makemigrations` can generate surprising operations. Treat the migration history as the single source of truth for the schema.

| Symptom | Likely cause | First action |
|---|---|---|
| `makemigrations` creates an unexpected `AlterField` | Model and migration state differ, or a default changed | Read the generated file, fix the model, or accept the change on purpose |
| `migrate` blocks for minutes in production | A lock-taking operation on a big table | Split into expand/contract, use concurrent index operations |
| Fresh database fails on an old migration | Migration imports a current model or helper that changed | Use `apps.get_model` and copy small helpers into the migration |
| `django_migrations` and the files disagree | A migration file was deleted or renamed after being applied | Restore the file, or fix the table with `migrate --fake` after careful review |

{{< part "impact" "What you can do now" >}}

- Model data with constraints, choices and indexes that the database enforces.
- Read generated migrations and `sqlmigrate` output, and run a CI drift check.
- Apply the expand, backfill and contract pattern with a reversible data migration.
- Reverse a migration and explain which changes are risky on a live database.

{{< callout type="exercise" title="Exercise: Add a constraint through a migration" >}}
Create a temporary project with an app `blog` and a model `Post(title, views)` where `views` is a `PositiveIntegerField(default=0)`. Generate and apply the initial migration. Then change the model so that `Meta.constraints` contains a `CheckConstraint` named `title_not_empty` that requires `title` to differ from the empty string, and generate the second migration with `-n title_not_empty`. Apply it, and show with `shell` that creating a post with an empty title raises `IntegrityError`. Print the names of the two migration files.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "blog" / "migrations").mkdir(parents=True)
(project / "blog" / "__init__.py").write_text("")
(project / "blog" / "migrations" / "__init__.py").write_text("")
(project / "settings.py").write_text(textwrap.dedent("""
    SECRET_KEY = "demo"
    INSTALLED_APPS = ["blog"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": "db.sqlite3"}}
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
"""))

def manage(*args):
    env = {**os.environ, "PYTHONPATH": str(project), "DJANGO_SETTINGS_MODULE": "settings"}
    result = subprocess.run([sys.executable, "-m", "django", *args], cwd=project, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()

def write(constraints):
    (project / "blog" / "models.py").write_text(textwrap.dedent(f'''
        from django.db import models

        class Post(models.Model):
            title = models.CharField(max_length=100)
            views = models.PositiveIntegerField(default=0)

            class Meta:
                constraints = [{constraints}]
    '''))

write("")
manage("makemigrations", "blog", "--noinput")
manage("migrate", "--noinput")
write('models.CheckConstraint(condition=~models.Q(title=""), name="title_not_empty")')
manage("makemigrations", "blog", "--noinput", "-n", "title_not_empty")
manage("migrate", "--noinput")
out = manage("shell", "-v", "0", "-c", "from django.db import IntegrityError\nfrom blog.models import Post\n"
             "try:\n    Post.objects.create(title='')\nexcept IntegrityError:\n    print('refused')")
assert out == "refused"
names = sorted(p.name for p in (project / "blog" / "migrations").glob("0*.py"))
assert names == ["0001_initial.py", "0002_title_not_empty.py"]
```

</details>

{{< quiz id="dj12a" q="Why give a RunPython data migration a reverse function?" options="So the migration can be unapplied with migrate|Because Django refuses to run it otherwise|To make it run faster" answer="0" explain="Without a reverse, migrating backward past that step raises IrreversibleError. RunPython.noop is a valid reverse when nothing needs undoing." >}}

{{< quiz id="dj12b" q="Why use apps.get_model inside a migration instead of importing the model?" options="The imported model reflects today's code, not the schema at that point in history|It is the only way to query the database|It avoids needing an app label" answer="0" explain="A migration must work against the schema as it was at that step. apps.get_model returns the historical model for that state." >}}

**Further reading**

- [Django documentation: Migrations](https://docs.djangoproject.com/en/stable/topics/migrations/) and [Constraints reference](https://docs.djangoproject.com/en/stable/ref/models/constraints/)
- [Django documentation: Model field reference](https://docs.djangoproject.com/en/stable/ref/models/fields/)
- [PostgreSQL: ALTER TABLE and locks](https://www.postgresql.org/docs/current/sql-altertable.html)
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on encoding and evolution.
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021).
