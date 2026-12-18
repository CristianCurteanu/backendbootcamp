---
title: "Migrations with Flask-Migrate"
linkTitle: "Migrations with Flask-Migrate"
description: "Version your schema with Alembic through Flask-Migrate: autogenerate and review, handle renames and data moves, check drift, generate offline SQL and roll back."
weight: 3
---

{{< part "concept" "A migration is code that must be reviewed" >}}

`db.create_all()` creates tables that do not exist, and never alters one that does. As soon as production holds data, you need **migrations**: an ordered, versioned list of schema changes that every environment applies in the same order. For SQLAlchemy that tool is **Alembic**, and **Flask-Migrate** wires it into the `flask` command as `flask db ...`.

Day to day you use five commands:

- `flask db init` creates the `migrations/` folder once (configuration, `env.py`, a `versions/` folder).
- `flask db migrate -m "message"` compares your models with the database and writes a new revision file. This is **autogenerate**.
- `flask db upgrade` applies pending revisions, `flask db downgrade` reverts them.
- `flask db current`, `history` and `heads` show where a database is and what exists.
- `flask db check` fails if the models and the migrations disagree, which is a good CI gate.

The most important sentence in this lesson is: **autogenerate is a draft, not an answer.** It detects added and removed tables and columns, type and nullability changes, indexes and (with names) constraints. It does **not** detect renames, which look like a drop plus an add, and a drop deletes the data. It does not move data, does not know about your production table sizes, and it can miss changes to server defaults, check constraints without names and some enum changes. Always read the generated file and edit it.

Two practical settings make migrations dependable:

- **A naming convention** for constraints and indexes on `MetaData(naming_convention=...)`. Without it, a unique constraint has no name, and Alembic cannot drop it later on most databases.
- **Batch mode for SQLite.** SQLite cannot `ALTER` most things, so Alembic copies the table (`batch_alter_table`). Flask-Migrate turns this on for SQLite, so the same migration works in development and on PostgreSQL.

For deployments, migrations must obey the same **expand and contract** discipline as in any language (see the safe-migrations lesson of the Django tutorial for the full sequence): add nullable columns first, backfill, then tighten, and run migrations as a separate release step.

```mermaid
flowchart LR
  M["edit models"] --> G["flask db migrate (autogenerate draft)"]
  G --> R["review and edit the revision file"]
  R --> U["flask db upgrade (dev, CI, staging)"]
  U --> C["flask db check in CI"]
  C --> P["release step: upgrade in production"]
```

{{< part "code" "Three revisions on a real project" >}}

### A project on disk and the first revision

The demo creates a small project with a factory, a naming convention and a `User` model, then runs the real `flask db` commands in a subprocess. A helper prints only stable lines, since revision ids are random.

```python {output=auto}
import os
import re
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())

def write_models(body):
    (project / "app.py").write_text(textwrap.dedent('''
        from flask import Flask
        from flask_migrate import Migrate
        from flask_sqlalchemy import SQLAlchemy
        from sqlalchemy import MetaData, String
        from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

        class Base(DeclarativeBase):
            metadata = MetaData(naming_convention={
                "ix": "ix_%(column_0_label)s", "uq": "uq_%(table_name)s_%(column_0_name)s",
                "ck": "ck_%(table_name)s_%(constraint_name)s", "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
                "pk": "pk_%(table_name)s"})

        db = SQLAlchemy(model_class=Base)
        migrate = Migrate()

        def create_app():
            app = Flask(__name__)
            app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + str(__import__("pathlib").Path(__file__).with_name("app.db"))
            db.init_app(app)
            migrate.init_app(app, db)
            return app

    ''') + textwrap.dedent(body))

def flask(*args):
    env = {**os.environ, "PYTHONPATH": str(project)}
    result = subprocess.run([sys.executable, "-m", "flask", "--app", "app:create_app", *args], cwd=project, env=env, capture_output=True, text=True)
    return result.returncode, (result.stdout + result.stderr)

def sql(query):
    import sqlite3
    with sqlite3.connect(project / "app.db") as conn:
        return conn.execute(query).fetchall()

def revision_body(index=-1):
    files = sorted((project / "migrations" / "versions").glob("*.py"), key=lambda p: p.stat().st_mtime_ns)
    text = files[index].read_text()
    upgrade = text.split("def upgrade():")[1].split("def downgrade():")[0]
    return files[index], "\n".join(line.rstrip() for line in upgrade.strip().splitlines() if not line.strip().startswith("#"))

write_models('''
    class User(db.Model):
        id: Mapped[int] = mapped_column(primary_key=True)
        name: Mapped[str] = mapped_column(String(60))
''')
print(flask("db", "init")[0], flask("db", "migrate", "-m", "create user")[0], flask("db", "upgrade")[0])
print(revision_body()[1])
print(sql("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"))
```

