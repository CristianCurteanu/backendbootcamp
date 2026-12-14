---
title: "Try and Except Blocks"
linkTitle: "Try and Except Blocks"
description: "Learn to structure try, except, else and finally blocks, catch the right exceptions, log them with their traceback, and build a safe retry loop."
weight: 2
---

{{< part "concept" "Why structure matters" >}}

You met `try` and `except` in module 2. This lesson is about using them **well**. A badly built `try` block is worse than none: it hides bugs, and it gives users wrong answers without a sign of trouble.

The full structure and what each part is for:
- **`try`**: only the code that can fail in the way you expect. Keep it **short**.
- **`except SomeError as error`**: handles that error. Several `except` blocks are checked in order, so put the **specific** ones before the general ones. One block can catch a tuple: `except (KeyError, IndexError)`.
- **`else`**: runs only if the `try` block **did not** raise. Put code here that must run on success, and that must **not** be covered by the `except`.
- **`finally`**: runs **always**: after success, after a handled error, and even when an unhandled error passes through. Use it for cleanup.

Two more ideas:
- **Exception chaining.** `raise NewError(...) from error` keeps the original error as `__cause__`, so the traceback shows both. Use it when you translate a low-level error (`KeyError`) into a meaningful one (`ConfigError`).
- **Retry.** Some errors are **temporary** (a timeout, a busy server). Retrying with a pause can fix them. Other errors (bad input) will never improve, so retrying them is wrong.

{{< part "code" "A complete structure, and a retry loop" >}}

```python {output=auto}
import io
import logging

log_stream = io.StringIO()                                 # collect the log text, so that we can show part of it
logging.basicConfig(stream=log_stream, level=logging.INFO, format="%(levelname)s %(message)s")

def load_port(config: dict) -> int:
    try:
        raw = config["port"]                               # the only risky lines are inside try
        port = int(raw)
    except KeyError:
        raise LookupError("config has no 'port'") from None
    except (TypeError, ValueError) as error:
        raise ValueError(f"port {raw!r} is not a number") from error
    else:
        print("  parsed without errors")                   # runs only on success
        return port
    finally:
        print("  load_port finished")                      # always runs

for config in ({"port": "8080"}, {}, {"port": "x"}):
    try:
        print("port:", load_port(config))
    except (LookupError, ValueError) as error:
        print("rejected:", error, "| cause:", repr(error.__cause__))

try:
    {}["key"]
except KeyError:
    logging.exception("lookup failed")                     # logs the message and the full traceback
log_lines = log_stream.getvalue().splitlines()
print(log_lines[0])
print("traceback was logged too:", any(line.startswith("Traceback") for line in log_lines))
print(log_lines[-1])
print("the program continues")
```

```text {filename="Output"}
  parsed without errors
  load_port finished
port: 8080
  load_port finished
rejected: config has no 'port' | cause: None
  load_port finished
rejected: port 'x' is not a number | cause: ValueError("invalid literal for int() with base 10: 'x'")
ERROR lookup failed
traceback was logged too: True
KeyError: 'key'
the program continues
```

- The `from error` link keeps the original `ValueError`, and `from None` hides a cause that adds no value.
- `logging.exception` is meant to be called inside an `except` block. It records the traceback, which is what you need when you investigate later.

A retry loop must have a limit, and a pause that grows. The function that waits is passed in, so this example does not need to sleep:

```python {output=auto}
class TemporaryError(Exception):
    pass

def retry(operation, attempts=4, base_delay=0.5, sleep=lambda seconds: None):
    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except TemporaryError as error:
            if attempt == attempts:
                raise                                       # give up: let the caller know
            delay = base_delay * 2 ** (attempt - 1)         # 0.5, 1.0, 2.0 ...
            print(f"attempt {attempt} failed ({error}), waiting {delay}s")
            sleep(delay)

calls = {"count": 0}

def flaky():
    calls["count"] += 1
    if calls["count"] < 3:
        raise TemporaryError("server busy")
    return "ok after " + str(calls["count"]) + " calls"

print(retry(flaky))

def always_fails():
    raise TemporaryError("down")

try:
    retry(always_fails, attempts=2)
except TemporaryError as error:
    print("gave up:", error)

def bad_input():
    raise ValueError("not retried")

try:
    retry(bad_input)
except ValueError as error:
    print("ValueError passes through:", error)
```

```text {filename="Output"}
attempt 1 failed (server busy), waiting 0.5s
attempt 2 failed (server busy), waiting 1.0s
ok after 3 calls
attempt 1 failed (down), waiting 0.5s
gave up: down
ValueError passes through: not retried
```

