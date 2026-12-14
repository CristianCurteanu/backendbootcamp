---
title: "Types of Errors"
linkTitle: "Types of Errors"
description: "Learn the three kinds of errors, syntax errors, runtime exceptions and logic bugs, how the exception hierarchy is organised, and how to read a traceback."
weight: 1
---

{{< part "concept" "Why you must tell the kinds of errors apart" >}}

When something goes wrong, the first question is: **what kind of problem is it?** The answer decides how you look for it and how you fix it. There are three kinds:

- **Syntax errors:** the code breaks the rules of the language. Python finds them **before** the program starts, and it refuses to run. Examples: a missing colon, an unclosed bracket, wrong indentation.
- **Runtime errors (exceptions):** the code is valid, but something fails **while it runs**: dividing by zero, a missing key, a file that is not there. Python **raises an exception** and, if nobody handles it, stops with a traceback.
- **Logic errors (bugs):** the program runs without any error, and gives **the wrong result**. Python cannot detect these. You find them with tests, checks and careful reading.

Exceptions are **objects in a hierarchy**. `BaseException` is at the top. Almost all errors that you handle come from `Exception`. Below it are families such as `LookupError` (the parent of `KeyError` and `IndexError`), `ArithmeticError` (the parent of `ZeroDivisionError`) and `OSError` (the parent of `FileNotFoundError`). Because of this hierarchy, `except LookupError` catches both a missing key and a bad index.

A **traceback** is the story of an error: the chain of function calls that led to it. **Read it from the bottom**: the last line says what happened, and the line above it says where. The lines above show how the program got there.

{{< part "code" "See each kind of error" >}}

```python {output=auto}
def kind_of(source: str) -> str:
    try:
        code = compile(source, "<demo>", "exec")
    except SyntaxError as error:
        return f"syntax error: {error.msg}"
    try:
        exec(code, {})
    except Exception as error:
        return f"runtime error: {type(error).__name__}: {error}"
    return "no error"

print(kind_of("if True print('x')"))
print(kind_of("print(1 / 0)"))
print(kind_of("print({'a': 1}['b'])"))
print(kind_of("int('abc')"))
print(kind_of("[1, 2][5]"))
print(kind_of("None.upper()"))
print(kind_of("print('fine')"))

def average(values):
    return sum(values) / (len(values) + 1)          # a logic error: the "+ 1" is wrong

print(average([2, 4, 6]))                            # no exception, but the answer is wrong (should be 4.0)

print(issubclass(KeyError, LookupError), issubclass(ZeroDivisionError, ArithmeticError), issubclass(FileNotFoundError, OSError))
print([cls.__name__ for cls in FileNotFoundError.__mro__])
```

```text {filename="Output"}
syntax error: invalid syntax
runtime error: ZeroDivisionError: division by zero
runtime error: KeyError: 'b'
runtime error: ValueError: invalid literal for int() with base 10: 'abc'
runtime error: IndexError: list index out of range
runtime error: AttributeError: 'NoneType' object has no attribute 'upper'
fine
no error
3.0
True True True
['FileNotFoundError', 'OSError', 'Exception', 'BaseException', 'object']
```

- The first call never ran: it is a **syntax error** found at compile time.
- `average` returns `3.0` with no error at all. Only a test, or a reader, can notice that the right answer is `4.0`.

Now a traceback. This program fails three calls deep, and the `traceback` module lets you inspect the story:

```python {output=auto}
import traceback

def parse(text):
    return int(text)

def read_quantity(row):
    return parse(row["qty"])

def total(rows):
    return sum(read_quantity(row) for row in rows)

try:
    total([{"qty": "2"}, {"qty": "many"}])
except ValueError as error:
    frames = traceback.extract_tb(error.__traceback__)
    print("error:", type(error).__name__, "-", error)
    print("call chain:", " -> ".join(frame.name for frame in frames))
    print("failed line:", frames[-1].line)
    print(traceback.format_exception_only(type(error), error)[0].strip())
```

```text {filename="Output"}
error: ValueError - invalid literal for int() with base 10: 'many'
call chain: <module> -> total -> <genexpr> -> read_quantity -> parse
failed line: return int(text)
ValueError: invalid literal for int() with base 10: 'many'
```

