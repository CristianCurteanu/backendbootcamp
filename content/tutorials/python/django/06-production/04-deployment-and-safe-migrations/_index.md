---
title: "Deployment and Safe Migrations"
linkTitle: "Deployment and Safe Migrations"
description: "Ship Django without downtime: expand and contract migrations, backfills, application servers, static files, container images, graceful shutdown and gates."
weight: 4
---

{{< part "concept" "A deploy is a period when two versions run together" >}}

During a rolling deploy, old and new application processes serve traffic **at the same time**, and both talk to the **same database**. A release is therefore safe only if the old code works with the new schema and the new code works with the old schema, at every moment of the rollout. A migration that renames a column or adds a required one breaks this rule: the old processes fail the instant it runs, and rolling back the code no longer helps because the schema has changed.

The discipline that fixes this is the **expand and contract** pattern. You split one risky change into several releases that are each safe alone:

1. **Expand.** Add the new structure in a backward-compatible way: a new column that is nullable or has a default, a new table, a new index built without blocking writes. Old code ignores it.
2. **Dual write and migrate data.** Deploy code that writes to both the old and the new structure and reads from the old one. Then **backfill** existing rows in small batches, outside one giant transaction.
3. **Switch reads.** Deploy code that reads from the new structure. The old one is still there, so you can roll back.
4. **Contract.** After a release has passed and nothing uses the old structure, remove it (drop the old column), and add the strict constraint (`NOT NULL`, a unique constraint) that the data now satisfies.

Database details decide whether a step is cheap or an outage:

- **Locks.** Many `ALTER TABLE` forms take a lock that blocks writes while they run. On PostgreSQL, adding a nullable column or a column with a constant default is fast, creating an index needs `CREATE INDEX CONCURRENTLY` (Django: `AddIndexConcurrently` in `django.contrib.postgres.operations`, in a migration with `atomic = False`), and adding a foreign key or `NOT NULL` constraint should use `NOT VALID` and then `VALIDATE CONSTRAINT`. Always set a **`lock_timeout`** so that a migration that cannot get its lock fails fast and does not queue behind a long transaction and block everything.
- **Batching.** A backfill that updates ten million rows in one statement holds locks, bloats the table and floods replication. Process ids in ranges of a thousand or so, commit between batches, and make the job restartable.
- **Order of release.** Migrations run as a separate step *before* the new code starts (never automatically in every container at start-up, where several instances would race). The new code must tolerate the schema both before and after the migration.

Around the schema there are four more parts of a safe deploy:

- **The server.** Gunicorn (WSGI) with sync or threaded workers, or Gunicorn with Uvicorn workers or Uvicorn alone (ASGI) when you use async views. Workers are sized from CPU cores and the expected concurrency, and each worker holds database connections.
- **Static files.** `collectstatic` gathers them into `STATIC_ROOT` with hashed names (`ManifestStaticFilesStorage`) so that they can be cached forever. A CDN or WhiteNoise serves them, and Django never should in production.
- **The image.** One container image per release, built once and promoted from staging to production, with no secrets inside, a non-root user and a health check.
- **Shutdown and rollback.** On `SIGTERM` the server stops accepting connections, finishes running requests (a grace period), and exits. A rollback plan states which migrations are reversible and how to return to the previous image.

```mermaid
flowchart LR
  A["Release 1: expand (add nullable column)"] --> B["Release 2: write both, backfill in batches"]
  B --> C["Release 3: read the new column"]
  C --> D["Release 4: contract (NOT NULL, drop old column)"]
```

{{< part "code" "A zero-downtime change, step by step" >}}

### The scenario

The `Customer` table has a single `full_name` column. The goal is to split it into `first_name` and `last_name`, with `NOT NULL` at the end. A naive migration that adds the two columns as required and drops `full_name` would fail on a table with rows and would break the old code. The demonstration builds a real project on disk, with migrations applied in the order of four releases. At each release a copy of the old code (as a function) tries to read and write the table, to prove that the schema stays compatible.