{{< part "ops" "Handling errors in production code" >}}

- **Catch specific errors, near the place where you know what to do.** A handler three layers away cannot repair anything, and it only hides the cause.
- **Never write a bare `except:`** (it also catches Ctrl-C and `SystemExit`). `except Exception` is acceptable only at the **top level** of a program or a worker loop, to log the error and keep the process alive.
- **Always log with the traceback** when you swallow an error: `logging.exception(...)` or `logger.error(..., exc_info=True)`. A silent handler costs hours later.
- **Keep the `try` small and use `else`.** Code that does not belong in the guarded area should not be inside it. Otherwise an unexpected `KeyError` from another line is treated as the expected one.
- **Retry only temporary failures,** with a **maximum**, **exponential backoff** and **jitter** (a little random time), so that many clients do not all retry at the same moment. Retried operations must be **idempotent**, or they will run twice.
- **Do not retry a failure that cannot improve,** such as a validation error or `404`. Check the error type first.
- **Use `with` instead of `finally`** where an object supports it. `with` is shorter and cannot be forgotten.
- **Do not `return` in `finally`.** It silently throws away a pending exception.
- **Do not leak internals.** Convert low-level errors to your own, with a safe message for users and details in the log.
- **Test the error paths.** Make the failure happen in a test (`pytest.raises`, a fake that raises), and check the behaviour. Untested error handling usually has bugs of its own.

| Symptom | Likely cause | First action |
|---|---|---|
| An unrelated bug is reported as "invalid input" | The `try` block is too large | Shrink it, move success code to `else` |
| Errors vanish, and nothing is in the logs | `except: pass` or no logging | Log with `logging.exception` |
| A retry makes things worse | No backoff, no limit, or a non-idempotent operation | Add backoff and a maximum, make the operation idempotent |
| Ctrl-C does not stop the program | A bare `except:` | Catch `Exception` or the specific error |

{{< part "impact" "What you can do now" >}}

- Structure `try`, `except`, `else` and `finally`, and chain exceptions with `from`.
- Log errors with tracebacks, and decide what to catch and where.
- Write a bounded retry with exponential backoff for temporary failures only.

{{< callout type="exercise" title="Exercise: A safe retry with a list of waits" >}}
Write `call_with_retry(operation, retry_on, delays)` that calls `operation()`. If it raises an exception from the tuple `retry_on`, it waits for the next delay in the list `delays` (call `time.sleep` through a parameter `sleep`, default `time.sleep`) and tries again. After the delays are used up, one more attempt is made, and its exception is raised. Return the result of the first success. Exceptions that are not in `retry_on` must pass through at once, without a retry. Test it with a fake `sleep` that records the delays.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import time

def call_with_retry(operation, retry_on, delays, sleep=time.sleep):
    for delay in delays:
        try:
            return operation()
        except retry_on:
            sleep(delay)
    return operation()                                   # the last attempt: errors are raised

waits = []
state = {"calls": 0}

def flaky():
    state["calls"] += 1
    if state["calls"] < 3:
        raise ConnectionError("down")
    return "done"

assert call_with_retry(flaky, (ConnectionError,), [1, 2, 4], sleep=waits.append) == "done"
assert waits == [1, 2] and state["calls"] == 3

def never_works():
    raise ConnectionError("still down")

waits.clear()
try:
    call_with_retry(never_works, (ConnectionError,), [1, 2], sleep=waits.append)
except ConnectionError:
    assert waits == [1, 2]
else:
    raise AssertionError("expected ConnectionError")

def invalid():
    raise ValueError("bad input")

waits.clear()
try:
    call_with_retry(invalid, (ConnectionError,), [1, 2], sleep=waits.append)
except ValueError:
    assert waits == []
else:
    raise AssertionError("expected ValueError")
print("retry behaves correctly")
```

</details>

{{< quiz id="try1" q="Where should code go that must run only when the try block had no error?" options="In the else block|In the finally block|In the except block" answer="0" explain="The else block runs after a try that raised nothing, and errors in it are not caught by the same try." >}}

**Further reading**

- [Python Tutorial: Handling exceptions](https://docs.python.org/3/tutorial/errors.html#handling-exceptions)
- [Python Library: logging.exception](https://docs.python.org/3/library/logging.html#logging.Logger.exception)
- [Python Library: contextlib](https://docs.python.org/3/library/contextlib.html)
