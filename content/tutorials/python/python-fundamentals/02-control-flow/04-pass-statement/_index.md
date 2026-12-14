---
title: "The pass Statement"
linkTitle: "The pass Statement"
description: "Learn what pass does, how to use it for placeholders and empty classes, why silent except pass hides bugs, and better ways to write stubs."
weight: 4
---

{{< part "concept" "Why pass exists" >}}

In Python a block cannot be empty. After `if x:` or `def f():` the interpreter expects at least one indented statement. **`pass`** is a statement that **does nothing**. It satisfies the syntax when you have nothing to write yet, or when doing nothing is correct.

Common uses:
- **A placeholder** while you sketch the structure of a program: a function, class or branch that you will fill in later.
- **An intentionally empty class**, for example a custom exception that needs no extra code.
- **"Do nothing" in a branch**, when a case is valid but needs no action.

There are alternatives. The ellipsis `...` also works as a placeholder body. A **docstring** is a statement too, so a function with only a docstring needs no `pass`. And for work that you have not done yet, `raise NotImplementedError` is better than `pass`, because it fails loudly when somebody calls the unfinished code.

{{< part "code" "Placeholders and empty classes" >}}

```python {output=auto}
class ConfigError(Exception):
    pass                                     # an exception that needs no extra code

class Plugin:
    def start(self) -> None:
        raise NotImplementedError("subclasses must implement start()")

class Logger(Plugin):
    def start(self) -> None:
        print("logger started")

def later():
    ...                                      # a stub: Ellipsis is a valid statement

for code in (200, 301, 404):
    if code == 200:
        print("ok")
    elif code == 301:
        pass                                 # valid case, nothing to do
    else:
        print("error", code)

Logger().start()
try:
    Plugin().start()
except NotImplementedError as error:
    print("NotImplementedError:", error)

try:
    raise ConfigError("missing key")
except ConfigError as error:
    print("ConfigError:", error)
print(later())
```

```text {filename="Output"}
ok
error 404
logger started
NotImplementedError: subclasses must implement start()
ConfigError: missing key
None
```

- `pass` in the class made an exception class in one line.
- Calling the unfinished `Plugin.start()` failed loudly. With `pass` it would silently do nothing, and you might not notice for weeks.

The dangerous use is `except: pass`:

```python {output=auto}
import contextlib
import os
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    missing = Path(folder, "missing.txt")

    try:
        os.remove(missing)
    except FileNotFoundError:
        pass                                  # acceptable: the goal is "make sure it is gone"

    with contextlib.suppress(FileNotFoundError):   # the same, written more clearly
        os.remove(missing)

    print("both worked quietly")

    try:
        os.remove(folder)                     # a directory: a different problem that must not be hidden
    except FileNotFoundError:
        pass
    except OSError as error:
        print("real problem noticed:", type(error).__name__)
```

```text {filename="Output"}
both worked quietly
real problem noticed: IsADirectoryError
```

{{< part "ops" "When pass becomes a problem" >}}

- **`except: pass` or `except Exception: pass` hides bugs.** The program continues in a wrong state, and you learn about it from a customer. Catch only the **one specific exception** that you expect, and say why in a comment. If you must continue, **log** the error.
- **Do not leave `pass` in finished code** as a placeholder. Search your project for `pass` and `TODO` before a release, and replace stubs by `raise NotImplementedError`.
- **Abstract methods** are better expressed with `NotImplementedError` or with the `abc` module (module 7), which refuses to create an object of an incomplete class.
- **An empty branch can be a code smell.** If the `if` branch is `pass` and all the work is in `else`, reverse the condition and remove the empty branch.
- **Tests:** a stub with `pass` makes a test pass when it should fail. A stub that raises makes the missing work visible.

| Symptom | Likely cause | First action |
|---|---|---|
| A feature silently does nothing | A function body is `pass` | Raise `NotImplementedError` until it is done |
| Errors never appear in logs | `except Exception: pass` | Catch the specific error, and log it |
| `IndentationError: expected an indented block` | An empty block | Add `pass`, `...`, or the real code |

{{< part "impact" "What you can do now" >}}

- Use `pass` for placeholders, empty classes and valid do-nothing branches.
- Choose `NotImplementedError` for unfinished code, and `contextlib.suppress` for one expected error.
- Recognise and remove silent failures like `except: pass`.

{{< callout type="exercise" title="Exercise: Remove a file quietly" >}}
Write `remove_quietly(path)` that removes a file, returns `True` if it removed one and `False` if it did not exist. It must **not** hide other errors: removing a directory must still raise an `OSError`. Write it with `try` and a specific `except`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os
import tempfile
from pathlib import Path

def remove_quietly(path) -> bool:
    try:
        os.remove(path)
    except FileNotFoundError:
        return False
    return True

with tempfile.TemporaryDirectory() as folder:
    target = Path(folder, "a.txt")
    target.write_text("x")
    assert remove_quietly(target) is True
    assert remove_quietly(target) is False
    try:
        remove_quietly(folder)
    except OSError:
        print("a directory is still reported as an error")
    else:
        raise AssertionError("expected OSError")
```

</details>

{{< quiz id="pass1" q="Why is except Exception with pass a bad habit?" options="It hides real errors, so the program continues in a wrong state|It is a syntax error|It makes the program slower" answer="0" explain="Silencing all errors makes bugs invisible. Catch the specific error you expect, or log it." >}}

**Further reading**

- [Python Language Reference: The pass statement](https://docs.python.org/3/reference/simple_stmts.html#the-pass-statement)
- [Python Library: contextlib.suppress](https://docs.python.org/3/library/contextlib.html#contextlib.suppress)
- [PEP 8: Programming recommendations](https://peps.python.org/pep-0008/#programming-recommendations)
