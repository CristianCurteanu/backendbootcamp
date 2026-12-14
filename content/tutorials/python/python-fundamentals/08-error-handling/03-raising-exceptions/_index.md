---
title: "Raising Exceptions"
linkTitle: "Raising Exceptions"
description: "Learn when and how to raise exceptions yourself, how to design custom exception classes, how to re-raise and chain errors, and how raise differs from assert."
weight: 3
---

{{< part "concept" "Why raise your own exceptions" >}}

So far Python raised the exceptions. But **your** functions must also say "I cannot do this". If a function gets bad input, or cannot do its job, it should **raise an exception**. The alternative, returning `None` or `-1` or an empty string, is easy to ignore, and the error then travels silently through the program and shows up somewhere else, far from its cause. An exception **cannot be ignored by accident**.

- `raise ValueError("message")` raises an exception. Choose the **built-in type that fits**: `ValueError` (right type, bad value), `TypeError` (wrong type), `KeyError` or `LookupError` (missing), `PermissionError`, `NotImplementedError`.
- Write a **useful message**: what was wrong, and with which value. `"port 70000 is outside 1-65535"` beats `"invalid"`.
- A **custom exception** is a class that inherits from `Exception`. Make one for your application's own failures (`PaymentError`, `ValidationError`). Callers can then catch **your** errors without catching everything else. A common design: one **base** class for your package, and subclasses below it.
- **Re-raise** with a bare `raise` inside an `except` block, to log or clean up and still pass the error on.
- **Chain** with `raise NewError(...) from error` to wrap a low-level error in a meaningful one and keep the original as the cause.
- **`assert`** checks something that must be true **if the program is correct** (an internal assumption). It is **not** for validating input, because assertions can be turned off.

{{< part "code" "Raise, define, wrap and re-raise" >}}

```python {output=auto}
class AppError(Exception):
    """Base class for all errors of this application."""

class ValidationError(AppError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(f"{field}: {message}")
        self.field = field
        self.message = message

class PaymentError(AppError):
    pass

def validate_user(data: dict) -> dict:
    if not isinstance(data.get("name"), str) or not data["name"].strip():
        raise ValidationError("name", "must be a non-empty string")
    age = data.get("age")
    if not isinstance(age, int) or isinstance(age, bool):
        raise ValidationError("age", f"must be an integer, got {type(age).__name__}")
    if not 0 <= age <= 150:
        raise ValidationError("age", f"{age} is outside 0-150")
    return data

for data in ({"name": "Ada", "age": 36}, {"name": "", "age": 1}, {"name": "Bob", "age": "x"}, {"name": "Cy", "age": 500}):
    try:
        print("ok:", validate_user(data)["name"])
    except ValidationError as error:
        print("invalid field", repr(error.field), "->", error)

def charge(card: dict, cents: int) -> str:
    try:
        token = card["token"]
    except KeyError as error:
        raise PaymentError("card has no token") from error       # wrap, and keep the cause
    return f"charged {cents} with {token}"

try:
    charge({}, 500)
except AppError as error:                                        # one handler for every app error
    print(type(error).__name__, "-", error, "| caused by", type(error.__cause__).__name__)
```

```text {filename="Output"}
ok: Ada
invalid field 'name' -> name: must be a non-empty string
invalid field 'age' -> age: must be an integer, got str
invalid field 'age' -> age: 500 is outside 0-150
PaymentError - card has no token | caused by KeyError
```

Re-raising and the difference between `raise` and `assert`:

```python {output=auto}
import logging
import sys

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(levelname)s %(message)s")

def process(value):
    try:
        return 10 / value
    except ZeroDivisionError:
        logging.warning("division failed for %r, re-raising", value)
        raise                                                    # the same exception continues upwards

try:
    process(0)
except ZeroDivisionError as error:
    print("caller got:", error)

def average(values):
    assert len(values) > 0, "average() needs at least one value"   # an internal assumption
    return sum(values) / len(values)

try:
    average([])
except AssertionError as error:
    print("AssertionError:", error)

def parse_age(text):
    age = int(text)
    if age < 0:
        raise ValueError(f"age must not be negative, got {age}")     # input checks use raise
    return age

try:
    parse_age("-4")
except ValueError as error:
    print("ValueError:", error)
```

```text {filename="Output"}
WARNING division failed for 0, re-raising
caller got: division by zero
AssertionError: average() needs at least one value
ValueError: age must not be negative, got -4
```

