---
title: 'Print or retrieve a stack traceback'
description: 'Read and format error tracebacks with the traceback module. Capture the stack, log errors with context and show only the useful lines.'
linkTitle: 'Print or retrieve a stack traceback'
weight: 10
---

{{< part "concept" "Why traceback" >}}

A **traceback** shows the chain of function calls that led to an error. The **traceback** module lets you work with it as data: format it into text for logs, extract the frames, or print the current stack **without** an error. This is how logging libraries and error trackers (Sentry) work.

{{< part "code" "Capture and format errors" >}}

```python {output=auto}
import traceback

def load(path: str) -> str:
    return parse(path)

def parse(path: str) -> str:
    raise ValueError(f"cannot parse {path!r}")

try:
    load("data.csv")
except ValueError as error:
    frames = traceback.extract_tb(error.__traceback__)
    print([(f.name, f.line) for f in frames])
    print(traceback.format_exception_only(type(error), error)[0].strip())
    text = "".join(traceback.format_exception(error))
    print(text.splitlines()[0])
    print(text.splitlines()[-1])

print([f.name for f in traceback.extract_stack()][-1])
```

```text {filename="Output"}
[('<module>', 'load("data.csv")'), ('load', 'return parse(path)'), ('parse', 'raise ValueError(f"cannot parse {path!r}")')]
ValueError: cannot parse 'data.csv'
Traceback (most recent call last):
ValueError: cannot parse 'data.csv'
<module>
```

- `extract_tb(error.__traceback__)` returns frames with `name`, `lineno` and `line` (source text).
- `format_exception(error)` returns the full text. `format_exception_only` returns only the last line, such as `ValueError: ...`.
- `traceback.print_exc()` prints the current error. `format_exc()` returns it as a string.
- `extract_stack()` shows how the program **got here**, with no error.

{{< part "ops" "Pitfalls and checks" >}}

- Logging: use `logging.exception("message")` inside `except`. It adds the traceback for you.
- **Do not show tracebacks to users** of a web service. They reveal paths and code. Log them, and show a short message with a request ID.
- Keep a reference to an exception and its traceback only as long as needed. They hold all local variables alive and can use a lot of memory.
- Chained errors (`raise X from Y`) are shown with both parts. `format_exception` includes the chain.

```python {output=auto}
import traceback

try:
    try:
        int("x")
    except ValueError as inner:
        raise RuntimeError("config is invalid") from inner
except RuntimeError as error:
    lines = traceback.format_exception_only(type(error.__cause__), error.__cause__)
    print("cause:", lines[0].strip())
```

```text {filename="Output"}
cause: ValueError: invalid literal for int() with base 10: 'x'
```

{{< part "impact" "What you can do now" >}}

- Extract and format tracebacks as text.
- Log errors with full context.
- Keep tracebacks away from users.

{{< quiz id="tb1" q="Which function returns the current error traceback as a string?" options="traceback.format_exc|traceback.show|traceback.dump" answer="1" explain="`format_exc()` returns the traceback of the exception being handled." >}}
