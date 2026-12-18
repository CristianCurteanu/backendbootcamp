---
title: "Configuration and the Application Factory"
linkTitle: "Configuration and the App Factory"
description: "Build the app inside a factory function, layer configuration from defaults, files and environment variables, and fail fast when production settings are unsafe."
weight: 4
---

{{< part "concept" "A global app object is a test and deployment trap" >}}

The first Flask example you see creates `app = Flask(__name__)` at module level and decorates functions with it. That works for a script, but it fixes the configuration at import time, makes every test share one app, and invites circular imports (every module needs `app`, and `app` needs every module). The standard remedy is the **application factory**: a function `create_app(config=None)` that builds a new `Flask` object, loads configuration, initializes extensions, registers blueprints and returns the app. Every caller that needs an app, such as the server, a test or a CLI command, asks the factory for one with the configuration it needs.

Configuration is the second half of this lesson. Following **The Twelve-Factor App**, configuration that differs between deploys (database URL, secret keys, third-party credentials) lives in the **environment**, not in the code. In Flask, `app.config` is a dictionary that you fill in **layers**, where later layers win:

1. **Defaults in code** that are safe everywhere (`JSON_SORT_KEYS`, page sizes, timeouts).
2. **A config object or file** per environment (`app.config.from_object`, `from_file("config.toml", load=tomllib.load, text=False)`), kept in version control without secrets.
3. **Environment variables** with a prefix (`app.config.from_prefixed_env()` reads `FLASK_*`, and parses values as JSON, so `FLASK_DEBUG=true` becomes `True` and `FLASK_DB__POOL_SIZE=5` becomes `config["DB"]["POOL_SIZE"] = 5`).
4. **Explicit overrides** passed to the factory (tests use this).

Two rules prevent the most common production incidents. First, **validate configuration at start-up and fail fast**: a missing `SECRET_KEY` or a `DEBUG=True` in production should stop the process before it serves a request, not surface as a signed-cookie forgery weeks later. Second, **never log or expose secrets**, and keep them out of the repository and the container image. The *instance folder* (`app.instance_path`) is a place outside the package for files that should not be committed, such as a local SQLite file.

```mermaid
flowchart LR
  D["Defaults in code"] --> L["app.config"]
  F["config file per environment"] --> L
  E["FLASK_* environment variables"] --> L
  O["create_app(overrides)"] --> L
  L --> V{"validate"}
  V -->|"ok"| R["register extensions and blueprints"]
  V -->|"unsafe"| X["raise: process does not start"]
```

{{< part "code" "A factory with layered, validated configuration" >}}

### Configuration layers

The environment is patched inside the script so that the example does not depend on your shell. `from_prefixed_env` converts JSON-looking values, and double underscores create nested keys. A TOML file shows `from_file`.

```python {output=auto}
import os
import tempfile
import tomllib
from pathlib import Path

from flask import Flask

class Defaults:
    SECRET_KEY = None
    SQLALCHEMY_DATABASE_URI = "sqlite:///dev.db"
    PAGE_SIZE = 20
    DB = {"POOL_SIZE": 2}

folder = Path(tempfile.mkdtemp())
(folder / "production.toml").write_text('PAGE_SIZE = 50\nFEATURES = ["export", "audit"]\n')

os.environ.update({"FLASK_SECRET_KEY": "s3cret-from-env", "FLASK_DEBUG": "false", "FLASK_DB__POOL_SIZE": "10", "FLASK_PAGE_SIZE": "100"})

app = Flask(__name__)
app.config.from_object(Defaults)
print("defaults    :", app.config["PAGE_SIZE"], app.config["DB"])
app.config.from_file(folder / "production.toml", load=tomllib.load, text=False)
print("file        :", app.config["PAGE_SIZE"], app.config["FEATURES"])
app.config.from_prefixed_env()
print("environment :", app.config["PAGE_SIZE"], app.config["DB"], app.config["DEBUG"], type(app.config["PAGE_SIZE"]).__name__)
print("secret kept :", app.config["SECRET_KEY"] == "s3cret-from-env")
```

### Put it in a factory

The factory builds a fresh app each time, applies the layers and then overrides, and keeps the order explicit. Nothing happens at import time.

```python {cont=true}
def create_app(overrides=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Defaults)
    app.config.from_prefixed_env()
    if overrides:
        app.config.from_mapping(overrides)

    @app.get("/config")
    def show():
        return {"page_size": app.config["PAGE_SIZE"], "env": app.config.get("APP_ENV", "dev")}

    return app

first = create_app({"PAGE_SIZE": 5, "APP_ENV": "test"})
second = create_app()
print(first.test_client().get("/config").get_json(), second.test_client().get("/config").get_json())
print(first is second, first.config is second.config)
```