Run Python with `-O` and every `assert` is skipped. That is why the second check uses `raise`: input validation must never disappear.

{{< part "ops" "Designing errors for real systems" >}}

- **Use a small hierarchy for your package.** One base class (`AppError`) lets callers catch everything from your library with one `except`, and subclasses let them react to specific cases.
- **Messages are for people, attributes are for programs.** Put machine-readable data on the exception (`error.field`, `error.status_code`), and not only in the text. Web APIs turn these into error responses.
- **Do not put secrets or personal data in messages.** Messages end up in logs, error trackers and sometimes in responses.
- **Raise early.** Check arguments at the start of a function (guard clauses), so that errors appear near their cause.
- **Do not return error values** (`None`, `False`, `-1`) for real failures. Use exceptions. Return `None` only for the normal "nothing found" case, and document it.
- **Keep the cause.** Use `from error` when you translate. Without it, the traceback shows "During handling of the above exception, another exception occurred", which is confusing. Use `from None` only to hide an irrelevant cause on purpose.
- **Do not catch and re-raise without a purpose.** An `except` block that only does `raise` is noise.
- **Assertions are for developers.** Use them for "this can never happen" checks and in tests. Never for user input, permissions or anything that must hold in production.
- **Exceptions have a cost,** but a small one. Do not worry about it in normal code. For a very hot loop with a frequent failure, a test (`if key in data`) is cheaper.
- **Document what a function raises** in its docstring, so that callers know what to handle.

| Symptom | Likely cause | First action |
|---|---|---|
| A caller must catch five different built-in errors from your function | No custom base exception | Define `AppError` and subclasses |
| "During handling of the above exception, another exception occurred" | A new exception was raised in a handler without `from` | Use `raise ... from error` |
| Validation is skipped in production | An `assert` was used and `-O` removed it | Use `if` and `raise` |
| An error message includes a password | The value was formatted into the message | Leave sensitive values out |

{{< part "impact" "What you can do now" >}}

- Raise built-in and custom exceptions with clear messages, and design a small hierarchy.
- Wrap, chain and re-raise errors without losing the cause.
- Use `assert` for internal assumptions only, and `raise` for input validation.

{{< callout type="exercise" title="Exercise: A validation error with several problems" >}}
Write a class `ValidationError(Exception)` that holds a list `problems` and builds its message from them (joined with `"; "`). Write `validate_order(order)` for a dictionary with `"id"` (a positive integer), `"items"` (a non-empty list) and `"email"` (must contain `"@"`). It **collects all problems** and raises one `ValidationError` if the list is not empty. It returns the order when valid. The problem texts must start with the field name.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
class ValidationError(Exception):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems

def validate_order(order: dict) -> dict:
    problems = []
    order_id = order.get("id")
    if not isinstance(order_id, int) or isinstance(order_id, bool) or order_id < 1:
        problems.append("id: must be a positive integer")
    items = order.get("items")
    if not isinstance(items, list) or not items:
        problems.append("items: must be a non-empty list")
    email = order.get("email")
    if not isinstance(email, str) or "@" not in email:
        problems.append("email: must contain @")
    if problems:
        raise ValidationError(problems)
    return order

good = {"id": 7, "items": ["pen"], "email": "a@example.org"}
assert validate_order(good) is good
try:
    validate_order({"id": 0, "items": [], "email": "nope"})
except ValidationError as error:
    assert error.problems == ["id: must be a positive integer", "items: must be a non-empty list", "email: must contain @"]
    assert str(error).count(";") == 2
else:
    raise AssertionError("expected ValidationError")
try:
    validate_order({"id": 1, "items": ["x"]})
except ValidationError as error:
    assert error.problems == ["email: must contain @"]
print("all problems are reported together")
```

</details>

{{< quiz id="raise1" q="Why should input validation use raise and not assert?" options="Assertions can be disabled with the -O option|assert is slower|assert cannot take a message" answer="0" explain="With python -O, assert statements are removed, so a check that must always run needs raise." >}}

**Further reading**

- [Python Tutorial: Raising exceptions](https://docs.python.org/3/tutorial/errors.html#raising-exceptions)
- [Python Tutorial: User-defined exceptions](https://docs.python.org/3/tutorial/errors.html#user-defined-exceptions)
- [Python Language Reference: The assert statement](https://docs.python.org/3/reference/simple_stmts.html#the-assert-statement)