The chain starts at the top, `<module>`, and ends where the error was raised, in `parse`.

{{< part "ops" "Working with errors in real programs" >}}

- **Syntax errors are cheap, logic errors are expensive.** Run a linter (`ruff`, `flake8`) and a formatter in your editor, and a type checker (`mypy`). They catch syntax problems and many mistakes before you run anything.
- **Logic errors need tests.** A passing program is not a correct program. Write tests with known inputs and expected outputs, especially for the borders: empty input, one item, zero, negative numbers, very large values.
- **Read the whole traceback.** The last line names the error. The line above it shows the code that failed. Your own code is usually the **lowest frame that is in your files**, not in a library.
- **Do not catch errors to make the message go away.** A traceback is information. If you must catch an error, log it **with** the traceback (`logging.exception`).
- **Know which errors are expected.** `ValueError` for bad user input, `FileNotFoundError` for a missing file and `ConnectionError` for network trouble are normal in production, and you should handle them. `TypeError`, `AttributeError` and `NameError` usually mean a bug in the code that must be fixed, not caught.
- **Errors in production leave a trail only if you log them.** Add structured logs, error tracking (such as Sentry) and alerts, so that you hear about a problem before the customer does.
- **Do not show tracebacks to users.** They reveal paths, library versions and data. Show a short message, and log the details.
- **`BaseException` and friends.** `KeyboardInterrupt` (Ctrl-C), `SystemExit` and `GeneratorExit` are not `Exception` subclasses, so `except Exception` does not catch them. This is correct: they are not errors.

| Symptom | Likely cause | First action |
|---|---|---|
| `SyntaxError` before anything runs | A typo in the code | Read the line and the line above it |
| `TypeError` or `AttributeError` | Wrong type, often `None` where an object was expected | Print the value and its `type()` just before the failing line |
| `KeyError` or `IndexError` | Missing data | Check the input, use `.get()`, or check the length |
| A wrong result and no error | A logic error | Write a test with the expected value, and debug the function |

{{< part "impact" "What you can do now" >}}

- Name the three kinds of errors, and choose the right way to find each.
- Read a traceback from the bottom, and use the exception hierarchy to catch families of errors.
- Separate errors to handle (bad input, missing files) from bugs to fix (`TypeError`, `NameError`).

{{< callout type="exercise" title="Exercise: Classify the failure" >}}
Write `classify(source)` that returns `"syntax"`, `"runtime"` or `"ok"` for a piece of Python source text: `"syntax"` if it does not compile, `"runtime"` if it compiles but raises an `Exception` when it runs (run it with `exec` in an empty dictionary), and `"ok"` otherwise. Then write `root_cause(error)` that follows the chain of `__cause__` links and returns the name of the innermost exception type.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def classify(source: str) -> str:
    try:
        code = compile(source, "<classify>", "exec")
    except SyntaxError:
        return "syntax"
    try:
        exec(code, {})
    except Exception:
        return "runtime"
    return "ok"

def root_cause(error: BaseException) -> str:
    while error.__cause__ is not None:
        error = error.__cause__
    return type(error).__name__

assert classify("x = (1 +") == "syntax"
assert classify("1 / 0") == "runtime"
assert classify("import json; json.loads('{}')") == "ok"
assert classify("def f(:\n    pass") == "syntax"
assert classify("[].pop()") == "runtime"

try:
    try:
        int("x")
    except ValueError as inner:
        raise RuntimeError("config is invalid") from inner
except RuntimeError as outer:
    assert root_cause(outer) == "ValueError"
assert root_cause(KeyError("k")) == "KeyError"
print("classification works")
```

</details>

{{< quiz id="kind1" q="A program runs without any error but prints a wrong total. What kind of error is it?" options="A logic error|A syntax error|A runtime exception" answer="0" explain="Python only detects invalid syntax and failing operations. A wrong result from valid code is a logic error." >}}

**Further reading**

- [Python Tutorial: Errors and exceptions](https://docs.python.org/3/tutorial/errors.html)
- [Python Library: Built-in exceptions](https://docs.python.org/3/library/exceptions.html)
- [Python Library: traceback](https://docs.python.org/3/library/traceback.html)