### Add a column and read the diff

The second revision adds a nullable `email`. Autogenerate writes the `batch_alter_table` call, which works on SQLite and PostgreSQL. A named unique constraint is added in the model, and the convention names it.

```python {cont=true}
write_models('''
    class User(db.Model):
        id: Mapped[int] = mapped_column(primary_key=True)
        name: Mapped[str] = mapped_column(String(60))
        email: Mapped[str | None] = mapped_column(String(120), unique=True)
''')
sql_conn = __import__("sqlite3").connect(project / "app.db")
sql_conn.executemany("INSERT INTO user (name) VALUES (?)", [("Ada",), ("Grace",)]); sql_conn.commit(); sql_conn.close()
print(flask("db", "migrate", "-m", "add email")[0], flask("db", "upgrade")[0])
print(revision_body()[1])
print(sql("SELECT sql FROM sqlite_master WHERE name = 'user'")[0][0].replace("\n", " ").replace("\t", ""))
```

### The rename trap

Renaming `name` to `full_name` in the model makes autogenerate write **drop and add**, which would delete the names. The fix is to edit the revision to use `alter_column(new_column_name=...)`, so that data survives.

```python {cont=true}
write_models('''
    class User(db.Model):
        id: Mapped[int] = mapped_column(primary_key=True)
        full_name: Mapped[str] = mapped_column(String(60))
        email: Mapped[str | None] = mapped_column(String(120), unique=True)
''')
flask("db", "migrate", "-m", "rename name")
path, draft = revision_body()
print("autogenerate drafted:", re.findall(r"batch_op\.(\w+)", draft))

text = path.read_text()
start, end = text.index("def upgrade():"), text.index("def downgrade():")
fixed_upgrade = '''def upgrade():
    with op.batch_alter_table("user", schema=None) as batch_op:
        batch_op.alter_column("name", new_column_name="full_name", existing_type=sa.String(length=60), existing_nullable=False)


'''
fixed_downgrade = '''def downgrade():
    with op.batch_alter_table("user", schema=None) as batch_op:
        batch_op.alter_column("full_name", new_column_name="name", existing_type=sa.String(length=60), existing_nullable=False)
'''
path.write_text(text[:start] + fixed_upgrade + fixed_downgrade)
print(flask("db", "upgrade")[0], sql("SELECT full_name FROM user ORDER BY id"))
```

### Check, roll back, and read the history

`db check` confirms that the models and the migrations agree. A downgrade runs the reverse of the edited revision, and the data is preserved. `--sql` prints the SQL without touching a database, which a DBA can review.

```python {cont=true}
code, text = flask("db", "check")
print("check:", code, [line for line in text.splitlines() if "No new upgrade" in line])
print("downgrade:", flask("db", "downgrade")[0], [col[1] for col in sql("PRAGMA table_info(user)")], sql("SELECT name FROM user ORDER BY id"))
print("upgrade:", flask("db", "upgrade")[0], [col[1] for col in sql("PRAGMA table_info(user)")])
history = flask("db", "history")[1]
print("revisions:", len(re.findall(r"-> ", history)), "| current is head:", "(head)" in flask("db", "current")[1])
offline = flask("db", "upgrade", "base:head", "--sql")[1]
print([line for line in offline.splitlines() if line.startswith(("CREATE TABLE", "ALTER", "INSERT INTO alembic"))][:2])
```

### A data migration

Moving data belongs in a migration too, written with plain SQL or lightweight table objects, never with your real models (they change over time). This step adds a revision that normalizes e-mail addresses.

