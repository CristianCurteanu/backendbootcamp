---
title: 'Top-level code environment'
description: 'Understand the top-level code environment and __main__. Use the if __name__ guard, __main__.py in packages and python -m to run modules.'
linkTitle: 'Top-level code environment'
weight: 4
---

{{< part "concept" "Why __main__ matters" >}}

When Python runs a file, that file's code runs as a module named `__main__`. When another file **imports** it, its name is the module name instead. The check `if __name__ == "__main__":` lets one file be both: a **library** you can import and a **program** you can run.

Without the guard, importing a file would run its program part by mistake (for example, start a server or a long job).

{{< part "code" "The guard and a package entry point" >}}

```python {output=auto}
import subprocess
import sys
import tempfile
from pathlib import Path

def main() -> int:
    print("running as a program, __name__ =", __name__)
    return 0

if __name__ == "__main__":
    main()

with tempfile.TemporaryDirectory() as folder:
    package = Path(folder, "tool")
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "__main__.py").write_text("print('hello from tool/__main__.py')\n", encoding="utf-8")
    run = subprocess.run([sys.executable, "-m", "tool"], cwd=folder, capture_output=True, text=True, timeout=20)
    print(run.stdout.strip())
```

```text {filename="Output"}
running as a program, __name__ = __main__
hello from tool/__main__.py
```

- `python file.py` runs the file with `__name__ == "__main__"`.
- `python -m package` runs `package/__main__.py`. It also puts the right folder on `sys.path`.
- Put your real logic in functions, and call `main()` only under the guard.

{{< part "ops" "Pitfalls and checks" >}}

- Keep **no work** at the top level of a module, except definitions. Heavy code runs on import.
- Return an exit code from `main()` and use `sys.exit(main())` in command-line tools.
- With `multiprocessing` on Windows and macOS, the guard is **required**.
- If an import in a script fails but works with `python -m package.script`, run it with `-m` from the project root.

| Symptom | Likely cause | First action |
|---|---|---|
| Importing a module starts the program | No `__main__` guard | Add the guard |
| `ImportError: attempted relative import` | Ran a file inside a package directly | Use `python -m package.module` |

{{< part "impact" "What you can do now" >}}

- Write files that work as both modules and programs.
- Create a runnable package with `__main__.py`.
- Fix the relative import error.

{{< quiz id="mn1" q="What is __name__ when a file is run directly?" options="__main__|the file name|main" answer="1" explain="A script run directly has `__name__` equal to `'__main__'`." >}}