```python {output=auto}
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "people" / "migrations").mkdir(parents=True)
(project / "people" / "__init__.py").write_text("")
(project / "people" / "migrations" / "__init__.py").write_text("")

def write(name, source):
    (project / name).write_text(textwrap.dedent(source))

write("settings.py", """
    SECRET_KEY = "demo"
    USE_TZ = True
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    INSTALLED_APPS = ["people"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": "db.sqlite3"}}
""")
write("people/models.py", """
    from django.db import models

    class Customer(models.Model):
        full_name = models.CharField(max_length=100)
""")
write("people/migrations/0001_initial.py", """
    from django.db import migrations, models

    class Migration(migrations.Migration):
        initial = True
        dependencies = []
        operations = [migrations.CreateModel(name="Customer", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("full_name", models.CharField(max_length=100)),
        ])]
""")

def manage(*args):
    env = {**os.environ, "PYTHONPATH": str(project), "DJANGO_SETTINGS_MODULE": "settings"}
    result = subprocess.run([sys.executable, "-m", "django", *args], cwd=project, env=env, capture_output=True, text=True)
    return (result.stdout + result.stderr).strip()

def run(code):
    env = {**os.environ, "PYTHONPATH": str(project), "DJANGO_SETTINGS_MODULE": "settings"}
    script = "import django; django.setup()\n" + textwrap.dedent(code)
    result = subprocess.run([sys.executable, "-c", script], cwd=project, env=env, capture_output=True, text=True)
    return (result.stdout + result.stderr).strip()

print(manage("migrate", "-v", "0") or "release 0: table created")
print(run("""
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.executemany("INSERT INTO people_customer (full_name) VALUES (%s)", [("Ada Lovelace",), ("Alan Turing",), ("Grace Brewster Hopper",), ("Madonna",)])
    print("rows:", 4)
"""))
```

### Release 1: expand

Both new columns are added as **nullable**, so the old code, which does not know about them, keeps working. The old code is a plain `INSERT` that lists only `full_name`.

```python {cont=true}
write("people/models.py", """
    from django.db import models

    class Customer(models.Model):
        full_name = models.CharField(max_length=100)
        first_name = models.CharField(max_length=50, null=True, blank=True)
        last_name = models.CharField(max_length=50, null=True, blank=True)
""")
write("people/migrations/0002_expand_names.py", """
    from django.db import migrations, models

    class Migration(migrations.Migration):
        dependencies = [("people", "0001_initial")]
        operations = [
            migrations.AddField("customer", "first_name", models.CharField(max_length=50, null=True, blank=True)),
            migrations.AddField("customer", "last_name", models.CharField(max_length=50, null=True, blank=True)),
        ]
""")
print(manage("makemigrations", "--check", "--dry-run"))
print(manage("migrate", "-v", "0") or "0002 applied")

OLD_CODE_WRITE = """
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute("INSERT INTO people_customer (full_name) VALUES (%s)", ["Old Code Writes This"])
        cursor.execute("SELECT full_name FROM people_customer ORDER BY id DESC LIMIT 1")
        print("old code still works:", cursor.fetchone()[0])
"""
print(run(OLD_CODE_WRITE))
```

### Release 2: dual write and a batched backfill

New code writes all three columns. A data migration then fills the existing rows. It runs in **batches by primary key**, uses `update` on a small range, and is **idempotent**: it only touches rows where the new columns are still empty, so it can be stopped and restarted. A hardcoded reverse (`RunPython.noop`) makes the migration reversible. In production on a big table you would run this from a management command or a job instead of the migration itself, so that the deploy does not wait for it.

