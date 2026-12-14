---
title: 'Utilities for with-statement contexts'
description: 'Write and combine context managers with contextlib. Use @contextmanager, suppress, closing, ExitStack and redirect_stdout for safe cleanup.'
linkTitle: 'Utilities for with-statement contexts'
weight: 7
---

{{< part "concept" "Why contextlib" >}}

A **context manager** guarantees cleanup: the `with` block closes the file, releases the lock, or rolls back the transaction, even if an error happens. The **contextlib** module makes it easy to write your own with a simple function and to combine several.

{{< part "code" "Build and combine context managers" >}}

```python {output=auto}
import contextlib
import io
from contextlib import ExitStack, contextmanager, suppress

@contextmanager
def timer_label(name: str):
    print(f"start {name}")
    try:
        yield name.upper()
    finally:
        print(f"end {name}")

with timer_label("job") as label:
    print("working on", label)

with suppress(FileNotFoundError):
    open("/no/such/file.txt", encoding="utf-8")
print("continued after the missing file")

buffer = io.StringIO()
with contextlib.redirect_stdout(buffer):
    print("hidden")
print("captured:", repr(buffer.getvalue()))

with ExitStack() as stack:
    first = stack.enter_context(timer_label("a"))
    second = stack.enter_context(timer_label("b"))
    print(first, second)
```

```text {filename="Output"}
start job
working on JOB
end job
continued after the missing file
captured: 'hidden\n'
start a
start b
A B
end b
end a
```

- In a `@contextmanager` function, code **before** `yield` is the setup. Code **after** it is the cleanup. Always use `try/finally` around `yield`.
- `suppress(ErrorType)` ignores that error. Use it only for errors you expect.
- `ExitStack` manages a **variable number** of context managers. They close in **reverse order**.
- `closing(obj)` calls `obj.close()` at the end. `nullcontext()` is a do-nothing manager, useful for optional behavior.

{{< part "ops" "Pitfalls and checks" >}}

- If you forget `try/finally`, cleanup is skipped when the block raises an error.
- A generator-based manager can be used **once**. Create a new one for each `with`.
- Do not use `suppress(Exception)`. It hides real bugs.
- For async code, use `@asynccontextmanager` and `async with`.

```python {output=auto}
from contextlib import contextmanager

@contextmanager
def broken():
    print("setup")
    yield
    print("cleanup that is skipped on error")

try:
    with broken():
        raise RuntimeError("boom")
except RuntimeError:
    print("error passed through, cleanup was skipped")
```

```text {filename="Output"}
setup
error passed through, cleanup was skipped
```

{{< part "impact" "What you can do now" >}}

- Write a context manager with a short function.
- Combine several managers with `ExitStack`.
- Avoid the missing `try/finally` bug.

{{< quiz id="cl1" q="Which block belongs around yield in @contextmanager?" options="try/finally|if/else|with" answer="1" explain="`try/finally` makes sure the cleanup always runs." >}}
