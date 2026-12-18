---
title: "Settings and Dependency Overrides"
linkTitle: "Settings and Dependency Overrides"
description: "Load typed configuration with pydantic-settings, fail fast on bad values, keep secrets out of logs, and swap dependencies in tests with overrides."
weight: 3
---

{{< part "concept" "Configuration is input too" >}}

A service behaves differently in development, in tests and in production. The differences - database URL, secret keys, timeouts, feature flags - are **configuration**. The widely used rule from *The Twelve-Factor App* is to store configuration in **environment variables**, never in code, so the same build runs everywhere.

Environment variables are plain strings and easy to get wrong: a missing variable, `"fasle"` instead of `"false"`, a port that is not a number. **pydantic-settings** applies the same validation you use for request bodies to the environment. You declare a `Settings` class with types and defaults, and it reads, converts and validates the variables when it is created.

Two habits make this robust:

- **Fail fast.** Create the settings object at startup. If a required value is missing or invalid, the process refuses to start. A crash at deploy time is far cheaper than a failure at 3 a.m. when the first request needs the value.
- **Inject, do not import.** Expose settings through a dependency (`get_settings`). Endpoints then ask for settings in their signature, and a test can swap them with **`app.dependency_overrides`**, with no environment tricks or monkeypatching.

Treat secrets specially. A `SecretStr` field hides its value in `repr`, logs and error messages, so a stray `print(settings)` does not leak a key.

```mermaid
flowchart LR
  ENV["Environment variables"] --> S["Settings (validated)"]
  S --> G["get_settings dependency (cached)"]
  G --> E["Endpoints and services"]
  T["Test"] -. "dependency_overrides" .-> G
```

{{< part "code" "Typed settings and overrides" >}}

### Declare the settings

Types and defaults describe the contract. `env_prefix` namespaces the variables so that `APP_` ones do not clash with others.

```python {output=auto}
import os
from functools import lru_cache
from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_", extra="ignore")

    environment: str = "development"
    debug: bool = False
    database_url: str = "sqlite:///./dev.db"
    secret_key: SecretStr
    request_timeout: float = Field(default=5.0, gt=0, le=60)
    allowed_hosts: list[str] = ["localhost"]

os.environ["APP_SECRET_KEY"] = "s3cr3t-value"
os.environ["APP_DEBUG"] = "yes"
os.environ["APP_ALLOWED_HOSTS"] = '["api.example.com", "www.example.com"]'

settings = Settings()
print(settings.environment, settings.debug, settings.request_timeout)
print(settings.allowed_hosts)
print(settings)
print(settings.secret_key.get_secret_value() == "s3cr3t-value")
```

### Fail fast on bad configuration

A missing or invalid value raises `ValidationError` at creation time, with the variable name in the message.

```python {cont=true}
os.environ["APP_REQUEST_TIMEOUT"] = "slow"
try:
    Settings()
except ValidationError as error:
    for problem in error.errors():
        print(problem["loc"], problem["type"])

os.environ["APP_REQUEST_TIMEOUT"] = "2.5"
del os.environ["APP_SECRET_KEY"]
try:
    Settings()
except ValidationError as error:
    print([problem["loc"] for problem in error.errors()], error.errors()[0]["type"])
os.environ["APP_SECRET_KEY"] = "s3cr3t-value"
```

### Expose settings through a dependency

`lru_cache` makes `get_settings` build the object once per process. Endpoints receive it through `Depends`.

```python {cont=true}
from typing import Annotated
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

@lru_cache
def get_settings() -> Settings:
    return Settings()

app = FastAPI()

@app.get("/info")
def info(settings: Annotated[Settings, Depends(get_settings)]):
    return {"environment": settings.environment, "timeout": settings.request_timeout}

client = TestClient(app)
print(client.get("/info").json())
print(get_settings() is get_settings())
```

### Override a dependency in a test

`dependency_overrides` maps the original callable to a replacement. Clear it afterwards, so tests do not leak into each other.

```python {cont=true}
def test_settings() -> Settings:
    return Settings(environment="test", request_timeout=0.5, secret_key="not-a-real-key")

app.dependency_overrides[get_settings] = test_settings
print(client.get("/info").json())

app.dependency_overrides.clear()
print(client.get("/info").json())
```

### Nested settings and the secret in an endpoint

Group related values with a nested model, set through a delimiter such as `APP_DB__POOL_SIZE`. Use the secret value only where it is needed.

```python {cont=true}
from pydantic import BaseModel

class Db(BaseModel):
    url: str = "sqlite:///./dev.db"
    pool_size: int = Field(default=5, ge=1, le=50)

class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_", env_nested_delimiter="__", extra="ignore")
    db: Db = Db()

os.environ["APP_DB__POOL_SIZE"] = "20"
print(Config().db)
```

```text {filename="Output"}
development True 5.0
['api.example.com', 'www.example.com']
environment='development' debug=True database_url='sqlite:///./dev.db' secret_key=SecretStr('**********') request_timeout=5.0 allowed_hosts=['api.example.com', 'www.example.com']
True
('request_timeout',) float_parsing
[('secret_key',)] missing
{'environment': 'development', 'timeout': 2.5}
True
{'environment': 'test', 'timeout': 0.5}
{'environment': 'development', 'timeout': 2.5}
url='sqlite:///./dev.db' pool_size=20
```