```python {cont=true}
flask("db", "revision", "-m", "lowercase emails")
path = sorted((project / "migrations" / "versions").glob("*lowercase_emails.py"))[0]
text = path.read_text().replace("def upgrade():\n    pass", 'def upgrade():\n    op.execute("UPDATE user SET email = lower(email) WHERE email IS NOT NULL")', 1)
path.write_text(text)
conn = __import__("sqlite3").connect(project / "app.db"); conn.execute("UPDATE user SET email = 'ADA@Example.COM' WHERE id = 1"); conn.commit(); conn.close()
print(flask("db", "upgrade")[0], sql("SELECT email FROM user ORDER BY id"))
```

```text {filename="Output"}
0 0 0
    op.create_table('user',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_user'))
    )
[('alembic_version',), ('user',)]
0 0
    with op.batch_alter_table('user', schema=None) as batch_op:
        batch_op.add_column(sa.Column('email', sa.String(length=120), nullable=True))
        batch_op.create_unique_constraint(batch_op.f('uq_user_email'), ['email'])

CREATE TABLE "user" ( id INTEGER NOT NULL,  name VARCHAR(60) NOT NULL,  email VARCHAR(120),  CONSTRAINT pk_user PRIMARY KEY (id),  CONSTRAINT uq_user_email UNIQUE (email) )
autogenerate drafted: ['add_column', 'drop_column']
0 [('Ada',), ('Grace',)]
check: 0 ['No new upgrade operations detected.']
downgrade: 0 ['id', 'name', 'email'] [('Ada',), ('Grace',)]
upgrade: 0 ['id', 'full_name', 'email']
revisions: 3 | current is head: True
['CREATE TABLE alembic_version (', 'CREATE TABLE user (']
0 [('ada@example.com',), (None,)]
```

### Read the results

- The first revision created `user` and the `alembic_version` table that records which revision a database is at. The generated code is plain Alembic operations.
- The second revision wrote a `batch_alter_table` with `add_column` and a **named** unique constraint (`uq_user_email`). The constraint appears by name in the table definition, so a later migration can drop it.
- For the rename, autogenerate drafted `drop_column` and `add_column` operations, which would have destroyed the data. After the manual fix to `alter_column`, both names kept their rows. Downgrade restored the `name` column with the same data and upgrade applied the rename again.
- `db check` exited with 0 and reported `No new upgrade operations detected.`, the history had the expected number of revisions and the database was at the head. The offline `--sql` output shows the statements a DBA could review.
- The data migration lowered the mixed-case e-mail, using SQL and not the models.

{{< part "ops" "Migrations in a real pipeline" >}}

- **Run `flask db check` in CI**, and also run the whole chain on an empty database (`upgrade` to head) and, for important releases, on a restored copy of production, to catch long locks and data problems.
- **Run upgrades as a single release step**, not on every application start. Several instances racing to migrate is a classic cause of corrupted state. Use a Kubernetes `Job` or a release command, and keep the app on the old schema until it finishes.
- **Follow expand and contract.** A deploy has old and new code running together. Add columns as nullable, backfill in batches, and tighten constraints in a later release. Never rename or drop in the same release as the code change.
- **Know your database's locks.** On PostgreSQL, `CREATE INDEX CONCURRENTLY` needs `with op.get_context().autocommit_block():`, and `ALTER TABLE` takes locks, so set `lock_timeout`. Adding a `NOT NULL` column with a default may rewrite the table on older versions.
- **Don't edit applied revisions.** Once a revision has reached any shared environment, write a new one. Multiple developers creating revisions at once make **two heads**, and `flask db merge` joins them. CI should fail on multiple heads (`flask db heads`).
- **Keep migrations independent of model code.** Import nothing from `app.models`, because a later model change would alter an old migration's behavior. Use `sa.table(...)` for data work.
- **Back up before risky releases** and plan the rollback. Many downgrades lose data, so a "reversible" migration is not a safety net, and the real plan is a backup plus a fix-forward release.

| Symptom | Likely cause | First action |
|---|---|---|
| Autogenerate wants to drop a column you renamed | Renames are not detected | Edit the revision to use `alter_column(new_column_name=...)` |
| `Target database is not up to date` | The database is behind the revisions | Run `flask db upgrade`, then migrate |
| `Multiple head revisions are present` | Two branches of migrations | `flask db merge heads -m "merge"` |
| `ValueError: Constraint must have a name` | No naming convention | Add `naming_convention` to the metadata, and name existing constraints |
| Migration hangs in production | Waiting for a lock behind a long transaction | Set `lock_timeout`, find and end the blocker, retry |