### Fail fast on unsafe production settings

A `validate_config` function runs at the end of the factory. It collects **all** problems, so one deploy attempt shows the whole list, and it never prints a secret value.

```python {cont=true}
class ConfigError(RuntimeError):
    pass

def validate_config(config):
    problems = []
    production = config.get("APP_ENV") == "production"
    key = config.get("SECRET_KEY")
    if production and (not key or len(key) < 32 or key in {"dev", "changeme"}):
        problems.append("SECRET_KEY must be set to a random value of at least 32 characters")
    if production and config.get("DEBUG"):
        problems.append("DEBUG must be false in production")
    if production and config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        problems.append("SQLALCHEMY_DATABASE_URI must point to a server database in production")
    if not isinstance(config.get("PAGE_SIZE"), int) or not 1 <= config["PAGE_SIZE"] <= 200:
        problems.append("PAGE_SIZE must be an integer between 1 and 200")
    if problems:
        raise ConfigError("invalid configuration:\n- " + "\n- ".join(problems))

def create_checked_app(overrides=None):
    app = create_app(overrides)
    validate_config(app.config)
    return app

for label, overrides in [
    ("development", {}),
    ("unsafe production", {"APP_ENV": "production", "SECRET_KEY": "dev", "DEBUG": True, "PAGE_SIZE": 1000}),
    ("safe production", {"APP_ENV": "production", "SECRET_KEY": "x" * 40, "DEBUG": False, "SQLALCHEMY_DATABASE_URI": "postgresql://db/app"}),
]:
    try:
        create_checked_app(overrides)
        print(label, "-> started")
    except ConfigError as error:
        print(label, "->", str(error).replace("\n", " | "))
```

### The instance folder and test isolation

`instance_path` is outside the package and ignored by version control. Tests pass their own overrides and a temporary instance folder, so each test gets an independent app.

```python {cont=true}
instance = Path(tempfile.mkdtemp())
isolated = Flask(__name__, instance_path=str(instance))
(Path(isolated.instance_path) / "local.sqlite").touch()
print(sorted(path.name for path in Path(isolated.instance_path).iterdir()))
print(Path(isolated.instance_path) == instance, isolated.config["TESTING"])

testing = create_app({"TESTING": True, "PAGE_SIZE": 3})
print(testing.config["TESTING"], testing.test_client().get("/config").get_json()["page_size"])
```

```text {filename="Output"}
defaults    : 20 {'POOL_SIZE': 2}
file        : 50 ['export', 'audit']
environment : 100 {'POOL_SIZE': 10} False int
secret kept : True
{'env': 'test', 'page_size': 5} {'env': 'dev', 'page_size': 100}
False False
development -> started
unsafe production -> invalid configuration: | - SECRET_KEY must be set to a random value of at least 32 characters | - DEBUG must be false in production | - SQLALCHEMY_DATABASE_URI must point to a server database in production | - PAGE_SIZE must be an integer between 1 and 200
safe production -> started
['local.sqlite']
True False
True 3
```

### Read the results

- Each layer overrode the previous one: the page size went from 20 (defaults) to 50 (file) to 100 (environment, converted to an `int` by JSON parsing). `FLASK_DB__POOL_SIZE=10` replaced a key **inside** the nested `DB` dictionary and `FLASK_DEBUG=false` became the boolean `False`.
- Two apps from the factory had separate configuration and separate objects, so one test cannot change another.
- The validator accepted the development setup, refused the unsafe production setup with **four** messages at once, and accepted the safe one. It reported what was wrong without printing the secret.
- The instance folder held a file outside the package, and `create_app` with `TESTING` gave an isolated app for tests.

{{< part "ops" "Configuration in production" >}}

- **Keep secrets out of the repository, the image and the logs.** Inject them from the environment or a secret manager (Vault, a cloud secret store, Kubernetes secrets). Rotate them. For `SECRET_KEY`, Flask 3.1 supports `SECRET_KEY_FALLBACKS`, so you can rotate without logging everybody out.
- **Validate at start-up.** Make the check part of `create_app`, add it to the readiness probe, and run it in CI against the production config. A crash loop at deploy time is better than a silent misconfiguration.
- **Never run with `DEBUG=True` or the debugger exposed.** The interactive debugger allows arbitrary code execution. `flask run --debug` is for a developer machine only.
- **One build, many environments.** The same image runs in staging and production, and only the environment differs. Avoid `if env == "production"` branches scattered through the code. Read the setting, validate it once, and use it.
- **Document every setting** with its type, default and whether it is secret. A `settings` table in the README or a typed config dataclass makes review easier.
- **Be careful with `from_prefixed_env` values**: they are JSON-parsed when possible, so a password `12345` becomes the integer `12345`. Cast and validate secrets explicitly, or wrap strings in quotes.
- **Avoid configuration drift.** Compare the effective, redacted configuration of each environment as part of a release, and log the (non-secret) version and build id at start-up.