```python {cont=true}
write("people/migrations/0003_backfill_names.py", """
    from django.db import migrations

    BATCH = 2

    def split(full_name):
        first, _, last = full_name.strip().rpartition(" ")
        return (first, last) if first else (full_name.strip(), "")

    def backfill(apps, schema_editor):
        Customer = apps.get_model("people", "Customer")
        last_id = 0
        while True:
            batch = list(Customer.objects.filter(pk__gt=last_id, first_name__isnull=True).order_by("pk")[:BATCH])
            if not batch:
                break
            for customer in batch:
                customer.first_name, customer.last_name = split(customer.full_name)
            Customer.objects.bulk_update(batch, ["first_name", "last_name"])
            last_id = batch[-1].pk

    class Migration(migrations.Migration):
        dependencies = [("people", "0002_expand_names")]
        operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
""")
print(manage("migrate", "-v", "0") or "0003 applied")
print(run("""
    from people.models import Customer
    for row in Customer.objects.order_by("pk").values_list("full_name", "first_name", "last_name"):
        print(row)
"""))
```

### Release 3: the rows that old code keeps writing

While release 2 is rolling out, old processes still insert rows with only `full_name`. The backfill must be run once more after the last old process is gone, and the idempotent filter makes that safe. The second run only touches the row that the old code wrote.

```python {cont=true}
print(run("""
    from people.models import Customer
    Customer.objects.create(full_name="Late Old Writer")
    print("rows missing the new columns:", Customer.objects.filter(first_name__isnull=True).count())
"""))
print(manage("migrate", "people", "0002", "-v", "0") or "reverted to 0002 (backfill reversed as a no-op, data kept)")
print(manage("migrate", "people", "-v", "0") or "re-applied 0003")
print(run("""
    from people.models import Customer
    print("rows missing the new columns after re-running:", Customer.objects.filter(first_name__isnull=True).count())
"""))
```

### Release 4: contract

Now that every row has the new columns, the strict version of the schema can be enforced: the columns become `NOT NULL`, and the old column is removed. A last guard runs `AlterField` only after a check that nothing is left behind. In a real PostgreSQL deployment you would add a `CHECK (first_name IS NOT NULL) NOT VALID` constraint first, validate it, and only then set `NOT NULL`, so that the table lock is short.

```python {cont=true}
write("people/models.py", """
    from django.db import models

    class Customer(models.Model):
        first_name = models.CharField(max_length=50)
        last_name = models.CharField(max_length=50, blank=True, default="")
""")
write("people/migrations/0004_contract_names.py", """
    from django.db import migrations, models

    def refuse_if_unfilled(apps, schema_editor):
        Customer = apps.get_model("people", "Customer")
        missing = Customer.objects.filter(first_name__isnull=True).count()
        if missing:
            raise RuntimeError(f"{missing} rows still have no first_name: run the backfill before contracting")

    class Migration(migrations.Migration):
        dependencies = [("people", "0003_backfill_names")]
        operations = [
            migrations.RunPython(refuse_if_unfilled, migrations.RunPython.noop),
            migrations.AlterField("customer", "first_name", models.CharField(max_length=50)),
            migrations.AlterField("customer", "last_name", models.CharField(max_length=50, blank=True, default="")),
            migrations.RemoveField("customer", "full_name"),
        ]
""")
print(manage("migrate", "-v", "0") or "0004 applied")
print(run("""
    from people.models import Customer
    for row in Customer.objects.order_by("pk").values_list("first_name", "last_name"):
        print(row)
"""))
print(manage("makemigrations", "--check", "--dry-run"))
```

### Check what a migration will do before running it

`sqlmigrate` prints the SQL, and you can read it for lock-heavy statements. `showmigrations` shows what is applied. In CI, `makemigrations --check` fails when a model change has no migration.

```python {cont=true}
print(manage("sqlmigrate", "people", "0002").replace("\n\n", "\n"))
print(manage("showmigrations", "people"))
```

