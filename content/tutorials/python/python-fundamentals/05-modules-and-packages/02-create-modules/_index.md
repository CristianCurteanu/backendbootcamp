---
title: "Create Modules"
linkTitle: "Create Modules"
description: "Learn how to split code into your own modules and packages, use __init__.py and relative imports, and run a file as a script or a module with __main__."
weight: 2
---

{{< part "concept" "Why write your own modules" >}}

When a file grows, split it. A good split follows **responsibility**: one module for reading input, one for business rules, one for output. Each module is easier to understand, test and reuse, and a change in one place does not break everything.

- A **module** is a `.py` file. Its name is the file name without `.py`.
- A **package** is a **folder of modules**. A folder with an `__init__.py` file is a regular package (the file can be empty, or can expose the public names).
- Inside a package, modules import each other with **relative imports** (`from . import helpers`, `from .models import User`) or with absolute imports from the package root (`from shop.models import User`). Absolute imports are clearer.
- **`if __name__ == "__main__":`** lets one file work both as an **importable module** and as a **script**. The block runs only when the file is run directly, not when it is imported.
- `python -m package.module` runs a module **as part of its package**, so its imports work. This is the recommended way to run code inside a package.

Design the **public interface** of a module: the functions that others should use. Names that start with an underscore (`_helper`) are by convention internal.

{{< part "code" "Build and run a small package" >}}

This program writes a tiny package into a temporary folder, runs it as a script, and imports it from another process, exactly as you would do with real files.

```python {output=auto}
import subprocess
import sys
import tempfile
from pathlib import Path

files = {
    "shop/__init__.py": "\"\"\"The shop package.\"\"\"\n",
    "shop/pricing.py": (
        "TAX_RATE = 0.2\n\n"
        "def _round(value):\n    return round(value, 2)\n\n"
        "def total(prices):\n    \"\"\"Return the sum of prices with tax.\"\"\"\n    return _round(sum(prices) * (1 + TAX_RATE))\n\n"
        "if __name__ == '__main__':\n    print('running pricing.py directly:', total([10, 5]))\n"
    ),
    "app.py": "from shop.pricing import total\nprint('app says:', total([100]))\n",
}

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run(*args: str) -> str:
        result = subprocess.run([sys.executable, *args], cwd=folder, capture_output=True, text=True)
        return (result.stdout + result.stderr).strip()

    print(run("app.py"))
    print(run("-m", "shop.pricing"))
    print(run("-c", "import shop.pricing as p; print('imported, name is', p.__name__)"))
    print(sorted(path.name for path in (root / "shop").iterdir() if path.suffix == ".py"))
```

```text {filename="Output"}
app says: 120.0
running pricing.py directly: 18.0
imported, name is shop.pricing
['__init__.py', 'pricing.py']
```

- `app.py` imports a module **from the package** `shop`. The file `shop/__init__.py` marks the folder as a package. It can be empty, or it can hold a docstring or the names that the package exports.
- `python -m shop.pricing` ran the module with `__name__ == "__main__"`, so the guarded block ran. A plain `import` does not run it.

{{< part "ops" "Structuring a real project" >}}

- **A typical layout:**

```text
myproject/
  pyproject.toml        # project metadata and dependencies
  src/shop/             # your package
    __init__.py
    pricing.py
  tests/
    test_pricing.py
```

- **No work at import time.** A module should define things and not do things. Connecting to a database or reading a file at the top level makes every import slow, hard to test and risky.
- **Use absolute imports inside a project** (`from shop.pricing import total`). Relative imports are fine for neighbours, but they break when you run a file inside a package directly. Use `python -m` to run it.
- **Control what is public** with `__all__`, or by a clear `__init__.py`. Whatever you expose, others will depend on, and changing it later is a breaking change.
- **Avoid circular imports** by keeping dependencies one-directional: high-level modules import low-level ones, never the other way around.
- **Make the project installable** with a `pyproject.toml` and `pip install -e .` (an editable install). Then `import shop` works from anywhere in the environment, without changing `sys.path`.
- **Name modules in lower case with underscores,** and do not reuse standard library names.
- **A `__main__.py` file** inside a package makes `python -m shop` work, which is the usual way to build a command-line entry point.

| Symptom | Likely cause | First action |
|---|---|---|
| `ImportError: attempted relative import with no known parent package` | A file inside a package was run directly | Run it with `python -m package.module` |
| `ModuleNotFoundError` for your own package | The project root is not on `sys.path` | Install it with `pip install -e .`, or run from the root |
| Code runs on import | Top-level statements with side effects | Move it into a function and guard with `__main__` |
| `RuntimeWarning: 'pkg.mod' found in sys.modules after import of package` | `__init__.py` imports the module that you run with `-m` | Do not import that module in `__init__.py`, or run another entry point |

{{< part "impact" "What you can do now" >}}

- Split a program into modules and packages with `__init__.py`.
- Make a file both importable and runnable with `if __name__ == "__main__":`, and run packages with `python -m`.
- Lay out a project so that it grows without import trouble.

{{< callout type="exercise" title="Exercise: Build a package from text" >}}
Write `make_package(root, name, modules)` that creates a folder `name` inside the directory `root`, an empty `__init__.py`, and one file per entry of the dictionary `modules` (the key is the file name, the value is the source). Return the list of file names that exist in the new package, sorted. Then show that you can import the package: call `subprocess.run` with `sys.executable`, `-c` and `import {name}.{module}` with the working directory `root`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import subprocess
import sys
import tempfile
from pathlib import Path

def make_package(root: Path, name: str, modules: dict[str, str]) -> list[str]:
    package = Path(root, name)
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text("")
    for filename, source in modules.items():
        (package / filename).write_text(source)
    return sorted(path.name for path in package.iterdir())

with tempfile.TemporaryDirectory() as folder:
    names = make_package(Path(folder), "tools", {"math_utils.py": "def double(x):\n    return x * 2\n"})
    assert names == ["__init__.py", "math_utils.py"]
    result = subprocess.run(
        [sys.executable, "-c", "from tools.math_utils import double; print(double(21))"],
        cwd=folder, capture_output=True, text=True,
    )
    assert result.returncode == 0 and result.stdout.strip() == "42", result.stderr
    print("imported:", result.stdout.strip())
```

</details>

{{< quiz id="mod1" q="What is the purpose of the __name__ equals __main__ check?" options="To run code only when the file is run directly, not when it is imported|To make the file faster|To import the module" answer="0" explain="The name is __main__ only for the file that is run directly, so the block is skipped on import." >}}

**Further reading**

- [Python Tutorial: Packages](https://docs.python.org/3/tutorial/modules.html#packages)
- [Python Packaging User Guide: Packaging Python projects](https://packaging.python.org/en/latest/tutorials/packaging-projects/)
- [Python Library: runpy and the -m option](https://docs.python.org/3/using/cmdline.html#cmdline-m)
