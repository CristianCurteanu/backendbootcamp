---
title: "Settings and Configuration"
linkTitle: "Settings and Configuration"
description: "Configure Django from the environment: typed settings that fail fast with all errors at once, safe defaults, per-environment behavior, and custom system checks."
weight: 1
---

{{< part "concept" "One codebase, many environments, no secrets in git" >}}

The same code runs on a laptop, in CI, in staging and in production, and the differences between them are **configuration**: the database address, the secret key, which hosts are allowed, whether debug pages are on, which API keys to use. The Twelve-Factor App methodology says to keep this strictly separate from code and to store it in **environment variables**. The reasons are practical: environment variables are easy to change between deploys without changing code, they are not accidentally committed, and every platform (containers, systemd, Kubernetes, PaaS) can set them.

Django's `settings.py` is Python, so it can compute anything, and that freedom causes the usual problems:

- **Secrets in the repository.** A `SECRET_KEY` or database password committed once lives in git history forever. Load secrets from the environment or a secret manager, with **no default** in production.
- **Copies of settings that drift.** A `settings_dev.py` and a `settings_prod.py` that duplicate half of the file grow apart. Prefer one settings module that reads the environment, or a small `base.py` with thin overrides.
- **Silent misconfiguration.** A missing variable that falls back to an insecure default (`DEBUG = True`) goes unnoticed. A typo in a boolean (`"False"` is a non-empty string, so truthy) flips behavior. The remedy is **typed parsing and fail-fast validation**: parse every variable with an explicit type, collect all problems, and refuse to start with a clear message that names every bad or missing variable at once, not one at a time.
- **Surprises at runtime.** Settings that are read lazily deep in the code fail only when a rare code path runs. Reading and validating everything at startup moves failures to deploy time, where a health check can stop the rollout.

Django also gives you a way to check configuration after loading it: the **system check framework**. `check --deploy` runs the built-in security checks, and you can register your own checks for the rules of your organization (for example "`DEBUG` must be off", "the database must not be SQLite", "the cache must be shared") with their own ids. Run them in CI against the production settings and, optionally, at container start.

Finally, treat configuration as an interface: document each variable (name, type, default, whether it is secret), keep the list short, and prefer a few meaningful switches to many low-level ones.

```mermaid
flowchart LR
  E["Environment variables / secret manager"] --> P["Typed parsing + collect errors"] --> S["settings.py values"]
  P -->|"any error"| F["Refuse to start: list all problems"]
  S --> C["System checks: check --deploy + custom checks"]
  C -->|"pass"| A["Application starts"]
```

{{< part "code" "A fail-fast settings module" >}}

### A small typed environment reader

The helper reads variables with an explicit type, remembers every error, and raises one `ImproperlyConfigured` that lists them all. A secret without a default is required. The project is written to a temporary directory and run in subprocesses, so that each run sees its own environment.