```text {filename="Output"}
release 0: table created
rows: 4
No changes detected
0002 applied
old code still works: Old Code Writes This
0003 applied
('Ada Lovelace', 'Ada', 'Lovelace')
('Alan Turing', 'Alan', 'Turing')
('Grace Brewster Hopper', 'Grace Brewster', 'Hopper')
('Madonna', 'Madonna', '')
('Old Code Writes This', 'Old Code Writes', 'This')
rows missing the new columns: 1
reverted to 0002 (backfill reversed as a no-op, data kept)
re-applied 0003
rows missing the new columns after re-running: 0
0004 applied
('Ada', 'Lovelace')
('Alan', 'Turing')
('Grace Brewster', 'Hopper')
('Madonna', '')
('Old Code Writes', 'This')
('Late Old', 'Writer')
No changes detected
BEGIN;
--
-- Add field first_name to customer
--
ALTER TABLE "people_customer" ADD COLUMN "first_name" varchar(50) NULL;
--
-- Add field last_name to customer
--
ALTER TABLE "people_customer" ADD COLUMN "last_name" varchar(50) NULL;
COMMIT;
people
 [X] 0001_initial
 [X] 0002_expand_names
 [X] 0003_backfill_names
 [X] 0004_contract_names
```

### Production configuration for the process (not run)

These files are illustrative, because they need an image build and a server. The Dockerfile builds once, runs as a non-root user and starts Gunicorn. The deploy step runs `migrate` first, then rolls out the new image, and the start command sets the worker count, a timeout and a graceful shutdown.

```text {filename="Dockerfile"}
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN DJANGO_SETTINGS_MODULE=config.settings.build python manage.py collectstatic --noinput
RUN useradd --create-home app && chown -R app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/livez/')"
CMD ["gunicorn", "config.asgi:application", "-k", "uvicorn.workers.UvicornWorker", \
     "--workers", "3", "--timeout", "30", "--graceful-timeout", "30", "--max-requests", "1000", "--max-requests-jitter", "100", "--bind", "0.0.0.0:8000"]
```

```text {filename="release.sh"}
set -euo pipefail
python manage.py check --deploy --fail-level WARNING   # configuration gate
python manage.py migrate --noinput                      # one process, before the new code starts
# then roll out the new image; readiness (/readyz/) gates the traffic
```

### Read the results

- The first four rows existed before the change. The old code, which only knows `full_name`, kept working after the expand release, because the new columns were nullable.
- The backfill split `Grace Brewster Hopper` into first name `Grace Brewster` and last name `Hopper`, and gave `Madonna` an empty last name, using only the rows where `first_name` was still `NULL`, two at a time. That is a design decision: names do not always split cleanly, so a real project stores a display name or lets the user enter both parts.
- The row written by old code after the backfill showed up as missing, and re-running the idempotent migration filled it. This is why the backfill has to run again once the last old process is gone, and why the contract migration refuses to run while any row is unfilled.
- After the contract release the columns were required, `full_name` was gone, and `makemigrations --check` reported no pending model changes.
- `sqlmigrate` printed the SQL for the expand step, which you can read for lock-heavy statements before it runs.

{{< part "ops" "Running deployments safely" >}}

