---
title: "Importing Modules"
linkTitle: "Importing Modules"
description: "Learn how import finds and loads code, the different import forms, how the module search path and the import cache work, and how to fix import errors."
weight: 1
---

{{< part "concept" "Why modules and imports" >}}

A real program does not fit in one file. A **module** is a Python file, and its names (functions, classes, variables) can be used by other files through **`import`**. This lets you split a program into parts, reuse code, and use the large **standard library** and the packages that other people wrote.

The forms of import:
- `import math` makes the module available, and you write `math.sqrt(4)`.
- `from math import sqrt` brings **one name** into your file, so you write `sqrt(4)`.
- `import numpy as np` gives the module a **short alias**.
- `from module import *` brings in everything. **Avoid it**: you cannot tell where a name comes from, and names can silently overwrite each other.

What `import` does:
1. It looks at **`sys.modules`**, the cache of modules already loaded. If the module is there, it is reused, so code in a module runs **once**, at the first import.
2. Otherwise it searches the folders in **`sys.path`**, in order: the folder of the running script, the standard library, and the installed packages (`site-packages`).
3. It **runs the module's code** from top to bottom, and stores the resulting module object in `sys.modules`.

An import checks the cache, then searches the path, loads the module once and caches it.

```mermaid
flowchart TD
  I["import shop"] --> C{"In sys.modules?"}
  C -->|yes| R["Reuse the cached module"]
  C -->|no| F["Search sys.path for shop.py or a shop folder"]
  F -->|found| L["Run the module once, store it in sys.modules"]
  F -->|not found| X["ModuleNotFoundError"]
```

{{< part "code" "Import forms and the search path" >}}

```python {output=auto}
import math
import os.path as osp
import sys
from collections import Counter
from math import pi, sqrt

print(math.sqrt(16), sqrt(25), round(pi, 3))
print(Counter("banana").most_common(1))
print(osp.basename("/tmp/report.txt"))

print("math" in sys.modules, type(sys.modules["math"]).__name__)
print([name for name in dir(math) if name.startswith("fl")])
print("sys.path is searched in order; entries:", len(sys.path) > 1)
print(math.__name__, __name__)
```

```text {filename="Output"}
4.0 5.0 3.142
[('a', 3)]
report.txt
True module
['floor']
sys.path is searched in order; entries: True
math __main__
```

- `dir(module)` lists the names a module has. `help(module)` shows its documentation.
- In a file that you run directly, `__name__` is `"__main__"`. In a file that is imported, `__name__` is its module name.

To see the search path and the cache at work, this program creates a small module in a temporary folder, imports it twice, and then fails to import a module that does not exist:

```python {output=auto}
import importlib
import sys
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    Path(folder, "greeter.py").write_text('print("greeter is being loaded")\n\ndef hello(name):\n    return f"Hello, {name}"\n')
    sys.path.insert(0, folder)                       # make the folder searchable

    import greeter                                    # the module code runs now
    import greeter as again                           # cached: the code does not run again
    print(greeter is again, greeter.hello("Ada"))

    importlib.reload(greeter)                         # force a reload
    sys.path.remove(folder)

try:
    import module_that_does_not_exist
except ModuleNotFoundError as error:
    print("ModuleNotFoundError:", error)
```

```text {filename="Output"}
greeter is being loaded
True Hello, Ada
greeter is being loaded
ModuleNotFoundError: No module named 'module_that_does_not_exist'
```

The message `greeter is being loaded` appears **once** for the two imports, and again for the reload.

{{< part "ops" "Imports in real projects" >}}

- **Put imports at the top of the file**, in three groups separated by blank lines: standard library, third-party packages, your own modules. Tools like `ruff` and `isort` sort them for you.
- **Import cost is real.** A module's top-level code runs at import. Heavy imports (large libraries, connections made at import time) slow down start-up, which matters for command-line tools and serverless functions. Do not open files or call networks at import time.
- **Do not name your file like a library.** A file called `random.py` or `json.py` in your folder **shadows** the standard module, and `import random` loads yours. This causes confusing errors. Check `module.__file__` to see which file was loaded.
- **Circular imports.** If `a.py` imports `b.py` and `b.py` imports `a.py`, one of them sees a half-loaded module (`ImportError: cannot import name ... partially initialized module`). Fix it by moving shared code to a third module, or by importing inside the function that needs it.
- **`import *` is a trap.** Names from different modules can overwrite each other, and code analysis tools lose track.
- **Security.** An import **runs code**. Only install and import packages that you trust, because a malicious package runs with your permissions as soon as it is imported.
- **`sys.path` tricks are fragile.** Changing it in code is useful for a demo, but in a real project use packages that are installed in a virtual environment.

| Symptom | Likely cause | First action |
|---|---|---|
| `ModuleNotFoundError: No module named 'x'` | Not installed in this Python, or a wrong folder | Check `sys.executable` and `sys.path`, install the package |
| Your own file seems to be ignored, or a library behaves strangely | A local file has the same name as a library | Rename your file, check `module.__file__` |
| `cannot import name 'x' from partially initialized module` | A circular import | Move shared code out, or import later |
| Slow start-up | Heavy imports at the top | Import lazily, or measure with `python -X importtime` |

{{< part "impact" "What you can do now" >}}

- Use `import`, `from ... import` and aliases, and explain what the import cache and `sys.path` do.
- Diagnose `ModuleNotFoundError`, shadowed names and circular imports.
- Organise imports in a project, and know that importing runs code.

{{< callout type="exercise" title="Exercise: Where does a name come from?" >}}
Write `describe_module(name)` that imports a module by its name (use `importlib.import_module`) and returns a tuple `(already_loaded, has_file)`. `already_loaded` says if the module was in `sys.modules` **before** the call, and `has_file` says whether the module has a `__file__` attribute (built-in modules such as `sys` have none). For a module that does not exist it must raise `ModuleNotFoundError`. Test it with `json` and `sys`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import importlib
import sys

def describe_module(name: str) -> tuple[bool, bool]:
    already_loaded = name in sys.modules
    module = importlib.import_module(name)
    return already_loaded, hasattr(module, "__file__")

already, has_file = describe_module("json")
assert has_file is True
assert describe_module("json")[0] is True            # loaded by the first call
assert describe_module("sys") == (True, False)       # a built-in module has no file
try:
    describe_module("module_that_does_not_exist_123")
except ModuleNotFoundError:
    print("missing module reported")
else:
    raise AssertionError("expected ModuleNotFoundError")
```

</details>

{{< quiz id="imp1" q="What happens when you import the same module twice in one program?" options="Its code runs only once, and the cached module is reused|The code runs twice|The second import fails" answer="0" explain="Python stores loaded modules in sys.modules, so the second import reuses the first." >}}

**Further reading**

- [Python Tutorial: Modules](https://docs.python.org/3/tutorial/modules.html)
- [Python Language Reference: The import system](https://docs.python.org/3/reference/import.html)
- [Python Library: importlib](https://docs.python.org/3/library/importlib.html)