```python {output=auto}
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "core").mkdir()
(project / "core" / "__init__.py").write_text("")

def write(name, source):
    (project / name).write_text(textwrap.dedent(source))

write("config.py", """
    import os
    from urllib.parse import unquote, urlparse

    from django.core.exceptions import ImproperlyConfigured

    REQUIRED = object()
    TRUE, FALSE = {"1", "true", "yes", "on"}, {"0", "false", "no", "off"}

    def parse_bool(raw):
        value = raw.strip().lower()
        if value in TRUE:
            return True
        if value in FALSE:
            return False
        raise ValueError(f"{raw!r} is not a boolean (use true or false)")

    def parse_db(raw):
        url = urlparse(raw)
        engines = {"sqlite": "django.db.backends.sqlite3", "postgres": "django.db.backends.postgresql"}
        if url.scheme not in engines:
            raise ValueError(f"unsupported database scheme {url.scheme!r}")
        if url.scheme == "sqlite":
            return {"ENGINE": engines["sqlite"], "NAME": url.path.lstrip("/") or ":memory:"}
        return {"ENGINE": engines["postgres"], "NAME": url.path.lstrip("/"), "USER": unquote(url.username or ""),
                "PASSWORD": unquote(url.password or ""), "HOST": url.hostname or "", "PORT": url.port or ""}

    class Env:
        def __init__(self, environ=None):
            self.environ = os.environ if environ is None else environ
            self.errors = []

        def get(self, name, cast=str, default=REQUIRED):
            raw = self.environ.get(name)
            if raw is None:
                if default is REQUIRED:
                    self.errors.append(f"{name} is required")
                    return None
                return default
            try:
                return cast(raw)
            except ValueError as error:
                self.errors.append(f"{name}: {error}")
                return None

        def validate(self):
            if self.errors:
                raise ImproperlyConfigured("Invalid configuration:\\n  " + "\\n  ".join(self.errors))
""")
write("settings.py", """
    from config import REQUIRED, Env, parse_bool, parse_db

    env = Env()
    DEBUG = env.get("APP_DEBUG", parse_bool, default=False)
    SECRET_KEY = env.get("APP_SECRET_KEY", default="insecure-dev-key" if DEBUG else REQUIRED)
    ALLOWED_HOSTS = env.get("APP_ALLOWED_HOSTS", lambda raw: [h.strip() for h in raw.split(",") if h.strip()],
                            default=["localhost"] if DEBUG else REQUIRED)
    DATABASES = {"default": env.get("DATABASE_URL", parse_db, default=parse_db("sqlite:///db.sqlite3") if DEBUG else REQUIRED)}
    SECURE_SSL_REDIRECT = env.get("APP_SSL_REDIRECT", parse_bool, default=not DEBUG)
    INSTALLED_APPS = ["core"]
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    env.validate()                                               # fail fast, with every problem listed
""")

def run(extra_env, code):
    clean = {key: value for key, value in os.environ.items() if not key.startswith(("APP_", "DATABASE_URL"))}
    env = {**clean, "PYTHONPATH": str(project), "DJANGO_SETTINGS_MODULE": "settings", **extra_env}
    result = subprocess.run([sys.executable, "-c", code], cwd=project, env=env, capture_output=True, text=True)
    return (result.stdout + result.stderr).strip(), result.returncode

SHOW = "from django.conf import settings as s; print(s.DEBUG, s.ALLOWED_HOSTS, s.DATABASES['default']['ENGINE'].split('.')[-1], s.SECURE_SSL_REDIRECT)"
print(run({"APP_DEBUG": "true"}, SHOW)[0])
```

### Production: required values and parsed types

With all variables present, the values have the right Python types: a list of hosts, a database dictionary parsed from the URL, and a real boolean for the SSL switch.

```python {cont=true}
production = {"APP_SECRET_KEY": "x" * 50, "APP_ALLOWED_HOSTS": "example.com, www.example.com",
              "DATABASE_URL": "postgres://app:p%40ss@db.internal:5432/shop"}
print(run(production, SHOW)[0])
print(run(production, "from django.conf import settings as s; d = s.DATABASES['default']; print(d['USER'], d['PASSWORD'], d['HOST'], d['PORT'], d['NAME'])")[0])
```

### Fail fast, and say everything that is wrong

A deployment with no secret, no hosts and a mistyped boolean refuses to start. The message lists all problems, so one fix-and-retry cycle is enough.

```python {cont=true}
message, code = run({"APP_SSL_REDIRECT": "maybe"}, SHOW)
print(code)
print(message.splitlines()[-4:] if len(message.splitlines()) > 4 else message)
```

### Custom system checks for your own rules

An app can register checks that run with `check --deploy`. This one forbids `DEBUG` and SQLite in production. The environment passes the built-in tests for the variables, and the custom check still catches the unsafe values.

```python {cont=true}
write("core/apps.py", """
    from django.apps import AppConfig

    class CoreConfig(AppConfig):
        name = "core"

        def ready(self):
            from core import checks  # noqa: F401  (registers the checks)
""")
write("core/checks.py", """
    from django.conf import settings
    from django.core.checks import Error, register

    @register("core", deploy=True)
    def production_invariants(app_configs, **kwargs):
        errors = []
        if settings.DEBUG:
            errors.append(Error("DEBUG must be False in production.", id="core.E001"))
        if settings.DATABASES["default"]["ENGINE"].endswith("sqlite3"):
            errors.append(Error("SQLite is not supported in production.", hint="Set DATABASE_URL to PostgreSQL.", id="core.E002"))
        if len(settings.SECRET_KEY) < 50:
            errors.append(Error("SECRET_KEY must have at least 50 characters.", id="core.E003"))
        return errors
""")

unsafe = {"APP_DEBUG": "true", "APP_SECRET_KEY": "short", "DATABASE_URL": "sqlite:///db.sqlite3", "APP_ALLOWED_HOSTS": "localhost"}
output, code = run(unsafe, "import django; django.setup(); from django.core.management import call_command; call_command('check', deploy=True, tags=['core'])")
import re
print("exit status:", code, "|", sorted(set(re.findall(r"core\.E\d+", output))))
output, code = run(production, "import django; django.setup(); from django.core.management import call_command; call_command('check', deploy=True, tags=['core'])")
print("exit status:", code, "|", output.splitlines()[-1])
```

