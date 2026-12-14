---
title: "Exception Handling"
linkTitle: "Exception Handling"
description: "Meet exceptions as a part of control flow, learn try, except, else and finally, and decide which errors to catch so that your program fails safely."
weight: 5
---

{{< part "concept" "Why programs need an error path" >}}

Things go wrong in real programs: a file is missing, a network call fails, the user types `abc` where a number is needed. An **exception** is Python's way to signal such a problem. When an exception is raised, the normal flow stops, and Python looks **up the call stack** for code that handles it. If nobody does, the program ends with a **traceback**.

The `try` statement is **control flow for the error case**:
- `try:` holds the code that might fail.
- `except SomeError:` runs if that kind of error happens.
- `else:` runs if **no** error happened.
- `finally:` **always** runs, for cleanup, whatever happened.

Python programmers often follow **EAFP**: "Easier to ask forgiveness than permission". They try the operation and handle the failure, rather than checking every condition first. This is also more correct, because between a check ("does the file exist?") and the use, the world can change.

This lesson is the first look. Module 8 goes deeper into the exception types, raising your own errors, and debugging.

An exception skips the rest of the try block and jumps to a matching except block.

```mermaid
flowchart TD
  T["try block runs"] --> Q{"Exception raised?"}
  Q -->|no| EL["else block"]
  Q -->|yes| EX["matching except block"]
  EL --> F["finally block (always runs)"]
  EX --> F
```

{{< part "code" "try, except, else, finally" >}}

```python {output=auto}
def to_number(text: str):
    try:
        value = int(text)
    except ValueError:
        print(f"  {text!r} is not a whole number")
        return None
    else:
        print(f"  {text!r} converted")
        return value
    finally:
        print("  (done with", repr(text) + ")")

for text in ("42", "abc"):
    print("input:", text)
    print("  result:", to_number(text))

for divisor in (2, 0):
    try:
        print(10 / divisor)
    except ZeroDivisionError:
        print("cannot divide by zero")

data = {"name": "ada"}
for key in ("name", "email"):
    try:
        print(key, "=", data[key])
    except KeyError as error:
        print("missing key:", error)
```

```text {filename="Output"}
input: 42
  '42' converted
  (done with '42')
  result: 42
input: abc
  'abc' is not a whole number
  (done with 'abc')
  result: None
5.0
cannot divide by zero
name = ada
missing key: 'email'
```

- `finally` ran in both cases, even though the function returned from inside the `try` or `except`.
- `as error` gives you the exception object, so you can show or log its message.

Several handlers can follow one `try`. The first one that fits runs:

```python {output=auto}
def parse_age(text):
    try:
        age = int(text)
        if age < 0:
            raise ValueError("age cannot be negative")
        return 100 / age
    except ValueError as error:
        return f"invalid: {error}"
    except ZeroDivisionError:
        return "age is zero"
    except (TypeError, AttributeError):
        return "wrong type"

for value in ("25", "abc", "-4", "0", None):
    print(repr(value).ljust(6), "->", parse_age(value))
```

```text {filename="Output"}
'25'   -> 4.0
'abc'  -> invalid: invalid literal for int() with base 10: 'abc'
'-4'   -> invalid: age cannot be negative
'0'    -> age is zero
None   -> wrong type
```

Note that you can catch several types in one handler with a tuple, and that `raise ValueError(...)` creates an error yourself.

{{< part "ops" "Catching errors responsibly" >}}

- **Catch the narrowest error you can handle.** `except ValueError` is good. `except Exception` catches almost everything, including your own bugs, and `except:` (bare) even catches `KeyboardInterrupt`, so that Ctrl-C stops working.
- **Keep the `try` block small.** Put in it only the line that can fail. Otherwise an unrelated error inside the block is handled as if it were the expected one.
- **Handle at the right level.** Catch an error where you know what to do about it: retry, use a default, show a message. If you cannot decide, let it go up to a caller that can.
- **Do not hide errors.** If you catch an error and continue, **log** it with its traceback (`logging.exception(...)`). A silent `except` turns a clear failure into a mystery.
- **Clean up in `finally` or `with`.** Files, locks and connections must be released even on failure. The `with` statement does this for you (module 6).
- **Do not use exceptions for normal flow in hot loops.** Raising and catching is slower than a simple test, so for a case that is common, a test like `if key in data` can be better. For a rare case, `try` is fine.
- **Do not leak details to users.** Show a short message to the user, and write the full traceback to the log. Messages with paths or SQL can help attackers.

| Symptom | Likely cause | First action |
|---|---|---|
| Ctrl-C does not stop the program | A bare `except:` catches `KeyboardInterrupt` | Catch specific errors |
| A bug is reported as "invalid input" | The `try` block is too big | Keep it to the risky line |
| Resources are not released after an error | No `finally` or `with` | Use `with`, or `finally` |

{{< part "impact" "What you can do now" >}}

- Use `try`, `except`, `else` and `finally`, and catch several types.
- Decide which errors to catch, and where, and keep failures visible.
- Explain EAFP, and know that module 8 covers the details.

{{< callout type="exercise" title="Exercise: Parse a port number" >}}
Write `parse_port(text)` that returns an integer port from 1 to 65535. For text that is not a number, or a number outside the range, it must raise `ValueError` with a clear message. Then write `port_or_default(text, default)` that calls `parse_port` and returns `default` on a `ValueError`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def parse_port(text: str) -> int:
    try:
        port = int(text)
    except ValueError:
        raise ValueError(f"{text!r} is not a whole number") from None
    if not 1 <= port <= 65535:
        raise ValueError(f"port {port} is outside 1-65535")
    return port

def port_or_default(text: str, default: int) -> int:
    try:
        return parse_port(text)
    except ValueError:
        return default

assert parse_port("8080") == 8080
assert parse_port(" 22 ") == 22
for bad in ("abc", "0", "70000", ""):
    try:
        parse_port(bad)
    except ValueError as error:
        print("rejected:", error)
    else:
        raise AssertionError(bad)
assert port_or_default("x", 80) == 80 and port_or_default("443", 80) == 443
```

</details>

{{< quiz id="exc1" q="When does the else block of a try statement run?" options="Only when no exception was raised|Only when an exception was raised|Always" answer="0" explain="The else block runs after the try block when it finished without an error." >}}

**Further reading**

- [Python Tutorial: Errors and exceptions](https://docs.python.org/3/tutorial/errors.html)
- [Python Library: Built-in exceptions](https://docs.python.org/3/library/exceptions.html)
- [Python Glossary: EAFP](https://docs.python.org/3/glossary.html#term-EAFP)