- **Make migrations a separate, single step.** Run `migrate` once per release from a job or release command, and not in every container at start-up. Take a database backup or snapshot first for risky releases, and know how long the migration takes on a copy of production data.
- **Review the SQL.** `sqlmigrate` for each new migration, and use a linter such as `django-migration-linter` or `squawk` in CI to flag unsafe operations (a required column without default, a blocking index, a rename or a type change). Rule of thumb: renaming a column or table is a multi-release change, not one operation.
- **Set timeouts on migrations.** Use `SET lock_timeout = '5s'` and `statement_timeout` in the migration connection, so that a blocked migration fails and retries instead of freezing the application. Retry it when traffic is quieter.
- **Backfill outside the request path.** Use a management command or a task with batches, a sleep between batches, progress logging and restartability. Watch replication lag and the lock monitor while it runs.
- **Keep migrations reversible, but plan forward fixes.** A reverse that drops a column also drops its data, so in practice a bad release is usually fixed with a new release. Only the contract step is irreversible, which is why it runs last, after a stable period.
- **Size the server on purpose.** A common start is `2 × cores + 1` sync workers for a WSGI app, or one worker per core with async views, then adjust with load tests. Set `--timeout` above your slowest legitimate request and below the load balancer's timeout. Use `--max-requests` with jitter to limit the effect of memory leaks, and put a reverse proxy (nginx, a cloud load balancer) in front to buffer slow clients.
- **Shut down gracefully.** The orchestrator sends `SIGTERM`, readiness turns false, in-flight requests finish within the grace period, and then the process exits. A termination grace period shorter than the longest request kills requests mid-flight. Long work belongs in a task queue.
- **Serve static files from a CDN or WhiteNoise**, with `ManifestStaticFilesStorage` or `CompressedManifestStaticFilesStorage` so that file names change when content changes. Run `collectstatic` in the image build, and keep the previous release's files available during the rollout so that old pages can still load their assets.
- **Gate every release.** Run `check --deploy`, the test suite, `makemigrations --check` and a build of the image in CI. Promote the same image through environments, deploy gradually (canary or a rolling update) and watch error rate and latency against the previous version, with an automatic or one-command rollback.
- **Write the runbook.** Who deploys, how to roll back, which migrations are irreversible, who to call. Practice a rollback at least once.

| Symptom | Likely cause | First action |
|---|---|---|
| Site hangs during `migrate` | The migration waits for a lock behind a long transaction, and new queries queue behind it | Cancel it, set `lock_timeout`, find and end the long transaction, retry |
| Old pods crash right after the migration | The schema change was not backward compatible | Roll back the code only if the change was additive, otherwise ship a forward fix, and split the change next time |
| `migrate` fails on production but passed in CI | Real data violates the new constraint, or a table is much bigger | Test on a copy of production, add a pre-check like `refuse_if_unfilled` |
| 502 errors during every deploy | Requests killed at shutdown, or traffic sent to instances that are not ready | Add readiness checks, a grace period and a pre-stop delay, and avoid killing workers on a short timeout |
| Pages lose their CSS after a deploy | Old HTML points to static files that the new release no longer has | Keep hashed files from the last release, or serve from a CDN with long-lived objects |

{{< part "impact" "What you can do now" >}}

- Split a risky schema change into expand, backfill and contract releases, so that old and new code both work at each step.
- Write idempotent, batched data migrations, and add guards before irreversible steps.
- Read migration SQL for locks, and set timeouts and gates in CI.
- Build a container image, run migrations as a separate step, size the application server and shut down gracefully.

{{< callout type="exercise" title="Exercise: Rename a column safely" >}}
In a temporary project with one app `shop` and a model `Product(title)`, rename `title` to `name` using expand and contract. Write three migrations on disk: `0002` adds a nullable `name` column, `0003` copies `title` into `name` in batches of 2 with an idempotent filter (`RunPython` with a no-op reverse), and `0004` makes `name` required and removes `title`. Apply `0001` first and insert three products with raw SQL, then apply the rest and assert that every product has its name copied, that `title` no longer exists in the table and that `makemigrations --check` reports no changes after you update `models.py`.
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
(project / "shop" / "migrations").mkdir(parents=True)
(project / "shop" / "__init__.py").write_text("")
(project / "shop" / "migrations" / "__init__.py").write_text("")

def write(name, source):
    (project / name).write_text(textwrap.dedent(source))

write("settings.py", """
    SECRET_KEY = "demo"
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    INSTALLED_APPS = ["shop"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": "db.sqlite3"}}
""")
write("shop/models.py", """
    from django.db import models

    class Product(models.Model):
        title = models.CharField(max_length=80)
""")
write("shop/migrations/0001_initial.py", """
    from django.db import migrations, models

    class Migration(migrations.Migration):
        initial = True
        dependencies = []
        operations = [migrations.CreateModel("Product", [
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("title", models.CharField(max_length=80)),
        ])]
""")