### Settings in tests

Tests change settings for one test, and Django restores them afterwards. The decorators work on functions, test classes and context managers.

```python {cont=true}
test_code = """
import django
django.setup()
from django.conf import settings
from django.test import override_settings, modify_settings
with override_settings(DEBUG=False, ALLOWED_HOSTS=['testserver']):
    inside = (settings.DEBUG, settings.ALLOWED_HOSTS)
with modify_settings(INSTALLED_APPS={'append': 'django.contrib.contenttypes'}):
    apps_inside = settings.INSTALLED_APPS
print(inside, apps_inside, '|', settings.DEBUG, settings.INSTALLED_APPS)
"""
print(run({"APP_DEBUG": "true"}, test_code)[0])
```

```text {filename="Output"}
True ['localhost'] sqlite3 False
False ['example.com', 'www.example.com'] postgresql True
app p@ss db.internal 5432 shop
1
['  APP_SECRET_KEY is required', '  APP_ALLOWED_HOSTS is required', '  DATABASE_URL is required', "  APP_SSL_REDIRECT: 'maybe' is not a boolean (use true or false)"]
exit status: 1 | ['core.E001', 'core.E002', 'core.E003']
exit status: 0 | System check identified no issues (0 silenced).
(False, ['testserver']) ['core', 'django.contrib.contenttypes'] | True ['core']
```

### Read the results

- In development mode the secret and the database fall back to safe local defaults, with `SECURE_SSL_REDIRECT` off because `DEBUG` is on.
- In production the hosts became a list, the password `p%40ss` was decoded to `p@ss`, the port was an integer, and `SECURE_SSL_REDIRECT` defaulted to `True`.
- The bad deployment exited with a non-zero status, and the single error message named every problem: the missing secret, the missing hosts, the missing database URL and the invalid boolean.
- The custom checks reported `core.E001`, `core.E002` and `core.E003` for the unsafe settings with a non-zero exit status, and the safe settings passed.
- `override_settings` and `modify_settings` changed the settings inside the block, and the originals returned after it.

{{< part "ops" "Configuration in production" >}}

- **Keep secrets out of git and out of images.** Inject them at runtime from a secret manager or the orchestrator, rotate them (`SECRET_KEY_FALLBACKS` allows a graceful key rotation), and scan the repository for leaked secrets in CI. If a secret leaks, rotate it, because deleting the commit does not help.
- **Fail closed.** Defaults for development must not apply in production. Make production-critical values required, and use safe values (`DEBUG` off, SSL redirect on) as defaults.
- **Validate at startup, and in CI.** Run `python manage.py check --deploy --fail-level WARNING` with the production settings in the pipeline, and run your custom checks in the same step. Consider running `check` in the container entrypoint so that a bad configuration never receives traffic.
- **Document every variable.** Keep a table (name, type, example, secret or not) in the repository, and keep an `.env.example` file with no real values. Do not read the environment all over the codebase: read it once in settings and use `settings.X` everywhere else.
- **Keep environments alike.** The more staging differs from production (a different database engine, no TLS, no cache), the less it protects you. Use the same settings code and the same variable names, with different values.
- **Avoid feature flags in settings for rollout.** Static settings need a deploy to change. For gradual rollouts and kill switches use a feature flag system with runtime control, and keep settings for deployment facts.
- **Do not log the configuration.** Log which variables were loaded and which are missing, never their values. Mask secrets in error pages and tracebacks (`@sensitive_variables`, `@sensitive_post_parameters`).
- **Treat a settings change as a deploy.** Changing an environment variable restarts the process, and a bad value can take the service down. Review and roll out configuration changes with the same care as code.