{{< part "impact" "What you can do now" >}}

- Create, review, apply, check and roll back migrations with `flask db`.
- Recognize what autogenerate misses, and fix renames and data moves by hand.
- Name constraints so that they can be changed later, and use batch mode on SQLite.
- Gate releases with `db check`, a single-head rule and a separate migration step.

{{< callout type="exercise" title="Exercise: A migration with a backfill" >}}
In a temporary project with a factory app and Flask-Migrate (SQLite file database), create a model `Item(id, title)`, then init, migrate and upgrade. Insert two rows. Add a nullable `slug` column to the model and generate and apply the revision. Then create an empty revision (`flask db revision -m backfill`) and edit its `upgrade()` to set `slug = lower(replace(title, ' ', '-'))` where `slug IS NULL`. Apply it and assert that the slugs are correct, and that running `flask db check` exits with 0.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())

def models(extra=""):
    (project / "app.py").write_text(textwrap.dedent('''
        from pathlib import Path
        from flask import Flask
        from flask_migrate import Migrate
        from flask_sqlalchemy import SQLAlchemy
        from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

        class Base(DeclarativeBase):
            pass

        db = SQLAlchemy(model_class=Base)

        class Item(db.Model):
            id: Mapped[int] = mapped_column(primary_key=True)
            title: Mapped[str]
    ''') + extra + textwrap.dedent('''
        def create_app():
            app = Flask(__name__)
            app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + str(Path(__file__).with_name("app.db"))
            db.init_app(app)
            Migrate(app, db)
            return app
    '''))

def flask(*args):
    env = {**os.environ, "PYTHONPATH": str(project)}
    result = subprocess.run([sys.executable, "-m", "flask", "--app", "app:create_app", *args], cwd=project, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout + result.stderr

models()
flask("db", "init"); flask("db", "migrate", "-m", "items"); flask("db", "upgrade")
conn = sqlite3.connect(project / "app.db")
conn.executemany("INSERT INTO item (title) VALUES (?)", [("Hello World",), ("Flask Rocks",)]); conn.commit(); conn.close()
models("    slug: Mapped[str | None]\n")
flask("db", "migrate", "-m", "slug"); flask("db", "upgrade")
flask("db", "revision", "-m", "backfill")
path = sorted((project / "migrations" / "versions").glob("*backfill.py"))[0]
path.write_text(path.read_text().replace("def upgrade():\n    pass", 'def upgrade():\n    op.execute("UPDATE item SET slug = lower(replace(title, \' \', \'-\')) WHERE slug IS NULL")', 1))
flask("db", "upgrade")
conn = sqlite3.connect(project / "app.db")
assert conn.execute("SELECT slug FROM item ORDER BY id").fetchall() == [("hello-world",), ("flask-rocks",)]
conn.close()
flask("db", "check")
```

</details>

{{< quiz id="fl33a" q="Why is renaming a column dangerous with autogenerate?" options="It is detected as drop plus add, which deletes the data|It is not allowed in SQLite|It always locks the table forever" answer="0" explain="Alembic compares names, so a changed name looks like a removed column and a new one. Edit the revision to alter_column with new_column_name." >}}

{{< quiz id="fl33b" q="Why should migrations not import your model classes?" options="Models change over time, which would change the meaning of old migrations|Imports are slow|Models cannot be imported outside Flask" answer="0" explain="A migration must do the same thing forever. Use sa.table or SQL so later model edits cannot alter it." >}}

**Further reading**

- [Flask-Migrate documentation](https://flask-migrate.readthedocs.io/)
- [Alembic documentation: Tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html), [Autogenerate limitations](https://alembic.sqlalchemy.org/en/latest/autogenerate.html#what-does-autogenerate-detect-and-what-does-it-not-detect) and [Batch migrations](https://alembic.sqlalchemy.org/en/latest/batch.html)
- [SQLAlchemy documentation: Configuring Constraint Naming Conventions](https://docs.sqlalchemy.org/en/20/core/constraints.html#configuring-constraint-naming-conventions)
- Pramod J. Sadalage and Scott W. Ambler, *Refactoring Databases: Evolutionary Database Design* (Addison-Wesley, 2006).
- Jez Humble and David Farley, *Continuous Delivery* (Addison-Wesley, 2010), the chapter on managing data.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on encoding and evolution.
