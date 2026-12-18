---
title: "CLI Commands for Operations"
linkTitle: "CLI Commands for Operations"
description: "Write safe operational commands with Click and the flask CLI: app context, options, dry runs, confirmation, batching, exit codes and CLI runner tests."
weight: 4
---

{{< part "concept" "Operational work belongs in commands, not in routes" >}}

Every real application needs tasks that are not requests: create the first admin user, seed demo data, delete expired records, re-send failed emails, backfill a column, run a report. Putting these behind a hidden URL is a security problem, and running them in a shell with copy-pasted code is an operations problem. Flask integrates **Click**, a library for command-line interfaces, so that you can write each task as a command that runs with the app configured: `flask --app myapp users create ada`.

What the integration gives you:

- **Application context.** Commands registered with `@app.cli.command()` (or on a `Blueprint` or an `AppGroup`) run inside an app context, so `current_app`, `g` and the database extensions work.
- **Click features.** Typed options and arguments, `--help` text generated from docstrings, prompts, confirmations, `echo` for output, and exit codes.
- **Discovery.** `flask --help` lists your commands next to `routes` and `shell`, so the next engineer finds them.

A command that touches data in production needs more care than a route, because there is no user interface to catch mistakes. Good operational commands share a few properties:

- **Idempotent**: running it twice has the same effect as running it once (create-if-missing, delete-where-expired), so a retry after a failure is safe.
- **Dry-run first**: `--dry-run` prints what would change and exits. Destructive commands ask for `--yes` or a confirmation prompt.
- **Batched and resumable**: process rows in small batches, commit each batch, and print progress, so that a command that dies at row 900,000 can continue instead of starting again.
- **Honest exit codes**: `0` only if the work succeeded. A scheduler (cron, Kubernetes `CronJob`) uses the exit code to decide whether to alert.
- **Logged and auditable**: log who ran it, with which arguments and how many rows it affected.

Testing is built in: `app.test_cli_runner()` invokes a command in-process and returns its output and exit code, so commands are tested like any other code.

```mermaid
flowchart LR
  S["cron / CI / engineer"] --> F["flask --app myapp cleanup --days 30"]
  F --> A["create_app()"] --> X["app context"]
  X --> C["command: parse options, --dry-run, batches"]
  C --> E["exit code 0 / non-zero"]
```

{{< part "code" "A maintenance command group" >}}

### Commands with typed options

The `users` group has a command that creates a user (idempotently) and one that lists users. Options are typed, `--help` text comes from the docstring, and `click.echo` writes output. The "database" is a dictionary, so the example runs anywhere.

```python {output=auto}
import click
from flask import Flask, current_app
from flask.cli import AppGroup

app = Flask(__name__)
USERS = {}
users = AppGroup("users", help="Manage user accounts.")

@users.command("create")
@click.argument("name")
@click.option("--role", type=click.Choice(["viewer", "editor", "admin"]), default="viewer", show_default=True)
def create_user(name, role):
    """Create a user, or do nothing if the name already exists."""
    if name in USERS:
        click.echo(f"user {name} already exists")
        return
    USERS[name] = {"role": role, "active": True}
    click.echo(f"created {name} ({role})")

@users.command("list")
def list_users():
    """List all users."""
    for name, user in sorted(USERS.items()):
        click.echo(f"{name:8} {user['role']}")

app.cli.add_command(users)
runner = app.test_cli_runner()

for args in (["users", "create", "ada", "--role", "admin"], ["users", "create", "ada"], ["users", "create", "bob"], ["users", "list"]):
    result = runner.invoke(args=args)
    print(result.exit_code, result.output.strip().replace("\n", " | "))
print(runner.invoke(args=["users", "create", "eve", "--role", "root"]).output.strip().splitlines()[-1])
```

### Dry runs, confirmation and batching

A cleanup command removes inactive users older than N days. It defaults to doing nothing destructive: `--dry-run` reports, and the real run asks for confirmation unless `--yes` is given. Deletion happens in batches with progress output.

```python {cont=true}
USERS.update({f"old{n}": {"role": "viewer", "active": False, "age_days": 100 + n} for n in range(7)})
USERS["recent"] = {"role": "viewer", "active": False, "age_days": 3}

@app.cli.command("cleanup")
@click.option("--days", type=click.IntRange(min=1), default=30, show_default=True)
@click.option("--batch-size", type=click.IntRange(min=1), default=3)
@click.option("--dry-run", is_flag=True, help="Show what would be deleted.")
@click.option("--yes", is_flag=True, help="Do not ask for confirmation.")
def cleanup(days, batch_size, dry_run, yes):
    """Delete inactive users older than DAYS days."""
    doomed = [name for name, u in USERS.items() if not u["active"] and u.get("age_days", 0) > days]
    click.echo(f"{len(doomed)} user(s) match (inactive for more than {days} days)")
    if dry_run or not doomed:
        return
    if not yes:
        click.confirm("Delete them?", abort=True)
    deleted = 0
    for start in range(0, len(doomed), batch_size):
        for name in doomed[start:start + batch_size]:
            del USERS[name]
        deleted += len(doomed[start:start + batch_size])
        click.echo(f"  deleted {deleted}/{len(doomed)}")
    current_app.logger.info("cleanup deleted %s users", deleted)

print(runner.invoke(args=["cleanup", "--dry-run"]).output.strip().replace("\n", " | "), "| users:", len(USERS))
declined = runner.invoke(args=["cleanup"], input="n\n")
print("declined:", declined.exit_code, len(USERS))
done = runner.invoke(args=["cleanup", "--yes", "--batch-size", "3"])
print(done.exit_code, done.output.strip().replace("\n", " | "), "| users:", len(USERS))
print(runner.invoke(args=["cleanup", "--yes"]).output.strip())
```