| Symptom | Likely cause | First action |
|---|---|---|
| `DEBUG` is on in production | `"False"` string treated as truthy, or a dev default | Parse booleans explicitly, default to `False` |
| The app starts and fails later on a rare path | Lazy configuration, missing variable discovered at use | Read and validate everything in settings at startup |
| A deploy "works" but uses the wrong database | A default pointed at a local or shared database | Make the database URL required outside development |
| Secrets appear in logs or error reports | Configuration or request data logged | Remove from logs, use sensitive-data decorators, rotate the secret |

{{< part "impact" "What you can do now" >}}

- Configure Django from the environment with typed parsing and fail-fast validation.
- Keep secrets out of the repository and out of defaults, and rotate them safely.
- Write custom system checks, and run `check --deploy` in CI.
- Override settings in tests with `override_settings` and `modify_settings`.

{{< callout type="exercise" title="Exercise: A comma-separated integer setting with bounds" >}}
Add a parser `parse_ports(raw)` to a small `Env` class (collect errors as in the lesson) that converts `"8000, 8001,9000"` to `[8000, 8001, 9000]`, rejects values that are not integers, and rejects ports outside 1024 to 65535. Use `Env(environ={...})` so no real environment is needed. Check a valid value, a value with `abc`, and a value with `80`, and check that the error messages from several bad variables are collected in `env.errors` together, and that `validate()` raises `ImproperlyConfigured` with all of them.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import django
from django.conf import settings

settings.configure()
django.setup()

from django.core.exceptions import ImproperlyConfigured

REQUIRED = object()

def parse_ports(raw):
    ports = []
    for part in raw.split(","):
        try:
            number = int(part.strip())
        except ValueError:
            raise ValueError(f"{part.strip()!r} is not an integer")
        if not 1024 <= number <= 65535:
            raise ValueError(f"port {number} is outside 1024-65535")
        ports.append(number)
    return ports

class Env:
    def __init__(self, environ):
        self.environ, self.errors = environ, []

    def get(self, name, cast=str, default=REQUIRED):
        raw = self.environ.get(name)
        if raw is None:
            if default is REQUIRED:
                self.errors.append(f"{name} is required")
                return None
            return default
        try:
            return cast(raw)
        except ValueError as error:
            self.errors.append(f"{name}: {error}")
            return None

    def validate(self):
        if self.errors:
            raise ImproperlyConfigured("Invalid configuration:\n  " + "\n  ".join(self.errors))

assert Env({"PORTS": "8000, 8001,9000"}).get("PORTS", parse_ports) == [8000, 8001, 9000]
env = Env({"A": "abc", "B": "80,8080"})
env.get("A", parse_ports)
env.get("B", parse_ports)
env.get("C", parse_ports)
assert len(env.errors) == 3
try:
    env.validate()
except ImproperlyConfigured as error:
    assert all(token in str(error) for token in ("'abc' is not an integer", "port 80 is outside", "C is required"))
else:
    raise AssertionError("validate() should raise")
```

</details>

{{< quiz id="dj61a" q="Why parse booleans from the environment explicitly?" options="The string 'False' is truthy in Python|Environment variables cannot hold booleans in Linux|Django requires it" answer="0" explain="Every environment value is a string, and bool('False') is True. An explicit parser accepts known spellings and rejects the rest." >}}

{{< quiz id="dj61b" q="Why collect all configuration errors before raising?" options="One failed deploy shows every problem, so one fix cycle is enough|It makes startup faster|Django forbids raising early" answer="0" explain="Failing on the first problem forces a slow loop of fix, redeploy and discover the next. A complete list shortens it." >}}

**Further reading**

- [The Twelve-Factor App: Config](https://12factor.net/config)
- [Django documentation: Settings](https://docs.djangoproject.com/en/stable/topics/settings/), [System check framework](https://docs.djangoproject.com/en/stable/topics/checks/) and [Deployment checklist](https://docs.djangoproject.com/en/stable/howto/deployment/checklist/)
- [Django documentation: Keeping sensitive information out of error reports](https://docs.djangoproject.com/en/stable/howto/error-reporting/#filtering-sensitive-information)
- Jez Humble and David Farley, *Continuous Delivery* (Addison-Wesley, 2010), the chapter on managing configuration.
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021), the chapters on settings and secrets.
