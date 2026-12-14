---
title: "Setup"
linkTitle: "Setup"
description: "Install Python, pick an editor, run your first script from the terminal, and check that you are using the Python you think you are using."
weight: 2
---

{{< part "concept" "Why a good setup matters" >}}

Most beginner problems are not about code. They are about the **environment**: which Python is installed, which one a command starts, and where files are. Spending ten minutes to set this up properly saves hours later, and it is the same skill you need on a server or in a container.

You need three things:
- **An interpreter.** Python 3, from python.org, your system's package manager, or a tool such as `pyenv`. On Windows and macOS the installer from python.org is the simplest.
- **A terminal.** You run programs by typing a command.
- **An editor.** Any text editor works. Editors such as VS Code or PyCharm add help like colours, error hints and a debugger.

The key idea is that **your computer can have several Pythons**. The command `python3` finds one of them by searching the folders in the `PATH` variable, in order. If you install a package with one Python and run your code with another, it fails with "module not found". Checking which Python you run is the first step in debugging that.

{{< part "code" "Check your Python from Python" >}}

The commands you type in a terminal are shown first (they are not run here). After that, Python reports about itself.

```bash {norun=true}
python3 --version               # which version
which python3                   # which program runs (use "where python" on Windows)
python3 -c "print('it works')"  # run one line
python3 hello.py                # run a script file
python3                         # an interactive session; leave with exit() or Ctrl-D
```

This script asks Python where it is, and then runs a second script in a fresh process, just like a terminal would:

```python {output=auto}
import subprocess
import sys
import tempfile
from pathlib import Path

print("interpreter found:", Path(sys.executable).name.startswith("python"))
print("version tuple has 5 parts:", len(sys.version_info) == 5)
print("search path is a list of folders:", isinstance(sys.path, list) and len(sys.path) > 0)

with tempfile.TemporaryDirectory() as folder:
    script = Path(folder, "hello.py")
    script.write_text('print("Hello from a script")\n')
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    print("exit code:", result.returncode)
    print("output:", result.stdout.strip())
```

```text {filename="Output"}
interpreter found: True
version tuple has 5 parts: True
search path is a list of folders: True
exit code: 0
output: Hello from a script
```

- `sys.executable` is the full path of the running interpreter. When in doubt, print it.
- A script that ends normally has the **exit code** `0`. A non-zero code means failure. Tools such as CI systems read this number.

{{< part "ops" "Environment problems you will meet" >}}

- **Several Pythons on one machine.** Operating systems often include a Python for their own tools. Do not change it. Use a separate Python or a virtual environment for your projects (lesson 5 of module 5 shows this).
- **`PATH` order.** If `python3 --version` shows an old version, another Python is earlier on `PATH`. `which python3` shows the winner.
- **Permissions.** Do not use `sudo pip install`. It changes system files and can break the operating system's tools. Use a virtual environment.
- **Line endings and encodings.** Python source files are UTF-8 by default. Save your files as UTF-8, and your text will work on every system.
- **Interactive mode versus scripts.** The interactive prompt (`>>>`) prints the value of each expression. A script prints only what you `print`. Code that works in one can look different in the other.

| Symptom | Likely cause | First action |
|---|---|---|
| `command not found` after install | The install folder is not on `PATH` | Reopen the terminal, or add Python to `PATH` |
| `No module named ...` for a package you installed | Installed for a different Python | Run `python3 -m pip install ...` with the same interpreter |
| `python` shows Python 2 on an old system | The `python` name points to an old version | Use `python3` |

{{< part "impact" "What you can do now" >}}

- Install Python and run code from a terminal and from a file.
- Check which interpreter and version are in use, and why that matters.
- Avoid the common setup problems: wrong Python, wrong `PATH` and system-wide installs.

{{< callout type="exercise" title="Exercise: Check a script's exit code" >}}
Write a function `run(code)` that runs the Python source text `code` in a new interpreter process (use `subprocess.run` with `sys.executable` and `-c`), and returns a tuple `(exit_code, stdout_text)`. Show that `print(1+1)` gives `(0, "2\n")`, and that `raise SystemExit(3)` gives exit code `3`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import subprocess
import sys

def run(code: str) -> tuple[int, str]:
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    return result.returncode, result.stdout

assert run("print(1+1)") == (0, "2\n")
assert run("raise SystemExit(3)")[0] == 3
assert run("1/0")[0] == 1              # an uncaught error gives exit code 1
print(run("print('ok')"))
```

</details>

{{< quiz id="py2" q="You installed a package, but Python says it cannot find it. What is the most likely cause?" options="You installed it for a different Python than the one that runs your code|The package is too new|Python is out of memory" answer="0" explain="Each Python has its own packages. Install with python3 -m pip so that both use the same interpreter." >}}

**Further reading**

- [Python Setup and Usage](https://docs.python.org/3/using/index.html)
- [Download Python](https://www.python.org/downloads/)
- [Python venv module](https://docs.python.org/3/library/venv.html)