def run(*args, code=None):
    env = {**os.environ, "PYTHONPATH": str(project), "DJANGO_SETTINGS_MODULE": "settings"}
    command = [sys.executable, "-m", "django", *args] if code is None else [sys.executable, "-c", "import django; django.setup()\n" + textwrap.dedent(code)]
    result = subprocess.run(command, cwd=project, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout.strip()

run("migrate", "shop", "0001", "-v", "0")
run(code="""
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.executemany("INSERT INTO shop_product (title) VALUES (%s)", [("Pen",), ("Ink",), ("Paper",)])
""")
write("shop/migrations/0002_add_name.py", """
    from django.db import migrations, models

    class Migration(migrations.Migration):
        dependencies = [("shop", "0001_initial")]
        operations = [migrations.AddField("product", "name", models.CharField(max_length=80, null=True))]
""")
write("shop/migrations/0003_copy_name.py", """
    from django.db import migrations

    def copy(apps, schema_editor):
        Product = apps.get_model("shop", "Product")
        last = 0
        while True:
            batch = list(Product.objects.filter(pk__gt=last, name__isnull=True).order_by("pk")[:2])
            if not batch:
                break
            for product in batch:
                product.name = product.title
            Product.objects.bulk_update(batch, ["name"])
            last = batch[-1].pk

    class Migration(migrations.Migration):
        dependencies = [("shop", "0002_add_name")]
        operations = [migrations.RunPython(copy, migrations.RunPython.noop)]
""")
write("shop/migrations/0004_contract.py", """
    from django.db import migrations, models

    class Migration(migrations.Migration):
        dependencies = [("shop", "0003_copy_name")]
        operations = [
            migrations.AlterField("product", "name", models.CharField(max_length=80)),
            migrations.RemoveField("product", "title"),
        ]
""")
write("shop/models.py", """
    from django.db import models

    class Product(models.Model):
        name = models.CharField(max_length=80)
""")
run("migrate", "-v", "0")
names = run(code="""
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute("SELECT name FROM shop_product ORDER BY id")
        print(",".join(row[0] for row in cursor.fetchall()))
        cursor.execute("PRAGMA table_info(shop_product)")
        print(",".join(row[1] for row in cursor.fetchall()))
""").splitlines()
assert names[0] == "Pen,Ink,Paper"
assert "title" not in names[1].split(",") and "name" in names[1].split(",")
run("makemigrations", "--check", "--dry-run")
```

</details>

{{< quiz id="dj64a" q="Why must a data backfill be idempotent and run in batches?" options="It can be stopped and restarted safely, and it avoids long locks on a big table|It runs faster on SQLite|Django requires it" answer="0" explain="Old code can keep writing unfilled rows during the rollout, and a huge single statement holds locks and floods replication. Small restartable batches avoid both." >}}

{{< quiz id="dj64b" q="Why run migrate as a separate release step and not at every container start?" options="Many instances would race to migrate, and the schema must change before the new code runs|Containers cannot reach the database at start|It is faster at start" answer="0" explain="A single controlled step, before the rollout, avoids concurrent migrations and lets you gate, time and monitor it." >}}

**Further reading**

- [Django documentation: Migrations](https://docs.djangoproject.com/en/stable/topics/migrations/), [Deployment checklist](https://docs.djangoproject.com/en/stable/howto/deployment/checklist/) and [Managing static files](https://docs.djangoproject.com/en/stable/howto/static-files/deployment/)
- [Django documentation: PostgreSQL specific operations](https://docs.djangoproject.com/en/stable/ref/contrib/postgres/operations/) (`AddIndexConcurrently`)
- [Gunicorn](https://gunicorn.org/) and [Uvicorn: Deployment](https://uvicorn.dev/deployment/)
- [PostgreSQL documentation: Explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html)
- Michael T. Nygard, *Release It!*, 2nd edition (Pragmatic Bookshelf, 2018).
- Jez Humble and David Farley, *Continuous Delivery* (Addison-Wesley, 2010).
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on encoding and evolution.