### Failing loudly with exit codes

A command that cannot do its job must exit non-zero so that cron or a pipeline notices. `click.ClickException` prints a clean message and sets exit code 1, and `ctx.exit(code)` allows specific codes, for example `2` for "partial failure".

```python {cont=true}
@app.cli.command("export")
@click.argument("path", type=click.Path(dir_okay=False))
@click.option("--fail-on-empty", is_flag=True)
def export(path, fail_on_empty):
    """Export users to a CSV file."""
    if not USERS:
        if fail_on_empty:
            raise click.ClickException("nothing to export")
        click.echo("nothing to export")
        return
    lines = ["name,role"] + [f"{name},{u['role']}" for name, u in sorted(USERS.items())]
    from pathlib import Path
    Path(path).write_text("\n".join(lines) + "\n")
    click.echo(f"wrote {len(USERS)} rows to {Path(path).name}")

import tempfile
from pathlib import Path
target = str(Path(tempfile.mkdtemp()) / "users.csv")
ok = runner.invoke(args=["export", target])
print(ok.exit_code, ok.output.strip(), "|", Path(target).read_text().splitlines())
USERS.clear()
bad = runner.invoke(args=["export", target, "--fail-on-empty"])
print(bad.exit_code, bad.output.strip())
```

### The real command line

The same app is available to the real `flask` executable. A small module is written to disk, and `python -m flask` runs `routes` and a custom command in a subprocess, which is how cron or a container would run them.

```python {cont=true}
import subprocess, sys, textwrap, os
module = Path(tempfile.mkdtemp())
(module / "demo_app.py").write_text(textwrap.dedent("""
    import click
    from flask import Flask

    app = Flask(__name__)

    @app.get("/ping")
    def ping():
        return "pong"

    @app.cli.command("hello")
    @click.argument("who")
    def hello(who):
        click.echo(f"hello {who}")
"""))
env = {**os.environ, "PYTHONPATH": str(module)}
for args in (["routes"], ["hello", "world"], ["hello"]):
    result = subprocess.run([sys.executable, "-m", "flask", "--app", "demo_app", *args], env=env, capture_output=True, text=True)
    lines = (result.stdout or result.stderr).strip().splitlines()
    print(result.returncode, " | ".join(l.strip() for l in lines if l.strip() and not l.startswith("---") and "Usage" not in l)[:120])
```

```text {filename="Output"}
0 created ada (admin)
0 user ada already exists
0 created bob (viewer)
0 ada      admin | bob      viewer
Error: Invalid value for '--role': 'root' is not one of 'viewer', 'editor', 'admin'.
7 user(s) match (inactive for more than 30 days) | users: 10
declined: 1 10
0 7 user(s) match (inactive for more than 30 days) |   deleted 3/7 |   deleted 6/7 |   deleted 7/7 | users: 3
0 user(s) match (inactive for more than 30 days)
0 wrote 3 rows to users.csv | ['name,role', 'ada,admin', 'bob,viewer', 'recent,viewer']
1 Error: nothing to export
0 Endpoint  Methods  Rule | ping      GET      /ping | static    GET      /static/<path:filename>
0 hello world
2 Try 'python -m flask hello --help' for help. | Error: Missing argument 'WHO'.
```

### Read the results

- Creating `ada` twice gave one `created` and one `already exists` message, both with exit code 0. That is idempotency. `--role root` was rejected by `click.Choice` before the command body ran.
- The dry run reported seven matches and changed nothing. Declining the prompt exited non-zero (aborted) and left every user in place. The confirmed run deleted in batches of three (`3/7`, `6/7`, `7/7`) and a second run found nothing, so it was safe to repeat.
- A normal export returned `0` and wrote rows. With `--fail-on-empty` the command printed `Error: nothing to export` and exited with `1`.
- The real CLI listed the route table, ran the custom command, and reported a usage error (exit code `2`) for the missing argument.

{{< part "ops" "Running commands safely in production" >}}