| Symptom | Likely cause | First action |
|---|---|---|
| `RuntimeError: The session is unavailable because no secret key was set` | `SECRET_KEY` missing in this environment | Set it from the environment, validate at start-up |
| Setting has the wrong type, such as `"false"` being truthy | A plain string from `os.environ` | Use `from_prefixed_env` (JSON parse) or cast explicitly |
| Tests affect each other | A module-level app shares config and state | Use the factory and create one app per test |
| Circular import when adding a route | Views import `app`, and `app` imports views | Use blueprints and import them inside the factory |

{{< part "impact" "What you can do now" >}}

- Build an application factory and keep import-time work to a minimum.
- Layer configuration from defaults, files and the environment, and know how values are typed.
- Fail fast on unsafe or incomplete production settings, without leaking secrets.
- Give every test its own app and instance folder.

{{< callout type="exercise" title="Exercise: Validate a settings layer" >}}
Write `create_app(overrides=None)` that loads `Defaults` with `TIMEOUT = 5` and `RETRIES = 3`, then the environment with the prefix `SVC` (use `app.config.from_prefixed_env(prefix="SVC")`), then the overrides. Add validation that raises `ValueError` listing all problems when `TIMEOUT` is not a number between 1 and 60, or `RETRIES` is not an integer between 0 and 10. With `SVC_TIMEOUT=30` in the environment, check that the app has `TIMEOUT == 30` and `RETRIES == 3`, that overrides win over the environment, and that `TIMEOUT=0` with `RETRIES=99` raises an error that mentions both names.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os

from flask import Flask

class Defaults:
    TIMEOUT = 5
    RETRIES = 3

def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(Defaults)
    app.config.from_prefixed_env(prefix="SVC")
    if overrides:
        app.config.from_mapping(overrides)
    problems = []
    timeout, retries = app.config["TIMEOUT"], app.config["RETRIES"]
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 1 <= timeout <= 60:
        problems.append("TIMEOUT must be a number between 1 and 60")
    if isinstance(retries, bool) or not isinstance(retries, int) or not 0 <= retries <= 10:
        problems.append("RETRIES must be an integer between 0 and 10")
    if problems:
        raise ValueError("; ".join(problems))
    return app

os.environ["SVC_TIMEOUT"] = "30"
app = create_app()
assert app.config["TIMEOUT"] == 30 and app.config["RETRIES"] == 3
assert create_app({"TIMEOUT": 7}).config["TIMEOUT"] == 7
try:
    create_app({"TIMEOUT": 0, "RETRIES": 99})
except ValueError as error:
    assert "TIMEOUT" in str(error) and "RETRIES" in str(error)
else:
    raise AssertionError("expected a ValueError")
```

</details>

{{< quiz id="fl14a" q="What is the main benefit of an application factory?" options="Each caller gets its own app with its own configuration, and import cycles disappear|It makes Flask faster|It enables the debugger" answer="0" explain="A factory builds the app on demand, so tests, the CLI and the server can use different configurations, and modules do not need to import a global app." >}}

{{< quiz id="fl14b" q="What does FLASK_DB__POOL_SIZE=10 do with from_prefixed_env?" options="Sets config['DB']['POOL_SIZE'] to the integer 10|Sets a key named DB__POOL_SIZE to the string 10|Is ignored" answer="0" explain="Double underscores create nested keys, and values are parsed as JSON when possible, so 10 becomes an integer." >}}

**Further reading**

- [Flask documentation: Configuration Handling](https://flask.palletsprojects.com/en/stable/config/) and [Application Factories](https://flask.palletsprojects.com/en/stable/patterns/appfactories/)
- [The Twelve-Factor App: III. Config](https://12factor.net/config)
- [Flask documentation: Instance folders](https://flask.palletsprojects.com/en/stable/config/#instance-folders)
- Adam Wiggins, *The Twelve-Factor App* (2011), and Kevin Hoffman, *Beyond the Twelve-Factor App* (O'Reilly, 2016).
- Miguel Grinberg, *Flask Web Development*, 2nd edition (O'Reilly, 2018), the chapters on configuration and large application structure.
- Michael T. Nygard, *Release It!*, 2nd edition (Pragmatic Bookshelf, 2018), on failing fast and stability patterns.