### Read the results

- `debug` became `True` from the text `yes`, and the list was read from JSON. The conversions follow the field types.
- Printing the settings showed `secret_key=SecretStr('**********')`. The key is revealed only through `get_secret_value()`.
- The invalid timeout and the missing secret each raised an error that names the field, so a bad deploy fails at startup.
- The override changed the result of `/info` for the test, and clearing it restored the real settings, with no environment edits.

{{< part "ops" "Configuration in production" >}}

- **Never commit secrets.** Keep `.env` files in `.gitignore`, and inject secrets from your platform: a secret manager, Kubernetes Secrets, or CI variables. A `.env` file is a development convenience.
- **Do not log settings.** Even with `SecretStr`, avoid logging the whole object. Log the environment name and non-secret values you need.
- **One source of truth per variable.** Document each variable in a table (name, type, default, required) in your README, or generate it from the class.
- **Validate relationships.** Use a `model_validator` to reject unsafe combinations, such as `debug=True` with `environment="production"`.
- **Cache once.** `lru_cache` on `get_settings` avoids re-reading the environment per request. In tests call `get_settings.cache_clear()` if you change the environment, or use overrides, which are simpler.
- **Restart to change.** Settings are read at startup. A new value needs a new process. For values that must change at runtime (feature flags), use a store with an explicit refresh.
- **Pool and timeout values are operational.** Keep `request_timeout`, pool sizes and limits in settings so you can tune them without a code change.

| Symptom | Likely cause | First action |
|---|---|---|
| App boots locally, crashes in production on start | A required variable is missing there | Read the `ValidationError` field names |
| Test uses the production database | Test reads real environment | Override `get_settings`, never rely on the shell |
| Secret appears in logs | Settings object printed or logged | Use `SecretStr`, log selected fields only |
| Override leaks to the next test | `dependency_overrides` not cleared | Clear it in a fixture teardown |

{{< part "impact" "What you can do now" >}}

- Load typed, validated configuration from the environment, and fail fast on mistakes.
- Hide secrets with `SecretStr` and keep them out of logs and the repository.
- Inject settings through a cached dependency and replace them in tests with overrides.
- Group settings, and enforce rules about safe combinations.

{{< callout type="exercise" title="Exercise: Safe production settings" >}}
Write `Settings` with prefix `SVC_` with `environment` (`"development"`, `"staging"` or `"production"` - use `Literal`), `debug` (bool, default `False`), and `api_key` (`SecretStr`, required). Add a `model_validator(mode="after")` that raises `ValueError` if `environment == "production"` and `debug` is true. Expose `get_settings` and an endpoint `GET /mode` that returns `{"environment": ..., "debug": ...}`. In checks, show that the production plus debug combination fails, and that a test override returns `staging` without touching the environment variables.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os
from functools import lru_cache
from typing import Annotated, Literal
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SVC_", extra="ignore")
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = False
    api_key: SecretStr

    @model_validator(mode="after")
    def no_debug_in_production(self):
        if self.environment == "production" and self.debug:
            raise ValueError("debug must be off in production")
        return self

@lru_cache
def get_settings() -> Settings:
    return Settings()

app = FastAPI()

@app.get("/mode")
def mode(settings: Annotated[Settings, Depends(get_settings)]):
    return {"environment": settings.environment, "debug": settings.debug}

os.environ["SVC_API_KEY"] = "k"
os.environ["SVC_ENVIRONMENT"] = "production"
os.environ["SVC_DEBUG"] = "true"
try:
    Settings()
except ValidationError as error:
    assert "debug must be off in production" in str(error)
else:
    raise AssertionError("expected ValidationError")

os.environ["SVC_DEBUG"] = "false"
client = TestClient(app)
assert client.get("/mode").json() == {"environment": "production", "debug": False}

app.dependency_overrides[get_settings] = lambda: Settings(environment="staging", api_key="x")
assert client.get("/mode").json()["environment"] == "staging"
app.dependency_overrides.clear()
assert client.get("/mode").json()["environment"] == "production"
```

</details>

{{< quiz id="fa7a" q="What is the main benefit of creating settings at startup?" options="A bad configuration stops the deploy instead of failing on a later request|It makes the app use less memory|It hides the settings from tests" answer="0" explain="Validation at startup turns a hidden runtime failure into an immediate, visible one." >}}

{{< quiz id="fa7b" q="How do you replace get_settings in a test?" options="app.dependency_overrides[get_settings] = replacement|Edit the .env file|Call get_settings.reset()" answer="0" explain="dependency_overrides maps the original dependency to a replacement for that app. Clear it afterwards." >}}

**Further reading**

- [pydantic-settings documentation](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)
- [FastAPI: Settings and environment variables](https://fastapi.tiangolo.com/advanced/settings/)
- [FastAPI: Testing dependencies with overrides](https://fastapi.tiangolo.com/advanced/testing-dependencies/)
- [The Twelve-Factor App: Config](https://12factor.net/config)
- Brendan Burns, Joe Beda, Kelsey Hightower and Eddie Villalba, *Kubernetes: Up and Running*, 3rd edition (O'Reilly, 2022), on configuration and Secrets.
- Neil Madden, *API Security in Action* (Manning, 2020), on managing secrets.