- **Treat commands as production code.** Review them, test them with `test_cli_runner`, and keep them in version control. A one-off script pasted into a shell has no review, no tests and no history.
- **Run them from the same image as the app**, with the same environment, so that the command sees the same configuration and code. In Kubernetes, use a `Job` for one-offs and a `CronJob` for schedules, with `restartPolicy` and `activeDeadlineSeconds` set.
- **Prevent overlap.** Two copies of a cleanup job running together can deadlock or double-process. Use a lock (a database advisory lock, `SELECT ... FOR UPDATE SKIP LOCKED`, or the scheduler's `concurrencyPolicy: Forbid`).
- **Log and alert on failures.** The exit code is the contract with your scheduler. Send the output to your log system, record counts and duration, and alert when a daily job has not succeeded for a day.
- **Gate dangerous commands.** Require `--yes` or an environment-specific confirmation (type the environment name) for destructive actions, and use a read-only database role for report commands.
- **Do not put secrets on the command line.** Arguments appear in `ps` output and shell history. Read secrets from the environment or a prompt with `hide_input=True`.
- **Long jobs need heartbeats.** Print progress, set timeouts, and make them resumable by remembering the last processed id.

| Symptom | Likely cause | First action |
|---|---|---|
| `Error: Could not locate a Flask application` | Missing `--app` or `FLASK_APP`, or an import error | Pass `--app module:create_app()`, and read the import traceback |
| `RuntimeError: Working outside of application context` in a command | A plain Click command, not registered through `app.cli` | Use `@app.cli.command()` or `with_appcontext` |
| The scheduled job "succeeds" but did nothing | The command swallowed an error and returned 0 | Raise `ClickException`, return a non-zero code |
| Two runs corrupt data | No lock and no idempotency | Add a lock, make the operation safe to repeat |

{{< part "impact" "What you can do now" >}}

- Write typed, documented commands that run inside the application context.
- Make operational commands safe: idempotent, dry-run first, confirmed, batched and with honest exit codes.
- Test commands in-process, and run them from schedulers with locking and alerts.

{{< callout type="exercise" title="Exercise: A purge command" >}}
Create a Flask app with a list `TOKENS` of dictionaries `{"id": n, "expired": bool}` (ten tokens, the even ids expired). Add a command `purge` with `--dry-run` and `--limit` (an integer, default 100) that removes expired tokens up to the limit, prints `removed N` (or `would remove N` for a dry run), and exits with a non-zero code if `--limit` is below 1. Check with the CLI runner that a dry run changes nothing, that `--limit 2` removes only two, that a second full run removes the remaining expired ones, and that `--limit 0` exits non-zero.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import click
from flask import Flask

app = Flask(__name__)
TOKENS = [{"id": n, "expired": n % 2 == 0} for n in range(10)]

@app.cli.command("purge")
@click.option("--dry-run", is_flag=True)
@click.option("--limit", type=click.IntRange(min=1), default=100)
def purge(dry_run, limit):
    victims = [t for t in TOKENS if t["expired"]][:limit]
    if dry_run:
        click.echo(f"would remove {len(victims)}")
        return
    for token in victims:
        TOKENS.remove(token)
    click.echo(f"removed {len(victims)}")

runner = app.test_cli_runner()
dry = runner.invoke(args=["purge", "--dry-run"])
assert dry.output.strip() == "would remove 5" and len(TOKENS) == 10
assert runner.invoke(args=["purge", "--limit", "2"]).output.strip() == "removed 2" and len(TOKENS) == 8
assert runner.invoke(args=["purge"]).output.strip() == "removed 3" and len(TOKENS) == 5
assert runner.invoke(args=["purge", "--limit", "0"]).exit_code != 0
```

</details>

{{< quiz id="fl24a" q="Why should a cleanup command support --dry-run and be idempotent?" options="You can preview the effect, and a retry after a failure is safe|It runs faster|Click requires both" answer="0" explain="Operational commands run without a safety net of a UI. Previewing and repeat-safety prevent most mistakes." >}}

{{< quiz id="fl24b" q="How does a scheduler know that a Flask command failed?" options="Through a non-zero exit code|By reading the log text|It cannot" answer="0" explain="Exit codes are the contract. A command that catches an error and returns 0 hides failures from cron and Kubernetes." >}}

**Further reading**

- [Flask documentation: Command Line Interface](https://flask.palletsprojects.com/en/stable/cli/)
- [Click documentation](https://click.palletsprojects.com/)
- [Kubernetes documentation: CronJob](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/)
- Betsy Beyer et al., eds., *Site Reliability Engineering* (O'Reilly, 2016), the chapter on distributed periodic scheduling. Free at [sre.google](https://sre.google/sre-book/distributed-periodic-scheduling/).
- Eric S. Raymond, *The Art of Unix Programming* (Addison-Wesley, 2003), on command-line conventions.
- Jez Humble and David Farley, *Continuous Delivery* (Addison-Wesley, 2010), on repeatable, automated operations.
