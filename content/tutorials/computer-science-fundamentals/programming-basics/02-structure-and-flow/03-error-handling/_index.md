---
title: "Error Handling"
linkTitle: "Error Handling"
description: "Learn what exceptions are, how try, except, else and finally work, how to raise and chain errors, and how to handle failure without hiding it."
weight: 3
---

{{< part "concept" "Why programs need a plan for failure" >}}

Programs that touch the outside world fail sometimes: a file is missing, a network call times out, a user types nonsense. You cannot prevent every failure. You can decide **what happens next**.

Most languages report a failure with an **exception**: an object that stops normal flow and travels **up the call stack** until some code handles it. If nothing handles it, the program stops and prints a traceback.

Many languages call the handling blocks `try/catch/finally`. Python uses `try/except/else/finally`. The ideas are the same.

An exception travels up the call stack until a handler catches it.

```mermaid
flowchart TD
  A["main"] --> B["load_config"] --> C["parse_line raises ValueError"]
  C -.->|"no handler here"| B
  B -.->|"no handler here"| A
  A --> D["except ValueError: handled"]
```

{{< part "code" "try, except, else, finally and raise" >}}

```python {output=auto}
def read_port(text: str) -> int:
    try:
        port = int(text)
    except ValueError:
        print("not a number:", repr(text))
        return 8000                       # a safe default
    else:
        print("parsed", port)             # runs only when no error happened
        return port
    finally:
        print("done with", repr(text))    # always runs

print(read_port("9000"))
print(read_port("abc"))
```

```text {filename="Output"}
parsed 9000
done with '9000'
9000
not a number: 'abc'
done with 'abc'
8000
```

- Put only the code that can fail inside `try`.
- `except ValueError` catches **that** error type. Name the type you expect.
- `else` runs if no exception happened. `finally` **always** runs: use it for cleanup.

Raise your own errors, and keep the cause when you wrap one:

```python {output=auto}
class ConfigError(Exception):
    """Raised when the configuration is unusable."""

def load_port(settings: dict) -> int:
    try:
        return int(settings["port"])
    except KeyError as error:
        raise ConfigError("setting 'port' is missing") from error
    except ValueError as error:
        raise ConfigError(f"port must be a number, got {settings['port']!r}") from error

for settings in ({"port": "8080"}, {}, {"port": "x"}):
    try:
        print(load_port(settings))
    except ConfigError as error:
        print("ConfigError:", error, "| cause:", type(error.__cause__).__name__)
```

```text {filename="Output"}
8080
ConfigError: setting 'port' is missing | cause: KeyError
ConfigError: port must be a number, got 'x' | cause: ValueError
```

{{< part "ops" "Handling errors without hiding them" >}}

Good error handling makes problems **easy to find**. Bad handling hides them.

- **Never use a bare `except:`.** It also catches Ctrl+C and real bugs.
- **Do not swallow errors.** `except Exception: pass` turns a loud problem into silent wrong results.
- **Handle an error only where you can act on it.** Otherwise let it travel up.
- **Log once, at the boundary**, with the traceback, and then exit with a non-zero code.

```python {output=auto}
import logging
import sys

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(levelname)s %(message)s")

def risky() -> None:
    raise RuntimeError("disk full")

try:
    risky()
except RuntimeError:
    logging.error("job failed")          # message only here; use logging.exception to add the traceback
    code = 1
else:
    code = 0
print("exit code would be", code)
```

```text {filename="Output"}
ERROR job failed
exit code would be 1
```

| Symptom | Likely cause | First action |
|---|---|---|
| Program "works" but results are wrong | An error was swallowed | Search for `except: pass` and replace it with specific handling |
| Traceback without the real cause | Re-raised without `from` | Use `raise NewError(...) from error` |
| Cleanup skipped after an error | Cleanup not in `finally` | Use `finally`, or a `with` statement |

{{< part "impact" "What you can do now" >}}

- Catch the exact errors you expect and let the others travel up.
- Wrap low-level errors in your own error with the original cause attached.
- Log failures once, with enough context to act on them.

{{< callout type="exercise" title="Exercise: Retry a flaky operation" >}}
Write `retry(func, attempts)`. It calls `func()`. If it raises `ConnectionError`, call it again, up to `attempts` calls in total. Return the first result. If all attempts fail, raise the **last** `ConnectionError`. Other exceptions must not be caught.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def retry(func, attempts: int):
    last_error = None
    for _ in range(attempts):
        try:
            return func()
        except ConnectionError as error:
            last_error = error
    raise last_error

calls = {"n": 0}
def flaky():
    calls["n"] += 1
    if calls["n"] < 3:
        raise ConnectionError("down")
    return "ok"

assert retry(flaky, 5) == "ok" and calls["n"] == 3

def always_down():
    raise ConnectionError("still down")

try:
    retry(always_down, 2)
except ConnectionError as error:
    assert str(error) == "still down"
else:
    raise AssertionError("should have raised")

try:
    retry(lambda: 1 / 0, 3)
except ZeroDivisionError:
    pass
else:
    raise AssertionError("other errors must pass through")
```

</details>

{{< quiz id="er1" q="Which block always runs, even after an error?" options="except|else|finally" answer="3" explain="finally runs whether or not an exception happened." >}}

**Further reading**

- [Python Tutorial: Errors and Exceptions](https://docs.python.org/3/tutorial/errors.html)
- [Python Library: Built-in Exceptions](https://docs.python.org/3/library/exceptions.html)
- [Python Language Reference: The try statement](https://docs.python.org/3/reference/compound_stmts.html#the-try-statement)
